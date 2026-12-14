library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity axi4_to_wishbone_simple is
  generic (
    ADDR_WIDTH : natural := 32;
    DATA_WIDTH : natural := 32;
    ID_WIDTH   : natural := 4;
    HOLD_READ_DATA_OPT_IN : boolean := false;
    ACCEPTED_HANDSHAKE_OPT_IN : boolean := false;
    SINGLE_ALIGNED_ADDR_GUARD : boolean := false
  );
  port (
    clk   : in  std_logic;
    rst_n : in  std_logic;

    --------------------------------------------------------------------------
    -- AXI Write Address Channel
    --------------------------------------------------------------------------
    AXI_AWID    : in  std_logic_vector(ID_WIDTH-1 downto 0);
    AXI_AWADDR  : in  std_logic_vector(ADDR_WIDTH-1 downto 0);
    AXI_AWVALID : in  std_logic;
    AXI_AWREADY : out std_logic;

    --------------------------------------------------------------------------
    -- AXI Write Data Channel
    --------------------------------------------------------------------------
    AXI_WDATA   : in  std_logic_vector(DATA_WIDTH-1 downto 0);
    AXI_WSTRB   : in  std_logic_vector((DATA_WIDTH/8)-1 downto 0);
    AXI_WVALID  : in  std_logic;
    AXI_WREADY  : out std_logic;

    --------------------------------------------------------------------------
    -- AXI Write Response Channel
    --------------------------------------------------------------------------
    AXI_BID     : out std_logic_vector(ID_WIDTH-1 downto 0);
    AXI_BRESP   : out std_logic_vector(1 downto 0);
    AXI_BVALID  : out std_logic;
    AXI_BREADY  : in  std_logic;

    --------------------------------------------------------------------------
    -- AXI Read Address Channel
    --------------------------------------------------------------------------
    AXI_ARID    : in  std_logic_vector(ID_WIDTH-1 downto 0);
    AXI_ARADDR  : in  std_logic_vector(ADDR_WIDTH-1 downto 0);
    AXI_ARVALID : in  std_logic;
    AXI_ARREADY : out std_logic;

    --------------------------------------------------------------------------
    -- AXI Read Data Channel
    --------------------------------------------------------------------------
    AXI_RID     : out std_logic_vector(ID_WIDTH-1 downto 0);
    AXI_RDATA   : out std_logic_vector(DATA_WIDTH-1 downto 0);
    AXI_RRESP   : out std_logic_vector(1 downto 0);
    AXI_RVALID  : out std_logic;
    AXI_RREADY  : in  std_logic;

    --------------------------------------------------------------------------
    -- Wishbone Interface
    --------------------------------------------------------------------------
    WB_CYC    : out std_logic;
    WB_STB    : out std_logic;
    WB_WE     : out std_logic;
    WB_ADDR   : out std_logic_vector(ADDR_WIDTH-1 downto 0);
    WB_WDATA  : out std_logic_vector(DATA_WIDTH-1 downto 0);
    WB_SEL    : out std_logic_vector((DATA_WIDTH/8)-1 downto 0);
    WB_RDATA  : in  std_logic_vector(DATA_WIDTH-1 downto 0);
    WB_ACK    : in  std_logic
  );
end entity axi4_to_wishbone_simple;

architecture rtl of axi4_to_wishbone_simple is

  --------------------------------------------------------------------------
  -- FSM States
  --------------------------------------------------------------------------
  type state_t is (
    IDLE,
    WB_WRITE,
    WB_WRITE_RESP,
    WB_READ,
    WB_READ_RESP
  );

  signal state      : state_t;
  signal next_state : state_t;

  --------------------------------------------------------------------------
  -- Internal Registers
  --------------------------------------------------------------------------
  signal addr_reg  : std_logic_vector(ADDR_WIDTH-1 downto 0);
  signal wdata_reg : std_logic_vector(DATA_WIDTH-1 downto 0);
  signal rdata_reg : std_logic_vector(DATA_WIDTH-1 downto 0);
  signal wstrb_reg : std_logic_vector((DATA_WIDTH/8)-1 downto 0);
  signal id_reg    : std_logic_vector(ID_WIDTH-1 downto 0);

