module Memory #(
    parameter MEMORY_FILE = "",
    parameter MEMORY_SIZE = 4096,
    parameter DATA_WIDTH = 32,
    // Opt-in responder latency, in clock cycles (WRAP-01 / M1 increment).
    // 0 (default) keeps the historical combinational-ACK behavior byte for
    // byte; > 0 enables a bounded pending-request/countdown responder for
    // classic non-pipelined Wishbone (one outstanding request, request fields
    // held until ACK). Negative values are rejected at elaboration.
    parameter integer ACK_DELAY_CYCLES = 0,
    parameter bit STRICT_ADDRESS_CHECKS = 1'b0
)(
    input  logic        clk,

    input  logic        cyc_i,      // Indica uma transação ativa
    input  logic        stb_i,      // Indica uma solicitação ativa
    input  logic        we_i,       // 1 = Write, 0 = Read
    input  logic [DATA_WIDTH/8-1:0] sel_i,

    input  logic [31:0] addr_i,     // Endereço
    input  logic [DATA_WIDTH-1:0] data_i,
    output logic [DATA_WIDTH-1:0] data_o,

    output logic        ack_o       // Confirmação da transação (agora assíncrona)
);

    localparam BIT_INDEX = $clog2(MEMORY_SIZE) - 1'b1;
    logic [31:0] memory [(MEMORY_SIZE/4)-1:0];
    logic request_active;

    if (STRICT_ADDRESS_CHECKS) begin : gen_address_checks
        // The backing store is word-addressed. Check the whole bus beat,
        // including disabled byte lanes, before truncating the byte address.
        localparam logic [32:0] BEAT_BYTES = 33'(DATA_WIDTH / 8);
        localparam logic [32:0] CAPACITY_BYTES = 33'(MEMORY_SIZE);
        logic word_aligned;
        logic beat_in_range;

        assign word_aligned = addr_i[1:0] == 2'b00;
        assign beat_in_range = {1'b0, addr_i} + BEAT_BYTES <= CAPACITY_BYTES;
        assign request_active = cyc_i && stb_i && word_aligned && beat_in_range;

        always @(posedge clk) begin
            if (cyc_i && stb_i) begin
                if (!word_aligned)
                    $fatal(1, "Memory: misaligned byte address 0x%08h", addr_i);
                else if (!beat_in_range)
                    $fatal(1, "Memory: out-of-range %0d-byte access at 0x%08h (capacity %0d bytes)",
                           BEAT_BYTES, addr_i, CAPACITY_BYTES);
            end
        end
    end else begin : gen_legacy_addressing
        assign request_active = cyc_i && stb_i;
    end

    // Inicialização da memória com arquivo, se fornecido
    initial begin
        if (MEMORY_FILE != "") begin
            $readmemh(MEMORY_FILE, memory);
        end
    end

    if (ACK_DELAY_CYCLES == 0) begin : gen_zero_delay
        // Leitura assíncrona
        for (genvar lane = 0; lane < DATA_WIDTH/32; lane++) begin : READ_LANES
            assign data_o[lane*32 +: 32] = (request_active && !we_i)
                ? memory[(addr_i[BIT_INDEX:2] + lane) % (MEMORY_SIZE/4)] : 32'd0;
        end

        // Resposta assíncrona de ACK (igual ao antigo `response`)
        assign ack_o = request_active;

        // Escrita síncrona
        always_ff @(posedge clk) begin
            if (request_active && we_i) begin
                for (int lane = 0; lane < DATA_WIDTH/32; lane++) begin
                    for (int byte_index = 0; byte_index < 4; byte_index++) begin
                        if (sel_i[lane*4 + byte_index])
                            memory[(addr_i[BIT_INDEX:2] + lane) % (MEMORY_SIZE/4)][byte_index*8 +: 8]
                                <= data_i[lane*32 + byte_index*8 +: 8];
                    end
                end
            end
        end
    end else if (ACK_DELAY_CYCLES > 0) begin : gen_delayed
        // Bounded pending-request/countdown responder (opt-in).
        //
        // Timing contract (classic non-pipelined Wishbone, one outstanding
        // request, fields held until ACK):
        //   * A request first sampled at rising edge N is captured at N.
        //   * ack_o is high immediately before rising edge N + ACK_DELAY_CYCLES
        //     and low at every other cycle.
        //   * Rising edge N + ACK_DELAY_CYCLES is the single completion edge:
        //     a byte-masked write commits exactly there (never on a stalled
        //     edge) and the request retires.
        //   * If cyc_i/stb_i deassert before the response, the pending request
        //     is canceled without write or ACK.
        //   * A new request may be accepted again after the completed cycle;
        //     a one-cycle idle bubble is expected under this profile.
        localparam int CNT_W = $clog2(ACK_DELAY_CYCLES + 1);

        logic pending;
        logic [CNT_W-1:0] countdown;
        logic                we_q;
        logic [31:0]         addr_q;
        logic [DATA_WIDTH/8-1:0] sel_q;
        logic [DATA_WIDTH-1:0]   data_q;

        always_ff @(posedge clk) begin
            if (pending) begin
                if (!request_active) begin
                    // An inactive request cannot complete.
                    pending <= 1'b0;
                end else if (countdown == CNT_W'(1)) begin
                    // Single completion edge: commit the byte-masked write
                    // exactly once, using the fields captured at edge N.
                    if (we_q) begin
                        for (int lane = 0; lane < DATA_WIDTH/32; lane++) begin
                            for (int byte_index = 0; byte_index < 4; byte_index++) begin
                                if (sel_q[lane*4 + byte_index])
                                    memory[(addr_q[BIT_INDEX:2] + lane) % (MEMORY_SIZE/4)][byte_index*8 +: 8]
                                        <= data_q[lane*32 + byte_index*8 +: 8];
                            end
                        end
                    end
                    pending <= 1'b0;
                end else begin
                    countdown <= countdown - 1'b1;
                end
            end else if (request_active) begin
                // First sample of a request: capture fields, start countdown.
                pending   <= 1'b1;
                countdown <= CNT_W'(ACK_DELAY_CYCLES);
                we_q    <= we_i;
                addr_q  <= addr_i;
                sel_q   <= sel_i;
                data_q  <= data_i;
            end
        end

        // Stable read data from the captured address while a read is pending.
        for (genvar lane = 0; lane < DATA_WIDTH/32; lane++) begin : READ_LANES
            assign data_o[lane*32 +: 32] = (pending && !we_q)
                ? memory[(addr_q[BIT_INDEX:2] + lane) % (MEMORY_SIZE/4)] : 32'd0;
        end

        // ACK high only in the cycle immediately before the completion edge.
        // Withdrawal suppresses ACK immediately, before the next rising edge
        // clears pending. Otherwise the responder can acknowledge an idle bus.
        assign ack_o = pending && request_active && (countdown == CNT_W'(1));
    end else begin : gen_negative_delay
        initial $fatal(1, "Memory: ACK_DELAY_CYCLES must be non-negative, got %0d",
                       ACK_DELAY_CYCLES);
    end

endmodule
