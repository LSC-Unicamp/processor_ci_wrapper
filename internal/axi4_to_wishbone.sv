module axi4_to_wishbone_simple #(
    parameter ADDR_WIDTH = 32,
    parameter DATA_WIDTH = 32,
    parameter ID_WIDTH   = 4,
    parameter bit ACCEPTED_HANDSHAKE_OPT_IN = 1'b0,
    parameter bit SINGLE_ALIGNED_ADDR_GUARD = 1'b0
)(
    input  logic clk,
    input  logic rst_n,

    // AXI Write Address Channel
    input  logic [ID_WIDTH-1:0]    AXI_AWID,
    input  logic [ADDR_WIDTH-1:0]  AXI_AWADDR,
    input  logic                   AXI_AWVALID,
    output logic                   AXI_AWREADY,

    // AXI Write Data Channel
    input  logic [DATA_WIDTH-1:0]  AXI_WDATA,
    input  logic [(DATA_WIDTH/8)-1:0] AXI_WSTRB,
    input  logic                   AXI_WVALID,
    output logic                   AXI_WREADY,

    // AXI Write Response Channel
    output logic [ID_WIDTH-1:0]    AXI_BID,
    output logic [1:0]             AXI_BRESP,
    output logic                   AXI_BVALID,
    input  logic                   AXI_BREADY,

    // AXI Read Address Channel
    input  logic [ID_WIDTH-1:0]    AXI_ARID,
    input  logic [ADDR_WIDTH-1:0]  AXI_ARADDR,
    input  logic                   AXI_ARVALID,
    output logic                   AXI_ARREADY,

    // AXI Read Data Channel
    output logic [ID_WIDTH-1:0]    AXI_RID,
    output logic [DATA_WIDTH-1:0]  AXI_RDATA,
    output logic [1:0]             AXI_RRESP,
    output logic                   AXI_RVALID,
    input  logic                   AXI_RREADY,

    // Wishbone Interface
    output logic                   WB_CYC,
    output logic                   WB_STB,
    output logic                   WB_WE,
    output logic [ADDR_WIDTH-1:0]  WB_ADDR,
    output logic [DATA_WIDTH-1:0]  WB_WDATA,
    output logic [(DATA_WIDTH/8)-1:0] WB_SEL,
    input  logic [DATA_WIDTH-1:0]  WB_RDATA,
    input  logic                   WB_ACK
);

    if (!ACCEPTED_HANDSHAKE_OPT_IN) begin : gen_legacy
    // Estados
    typedef enum logic [2:0] {
        IDLE,
        WB_WRITE,
        WB_WRITE_RESP,
        WB_READ,
        WB_READ_RESP
    } state_t;

    state_t state, next_state;

    // Registradores internos
    logic [ADDR_WIDTH-1:0] addr_reg;
    logic [DATA_WIDTH-1:0] wdata_reg;
    logic [DATA_WIDTH-1:0] rdata_reg;
    logic [(DATA_WIDTH/8)-1:0] wstrb_reg;
    logic [ID_WIDTH-1:0] id_reg;
    logic is_write;

    // FSM principal
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
        end else begin
            state <= next_state;
        end
    end

    always_comb begin
        // Defaults
        AXI_BVALID  = 0;
        AXI_BRESP   = 2'b00;
        AXI_BID     = id_reg;

        AXI_RVALID  = 0;
        AXI_RRESP   = 2'b00;
        AXI_RDATA   = (state == WB_READ_RESP) ? rdata_reg : WB_RDATA;
        AXI_RID     = id_reg;

        WB_CYC  = 0;
        WB_STB  = 0;
        WB_WE   = 0;
        WB_ADDR = addr_reg;
        WB_WDATA = wdata_reg;
        WB_SEL = wstrb_reg;

        next_state = state;

        case (state)
            IDLE: begin
                if (AXI_AWVALID && AXI_WVALID) begin
                    next_state = WB_WRITE;
                end else if (AXI_ARVALID) begin
                    next_state = WB_READ;
                end
            end

            WB_WRITE: begin
                WB_CYC = 1;
                WB_STB = 1;
                WB_WE  = 1;
                if (WB_ACK) begin
                    next_state = WB_WRITE_RESP;
                end
            end

            WB_WRITE_RESP: begin
                AXI_BVALID = 1;
                if (AXI_BREADY) begin
                    next_state = IDLE;
                end
            end

            WB_READ: begin
                WB_CYC = 1;
                WB_STB = 1;
                if (WB_ACK) begin
                    next_state = WB_READ_RESP;
                end
            end

            WB_READ_RESP: begin
                AXI_RVALID = 1;
                if (AXI_RREADY) begin
                    next_state = IDLE;
                end
            end
        endcase
    end

    // Captura de endereço/dados
    always_ff @(posedge clk or negedge rst_n) begin
        AXI_ARREADY <= 0;
        AXI_AWREADY <= 0;
        AXI_WREADY  <= 0;
        
        if (!rst_n) begin
            addr_reg <= 0;
            wdata_reg <= 0;
            rdata_reg <= 0;
            wstrb_reg <= 0;
            id_reg <= 0;
        end else begin
            if (state == WB_READ && WB_ACK) begin
                rdata_reg <= WB_RDATA;
            end
            if (state == IDLE) begin
                if (AXI_AWVALID && AXI_WVALID) begin
                    addr_reg  <= AXI_AWADDR;
                    wdata_reg <= AXI_WDATA;
                    wstrb_reg <= AXI_WSTRB;
                    id_reg    <= AXI_AWID;
                    AXI_AWREADY <= 1;
                    AXI_WREADY  <= 1;
                end else if (AXI_ARVALID) begin
                    addr_reg  <= AXI_ARADDR;
                    id_reg    <= AXI_ARID;
                    AXI_ARREADY <= 1;
                end
            end
        end
    end
    end else begin : gen_accepted_handshake
        typedef enum logic [2:0] {
            WAIT_AXI,
            WB_WRITE,
            WRITE_RESPONSE,
            WB_READ,
            READ_RESPONSE,
            WRITE_ERROR,
            READ_ERROR
        } state_t;

        state_t state;
        logic have_aw, have_w;
        logic [ADDR_WIDTH-1:0] addr_reg;
        logic [DATA_WIDTH-1:0] wdata_reg, rdata_reg;
        logic [(DATA_WIDTH/8)-1:0] wstrb_reg;
        logic [ID_WIDTH-1:0] id_reg;
        logic aw_accept, w_accept, ar_accept;

        assign AXI_AWREADY = (state == WAIT_AXI) && !have_aw;
        assign AXI_WREADY = (state == WAIT_AXI) && !have_w;
        assign AXI_ARREADY = (state == WAIT_AXI) && !have_aw && !have_w &&
                             !AXI_AWVALID && !AXI_WVALID;
        assign aw_accept = AXI_AWVALID && AXI_AWREADY;
        assign w_accept = AXI_WVALID && AXI_WREADY;
        assign ar_accept = AXI_ARVALID && AXI_ARREADY;

        assign WB_CYC = (state == WB_WRITE) || (state == WB_READ);
        assign WB_STB = WB_CYC;
        assign WB_WE = (state == WB_WRITE);
        assign WB_ADDR = addr_reg;
        assign WB_WDATA = wdata_reg;
        assign WB_SEL = wstrb_reg;
        assign AXI_BID = id_reg;
        assign AXI_BRESP = (state == WRITE_ERROR) ? 2'b10 : 2'b00;
        assign AXI_BVALID = (state == WRITE_RESPONSE) || (state == WRITE_ERROR);
        assign AXI_RID = id_reg;
        assign AXI_RRESP = (state == READ_ERROR) ? 2'b10 : 2'b00;
        assign AXI_RDATA = (state == READ_ERROR) ? '0 : rdata_reg;
        assign AXI_RVALID = (state == READ_RESPONSE) || (state == READ_ERROR);

        always_ff @(posedge clk or negedge rst_n) begin
            if (!rst_n) begin
                state <= WAIT_AXI;
                have_aw <= 1'b0;
                have_w <= 1'b0;
                addr_reg <= '0;
                wdata_reg <= '0;
                rdata_reg <= '0;
                wstrb_reg <= '0;
                id_reg <= '0;
            end else begin
                case (state)
                    WAIT_AXI: begin
                        if (aw_accept) begin
                            addr_reg <= AXI_AWADDR;
                            id_reg <= AXI_AWID;
                            have_aw <= 1'b1;
                        end
                        if (w_accept) begin
                            wdata_reg <= AXI_WDATA;
                            wstrb_reg <= AXI_WSTRB;
                            have_w <= 1'b1;
                        end
                        if ((have_aw || aw_accept) && (have_w || w_accept)) begin
                            have_aw <= 1'b0;
                            have_w <= 1'b0;
                            if (SINGLE_ALIGNED_ADDR_GUARD &&
                                ((have_aw ? addr_reg : AXI_AWADDR) & 32'h3) != 0)
                                state <= WRITE_ERROR;
                            else
                                state <= WB_WRITE;
                        end else if (ar_accept) begin
                            addr_reg <= AXI_ARADDR;
                            id_reg <= AXI_ARID;
                            wstrb_reg <= '1;
                            if (SINGLE_ALIGNED_ADDR_GUARD &&
                                (AXI_ARADDR & 32'h3) != 0)
                                state <= READ_ERROR;
                            else
                                state <= WB_READ;
                        end
                    end
                    WB_WRITE: if (WB_ACK) state <= WRITE_RESPONSE;
                    WRITE_RESPONSE: if (AXI_BREADY) state <= WAIT_AXI;
                    WB_READ: if (WB_ACK) begin
                        rdata_reg <= WB_RDATA;
                        state <= READ_RESPONSE;
                    end
                    READ_RESPONSE: if (AXI_RREADY) state <= WAIT_AXI;
                    WRITE_ERROR: if (AXI_BREADY) state <= WAIT_AXI;
                    READ_ERROR: if (AXI_RREADY) state <= WAIT_AXI;
                    default: state <= WAIT_AXI;
                endcase
            end
        end
    end

endmodule