begin

  legacy : if not ACCEPTED_HANDSHAKE_OPT_IN generate

  --------------------------------------------------------------------------
  -- FSM State Register
  --------------------------------------------------------------------------
  process(clk, rst_n)
  begin
    if rst_n = '0' then
      state <= IDLE;
    elsif rising_edge(clk) then
      state <= next_state;
    end if;
  end process;

  --------------------------------------------------------------------------
  -- FSM Combinational Logic
  --------------------------------------------------------------------------
  process(all)
  begin

    ------------------------------------------------------------------------
    -- Defaults
    ------------------------------------------------------------------------
    AXI_BVALID <= '0';
    AXI_BRESP  <= "00";
    AXI_BID    <= id_reg;

    AXI_RVALID <= '0';
    AXI_RRESP  <= "00";
    if HOLD_READ_DATA_OPT_IN and state = WB_READ_RESP then
      AXI_RDATA <= rdata_reg;
    else
      AXI_RDATA <= WB_RDATA;
    end if;
    AXI_RID    <= id_reg;

    WB_CYC   <= '0';
    WB_STB   <= '0';
    WB_WE    <= '0';
    WB_ADDR  <= addr_reg;
    WB_WDATA <= wdata_reg;
    WB_SEL   <= wstrb_reg;

    next_state <= state;

    ------------------------------------------------------------------------
    -- FSM
    ------------------------------------------------------------------------
    case state is

      ----------------------------------------------------------------------
      when IDLE =>
        if (AXI_AWVALID = '1') and (AXI_WVALID = '1') then
          next_state <= WB_WRITE;

        elsif AXI_ARVALID = '1' then
          next_state <= WB_READ;
        end if;

      ----------------------------------------------------------------------
      when WB_WRITE =>

        WB_CYC <= '1';
        WB_STB <= '1';
        WB_WE  <= '1';

        if WB_ACK = '1' then
          next_state <= WB_WRITE_RESP;
        end if;

      ----------------------------------------------------------------------
      when WB_WRITE_RESP =>

        AXI_BVALID <= '1';

        if AXI_BREADY = '1' then
          next_state <= IDLE;
        end if;

      ----------------------------------------------------------------------
      when WB_READ =>

        WB_CYC <= '1';
        WB_STB <= '1';

        if WB_ACK = '1' then
          next_state <= WB_READ_RESP;
        end if;

      ----------------------------------------------------------------------
      when WB_READ_RESP =>

        AXI_RVALID <= '1';

        if AXI_RREADY = '1' then
          next_state <= IDLE;
        end if;

    end case;
  end process;

  --------------------------------------------------------------------------
  -- Address/Data Capture Logic
  --------------------------------------------------------------------------
  process(clk, rst_n)
  begin

    if rst_n = '0' then

      AXI_ARREADY <= '0';
      AXI_AWREADY <= '0';
      AXI_WREADY  <= '0';

      addr_reg  <= (others => '0');
      wdata_reg <= (others => '0');
      rdata_reg <= (others => '0');
      wstrb_reg <= (others => '0');
      id_reg    <= (others => '0');

    elsif rising_edge(clk) then

      ----------------------------------------------------------------------
      -- Default deassertions
      ----------------------------------------------------------------------
      AXI_ARREADY <= '0';
      AXI_AWREADY <= '0';
      AXI_WREADY  <= '0';

      if state = WB_READ and WB_ACK = '1' then
        rdata_reg <= WB_RDATA;
      end if;

      if state = IDLE then

        --------------------------------------------------------------------
        -- Write transaction capture
        --------------------------------------------------------------------
        if (AXI_AWVALID = '1') and (AXI_WVALID = '1') then

          addr_reg  <= AXI_AWADDR;
          wdata_reg <= AXI_WDATA;
          wstrb_reg <= AXI_WSTRB;
          id_reg    <= AXI_AWID;

          AXI_AWREADY <= '1';
          AXI_WREADY  <= '1';

        --------------------------------------------------------------------
        -- Read transaction capture
        --------------------------------------------------------------------
        elsif AXI_ARVALID = '1' then

          addr_reg <= AXI_ARADDR;
          id_reg   <= AXI_ARID;

          AXI_ARREADY <= '1';

        end if;
      end if;
    end if;
  end process;

  end generate legacy;

  accepted_handshake : if ACCEPTED_HANDSHAKE_OPT_IN generate
    type selected_state_t is (WAIT_AXI, WB_WRITE_SELECTED, WRITE_RESPONSE,
                              WB_READ_SELECTED, READ_RESPONSE, WRITE_ERROR,
                              READ_ERROR);
    signal selected_state : selected_state_t;
    signal have_aw, have_w : std_logic;
    signal awready_s, wready_s, arready_s : std_logic;
    signal selected_addr : std_logic_vector(ADDR_WIDTH-1 downto 0);
    signal selected_wdata, selected_rdata : std_logic_vector(DATA_WIDTH-1 downto 0);
    signal selected_wstrb : std_logic_vector((DATA_WIDTH/8)-1 downto 0);
    signal selected_id : std_logic_vector(ID_WIDTH-1 downto 0);
  begin
    awready_s <= '1' when rst_n = '1' and selected_state = WAIT_AXI and have_aw = '0' else '0';
    wready_s <= '1' when rst_n = '1' and selected_state = WAIT_AXI and have_w = '0' else '0';
    arready_s <= '1' when rst_n = '1' and selected_state = WAIT_AXI and
                          have_aw = '0' and have_w = '0' and
                          AXI_AWVALID = '0' and AXI_WVALID = '0' else '0';
    AXI_AWREADY <= awready_s;
    AXI_WREADY <= wready_s;
    AXI_ARREADY <= arready_s;
    WB_CYC <= '1' when selected_state = WB_WRITE_SELECTED or
                       selected_state = WB_READ_SELECTED else '0';
    WB_STB <= '1' when selected_state = WB_WRITE_SELECTED or
                       selected_state = WB_READ_SELECTED else '0';
    WB_WE <= '1' when selected_state = WB_WRITE_SELECTED else '0';
    WB_ADDR <= selected_addr;
    WB_WDATA <= selected_wdata;
    WB_SEL <= selected_wstrb;
    AXI_BID <= selected_id;
    AXI_BRESP <= "10" when selected_state = WRITE_ERROR else "00";
    AXI_BVALID <= '1' when selected_state = WRITE_RESPONSE or
                           selected_state = WRITE_ERROR else '0';
    AXI_RID <= selected_id;
    AXI_RRESP <= "10" when selected_state = READ_ERROR else "00";
    AXI_RDATA <= (others => '0') when selected_state = READ_ERROR else selected_rdata;
    AXI_RVALID <= '1' when selected_state = READ_RESPONSE or
                           selected_state = READ_ERROR else '0';

    process(clk, rst_n)
      variable aw_accept, w_accept : boolean;
    begin
      if rst_n = '0' then
        selected_state <= WAIT_AXI;
        have_aw <= '0';
        have_w <= '0';
        selected_addr <= (others => '0');
        selected_wdata <= (others => '0');
        selected_rdata <= (others => '0');
        selected_wstrb <= (others => '0');
        selected_id <= (others => '0');
      elsif rising_edge(clk) then
        case selected_state is
          when WAIT_AXI =>
            aw_accept := AXI_AWVALID = '1' and awready_s = '1';
            w_accept := AXI_WVALID = '1' and wready_s = '1';
            if aw_accept then
              selected_addr <= AXI_AWADDR;
              selected_id <= AXI_AWID;
              have_aw <= '1';
            end if;
            if w_accept then
              selected_wdata <= AXI_WDATA;
              selected_wstrb <= AXI_WSTRB;
              have_w <= '1';
            end if;
            if (have_aw = '1' or aw_accept) and (have_w = '1' or w_accept) then
              have_aw <= '0';
              have_w <= '0';
              if SINGLE_ALIGNED_ADDR_GUARD and
                 ((have_aw = '1' and selected_addr(1 downto 0) /= "00") or
                  (have_aw = '0' and AXI_AWADDR(1 downto 0) /= "00")) then
                selected_state <= WRITE_ERROR;
              else
                selected_state <= WB_WRITE_SELECTED;
              end if;
            elsif AXI_ARVALID = '1' and arready_s = '1' then
              selected_addr <= AXI_ARADDR;
              selected_id <= AXI_ARID;
              selected_wstrb <= (others => '1');
              if SINGLE_ALIGNED_ADDR_GUARD and AXI_ARADDR(1 downto 0) /= "00" then
                selected_state <= READ_ERROR;
              else
                selected_state <= WB_READ_SELECTED;
              end if;
            end if;
          when WB_WRITE_SELECTED =>
            if WB_ACK = '1' then selected_state <= WRITE_RESPONSE; end if;
          when WRITE_RESPONSE =>
            if AXI_BREADY = '1' then selected_state <= WAIT_AXI; end if;
          when WB_READ_SELECTED =>
            if WB_ACK = '1' then
              selected_rdata <= WB_RDATA;
              selected_state <= READ_RESPONSE;
            end if;
          when READ_RESPONSE =>
            if AXI_RREADY = '1' then selected_state <= WAIT_AXI; end if;
          when WRITE_ERROR =>
            if AXI_BREADY = '1' then selected_state <= WAIT_AXI; end if;
          when READ_ERROR =>
            if AXI_RREADY = '1' then selected_state <= WAIT_AXI; end if;
        end case;
      end if;
    end process;
  end generate accepted_handshake;

end architecture rtl;
