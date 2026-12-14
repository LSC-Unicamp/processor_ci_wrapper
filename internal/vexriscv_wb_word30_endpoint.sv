// One bounded VexRiscv Wishbone endpoint to a 32-bit byte-address sink.
// The sink must attest quiescence after reset or an aborted request.
module vexriscv_wb_word30_endpoint #(
    parameter bit READ_ONLY = 1'b0
) (
    input  logic        clk,
    input  logic        reset,
    input  logic        sink_quiesced_i,
    input  logic        cpu_cyc_i,
    input  logic        cpu_stb_i,
    input  logic        cpu_we_i,
    input  logic [3:0]  cpu_sel_i,
    input  logic [29:0] cpu_adr_i,
    input  logic [31:0] cpu_dat_o_i,
    input  logic [2:0]  cpu_cti_i,
    input  logic [1:0]  cpu_bte_i,
    output logic [31:0] cpu_dat_i_o,
    output logic        cpu_ack_o,
    output logic        cpu_err_o,
    output logic        wb_cyc_o,
    output logic        wb_stb_o,
    output logic        wb_we_o,
    output logic [3:0]  wb_sel_o,
    output logic [31:0] wb_adr_o,
    output logic [31:0] wb_dat_o,
    input  logic [31:0] wb_dat_i,
    input  logic        wb_ack_i,
    input  logic        wb_err_i
);
    typedef enum logic [2:0] {
        WAIT_QUIET, IDLE, REQUEST, RESPONSE,
        BURST_NEXT, REARM, DRAIN, DRAIN_QUIET
    } state_t;
    state_t state;
    logic [29:0] saved_adr, expected_next;
    logic [31:0] saved_wdata, saved_rdata;
    logic [3:0] saved_sel;
    logic [2:0] saved_cti;
    logic [1:0] saved_bte;
    logic saved_we, response_error, response_from_sink;
    logic legal_controls;

    always_comb begin
        legal_controls = 1'b1;
        case (cpu_bte_i)
            2'b00: ;
            default: legal_controls = 1'b0;
        endcase
        case (cpu_cti_i)
            3'b000, 3'b010, 3'b111: ;
            default: legal_controls = 1'b0;
        endcase
        if (READ_ONLY) begin
            case ({cpu_we_i, cpu_sel_i})
                5'b0_1111: ;
                default: legal_controls = 1'b0;
            endcase
        end
        if (cpu_cti_i == 3'b010 && cpu_adr_i == 30'h3fff_ffff)
            legal_controls = 1'b0;
    end

    assign wb_cyc_o = (state == REQUEST) && !reset;
    assign wb_stb_o = wb_cyc_o;
    assign wb_we_o = READ_ONLY ? 1'b0 : saved_we;
    assign wb_sel_o = READ_ONLY ? 4'hf : saved_sel;
    assign wb_adr_o = {saved_adr, 2'b00};
    assign wb_dat_o = READ_ONLY ? 32'b0 : saved_wdata;
    assign cpu_dat_i_o = saved_rdata;
    assign cpu_ack_o = (state == RESPONSE) && !response_error && !reset;
    assign cpu_err_o = (state == RESPONSE) && response_error && !reset;

    always_ff @(posedge clk) begin
        if (reset) begin
            // An already issued request cannot be canceled at an unreset
            // sink. Keep its response fenced until it arrives or the sink
            // explicitly certifies quiescence.
            if (state == REQUEST || state == DRAIN || state == DRAIN_QUIET)
                state <= DRAIN;
            else
                state <= WAIT_QUIET;
            saved_adr <= '0;
            expected_next <= '0;
            saved_wdata <= '0;
            saved_rdata <= '0;
            saved_sel <= '0;
            saved_cti <= '0;
            saved_bte <= '0;
            saved_we <= 1'b0;
            response_error <= 1'b0;
            response_from_sink <= 1'b0;
        end else begin
            case (state)
                WAIT_QUIET: if (sink_quiesced_i && !wb_ack_i && !wb_err_i)
                    state <= IDLE;
                IDLE: begin
                    if (wb_ack_i || wb_err_i)
                        state <= DRAIN_QUIET;
                    else if (cpu_cyc_i && cpu_stb_i) begin
                        saved_cti <= cpu_cti_i;
                        if (!legal_controls) begin
                            response_error <= 1'b1;
                            response_from_sink <= 1'b0;
                            state <= RESPONSE;
                        end else begin
                            saved_adr <= cpu_adr_i;
                            expected_next <= cpu_adr_i + 30'd1;
                            saved_wdata <= cpu_dat_o_i;
                            saved_sel <= cpu_sel_i;
                            saved_bte <= cpu_bte_i;
                            saved_we <= cpu_we_i;
                            state <= REQUEST;
                        end
                    end
                end
                REQUEST: begin
                    if (!cpu_cyc_i || !cpu_stb_i)
                        state <= DRAIN;
                    else if (wb_ack_i || wb_err_i) begin
                        response_error <= wb_err_i;
                        response_from_sink <= 1'b1;
                        saved_rdata <= wb_err_i ? 32'b0 : wb_dat_i;
                        state <= RESPONSE;
                    end
                end
                RESPONSE: begin
                    // The pinned Vex source advances a continuing beat on
                    // either sink ACK or ERR. A local control ERR did not
                    // issue a beat and must still rearm without continuing.
                    if (response_from_sink && saved_cti == 3'b010)
                        state <= BURST_NEXT;
                    else
                        state <= REARM;
                    // Retain sink provenance through REARM so a changed
                    // classic command can be distinguished from a held one.
                end
                BURST_NEXT: begin
                    if (!cpu_cyc_i) begin
                        response_from_sink <= 1'b0;
                        state <= IDLE;
                    end else if (!wb_ack_i && !wb_err_i && cpu_stb_i) begin
                        saved_cti <= cpu_cti_i;
                        if (!legal_controls || cpu_adr_i != expected_next ||
                                cpu_cti_i == 3'b000) begin
                            response_error <= 1'b1;
                            response_from_sink <= 1'b0;
                            state <= RESPONSE;
                        end else begin
                            saved_adr <= cpu_adr_i;
                            expected_next <= cpu_adr_i + 30'd1;
                            saved_wdata <= cpu_dat_o_i;
                            saved_sel <= cpu_sel_i;
                            saved_bte <= cpu_bte_i;
                            saved_we <= cpu_we_i;
                            state <= REQUEST;
                        end
                    end
                end
                REARM: begin
                    if (!cpu_cyc_i || !cpu_stb_i) begin
                        response_from_sink <= 1'b0;
                        state <= IDLE;
                    end else if (response_from_sink && saved_cti == 3'b000 &&
                            (cpu_cti_i == 3'b000 || cpu_cti_i == 3'b010) &&
                            !wb_ack_i && !wb_err_i &&
                            legal_controls &&
                            (cpu_we_i != saved_we || cpu_adr_i != saved_adr ||
                             cpu_sel_i != saved_sel || cpu_bte_i != saved_bte ||
                             (cpu_we_i && saved_we && cpu_dat_o_i != saved_wdata))) begin
                        // Continuous classic requests require an observable
                        // change; identical held fields cannot be reissued.
                        saved_adr <= cpu_adr_i;
                        expected_next <= cpu_adr_i + 30'd1;
                        saved_wdata <= cpu_dat_o_i;
                        saved_sel <= cpu_sel_i;
                        saved_cti <= cpu_cti_i;
                        saved_bte <= cpu_bte_i;
                        saved_we <= cpu_we_i;
                        response_from_sink <= 1'b0;
                        state <= REQUEST;
                    end
                end
                DRAIN: begin
                    if (wb_ack_i || wb_err_i)
                        state <= DRAIN_QUIET;
                    else if (sink_quiesced_i)
                        state <= IDLE;
                end
                DRAIN_QUIET: if (!wb_ack_i && !wb_err_i)
                    state <= IDLE;
                default: state <= WAIT_QUIET;
            endcase
        end
    end
endmodule
