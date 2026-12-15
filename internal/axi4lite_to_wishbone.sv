module AXI4Lite_to_Wishbone #(
    parameter ADDR_WIDTH = 32,
    parameter DATA_WIDTH = 32,
    parameter DECOUPLED_WRITE_OPT_IN = 0,
    parameter SINGLE_ALIGNED_ADDR_GUARD = 0
)(
    input  logic                  ACLK,
    input  logic                  ARESETN,

    // AXI4-Lite Slave Interface
    input  logic [ADDR_WIDTH-1:0] AWADDR,
    input  logic [2:0]            AWPROT,
    input  logic                  AWVALID,
    output logic                  AWREADY,

    input  logic [DATA_WIDTH-1:0] WDATA,
    input  logic [(DATA_WIDTH/8)-1:0] WSTRB,
    input  logic                  WVALID,
    output logic                  WREADY,

    output logic [1:0]            BRESP,
    output logic                  BVALID,
    input  logic                  BREADY,

    input  logic [ADDR_WIDTH-1:0] ARADDR,
    input  logic [2:0]            ARPROT,
    input  logic                  ARVALID,
    output logic                  ARREADY,

    output logic [DATA_WIDTH-1:0] RDATA,
    output logic [1:0]            RRESP,
    output logic                  RVALID,
    input  logic                  RREADY,

    // Wishbone Master Interface
    output logic [ADDR_WIDTH-1:0] wb_adr_o,
    output logic [DATA_WIDTH-1:0] wb_dat_o,
    output logic                  wb_we_o,
    output logic                  wb_stb_o,
    output logic                  wb_cyc_o,
    output logic [(DATA_WIDTH/8)-1:0] wb_sel_o,
    input  logic [DATA_WIDTH-1:0] wb_dat_i,
    input  logic                  wb_ack_i,
    input  logic                  wb_err_i
);

    if (!DECOUPLED_WRITE_OPT_IN) begin : legacy
    // Estado interno
    typedef enum logic [1:0] {
        IDLE,
        WRITE,
        READ
    } state_t;

    state_t state;

    always_ff @(posedge ACLK or negedge ARESETN) begin
        if (!ARESETN) begin
            state    <= IDLE;
            AWREADY  <= 0;
            WREADY   <= 0;
            BVALID   <= 0;
            ARREADY  <= 0;
            RVALID   <= 0;
            wb_cyc_o <= 0;
            wb_stb_o <= 0;
            wb_we_o  <= 0;
        end else begin
            unique case (state)
                IDLE: begin
                    AWREADY <= 1;
                    ARREADY <= 1;
                    BVALID  <= 0;
                    RVALID  <= 0;

                    if (AWVALID && AWREADY) begin
                        wb_adr_o <= AWADDR;
                        wb_we_o  <= 1;
                        wb_dat_o <= WDATA;
                        wb_sel_o <= WSTRB;
                        wb_cyc_o <= 1;
                        wb_stb_o <= 1;
                        AWREADY  <= 0;
                        WREADY   <= 1;
                        state    <= WRITE;
                    end
                    else if (ARVALID && ARREADY) begin
                        wb_adr_o <= ARADDR;
                        wb_we_o  <= 0;
                        wb_cyc_o <= 1;
                        wb_stb_o <= 1;
                        ARREADY  <= 0;
                        state    <= READ;
                    end
                end

                WRITE: begin
                    if (WVALID && WREADY) begin
                        WREADY <= 0;
                    end

                    if (wb_ack_i) begin
                        wb_cyc_o <= 0;
                        wb_stb_o <= 0;
                        BVALID   <= 1;
                        BRESP    <= (wb_err_i) ? 2'b10 : 2'b00; // 2'b10 = SLVERR, 2'b00 = OKAY
                        state    <= IDLE;
                    end
                end

                READ: begin
                    if (wb_ack_i) begin
                        wb_cyc_o <= 0;
                        wb_stb_o <= 0;
                        RDATA    <= wb_dat_i;
                        RRESP    <= (wb_err_i) ? 2'b10 : 2'b00; // 2'b10 = SLVERR, 2'b00 = OKAY
                        RVALID   <= 1;
                        state    <= IDLE;
                    end
                end

                default: state <= IDLE;
            endcase
        end
    end
    end else begin : decoupled_write
        typedef enum logic [2:0] {
            READY_FOR_REQUEST, COLLECT_WRITE, WRITE_WAIT_ACK,
            READ_WAIT_ACK, WRITE_RESPONSE, READ_RESPONSE
        } state_t;
        state_t state;
        logic have_aw, have_w;
        logic [ADDR_WIDTH-1:0] saved_awaddr;
        logic [DATA_WIDTH-1:0] saved_wdata;
        logic [(DATA_WIDTH/8)-1:0] saved_wstrb;
        logic take_aw, take_w;

        always_comb begin
            AWREADY = (state == READY_FOR_REQUEST || state == COLLECT_WRITE) && !have_aw;
            WREADY = (state == READY_FOR_REQUEST || state == COLLECT_WRITE) && !have_w;
            // A write request has priority if request channels arrive together.
            ARREADY = (state == READY_FOR_REQUEST) && !AWVALID && !WVALID;
            take_aw = AWVALID && AWREADY;
            take_w = WVALID && WREADY;
        end

        always_ff @(posedge ACLK or negedge ARESETN) begin
            if (!ARESETN) begin
                state <= READY_FOR_REQUEST;
                have_aw <= 0;
                have_w <= 0;
                saved_awaddr <= '0;
                saved_wdata <= '0;
                saved_wstrb <= '0;
                BVALID <= 0;
                BRESP <= 0;
                RVALID <= 0;
                RRESP <= 0;
                RDATA <= '0;
                wb_adr_o <= '0;
                wb_dat_o <= '0;
                wb_sel_o <= '0;
                wb_we_o <= 0;
                wb_cyc_o <= 0;
                wb_stb_o <= 0;
            end else begin
                unique case (state)
                    READY_FOR_REQUEST, COLLECT_WRITE: begin
                        if (take_aw) begin
                            saved_awaddr <= AWADDR;
                            have_aw <= 1;
                        end
                        if (take_w) begin
                            saved_wdata <= WDATA;
                            saved_wstrb <= WSTRB;
                            have_w <= 1;
                        end
                        if ((have_aw || take_aw) && (have_w || take_w)) begin
                            have_aw <= 0;
                            have_w <= 0;
                            if (SINGLE_ALIGNED_ADDR_GUARD &&
                                ((have_aw ? saved_awaddr : AWADDR) & 32'h3) != 0) begin
                                BRESP <= 2'b10;
                                BVALID <= 1;
                                state <= WRITE_RESPONSE;
                            end else begin
                                wb_adr_o <= have_aw ? saved_awaddr : AWADDR;
                                wb_dat_o <= have_w ? saved_wdata : WDATA;
                                wb_sel_o <= have_w ? saved_wstrb : WSTRB;
                                wb_we_o <= 1;
                                wb_cyc_o <= 1;
                                wb_stb_o <= 1;
                                state <= WRITE_WAIT_ACK;
                            end
                        end else if (take_aw || take_w || state == COLLECT_WRITE) begin
                            state <= COLLECT_WRITE;
                        end else if (ARVALID && ARREADY) begin
                            if (SINGLE_ALIGNED_ADDR_GUARD && (ARADDR & 32'h3) != 0) begin
                                RDATA <= '0;
                                RRESP <= 2'b10;
                                RVALID <= 1;
                                state <= READ_RESPONSE;
                            end else begin
                                wb_adr_o <= ARADDR;
                                wb_we_o <= 0;
                                // A read selects the full returned word.
                                wb_sel_o <= '1;
                                wb_cyc_o <= 1;
                                wb_stb_o <= 1;
                                state <= READ_WAIT_ACK;
                            end
                        end
                    end
                    WRITE_WAIT_ACK: if (wb_ack_i) begin
                        wb_cyc_o <= 0;
                        wb_stb_o <= 0;
                        BRESP <= wb_err_i ? 2'b10 : 2'b00;
                        BVALID <= 1;
                        state <= WRITE_RESPONSE;
                    end
                    READ_WAIT_ACK: if (wb_ack_i) begin
                        wb_cyc_o <= 0;
                        wb_stb_o <= 0;
                        RDATA <= wb_dat_i;
                        RRESP <= wb_err_i ? 2'b10 : 2'b00;
                        RVALID <= 1;
                        state <= READ_RESPONSE;
                    end
                    WRITE_RESPONSE: if (BREADY) begin
                        BVALID <= 0;
                        state <= READY_FOR_REQUEST;
                    end
                    READ_RESPONSE: if (RREADY) begin
                        RVALID <= 0;
                        state <= READY_FOR_REQUEST;
                    end
                    default: state <= READY_FOR_REQUEST;
                endcase
            end
        end
    end
endmodule
