library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity AXI4Lite_to_Wishbone is
  generic (
    ADDR_WIDTH : natural := 32;
    DATA_WIDTH : natural := 32;
    DECOUPLED_WRITE_OPT_IN : boolean := false;
    SINGLE_ALIGNED_ADDR_GUARD : boolean := false
  );
  port (
    ACLK     : in  std_logic;
    ARESETN  : in  std_logic;

    --------------------------------------------------------------------------
    -- AXI4-Lite Slave Interface
    --------------------------------------------------------------------------
    AWADDR   : in  std_logic_vector(ADDR_WIDTH-1 downto 0);
    AWPROT   : in  std_logic_vector(2 downto 0);
    AWVALID  : in  std_logic;
    AWREADY  : out std_logic;

    WDATA    : in  std_logic_vector(DATA_WIDTH-1 downto 0);
    WSTRB    : in  std_logic_vector((DATA_WIDTH/8)-1 downto 0);
    WVALID   : in  std_logic;
    WREADY   : out std_logic;

    BRESP    : out std_logic_vector(1 downto 0);
    BVALID   : out std_logic;
    BREADY   : in  std_logic;

    ARADDR   : in  std_logic_vector(ADDR_WIDTH-1 downto 0);
    ARPROT   : in  std_logic_vector(2 downto 0);
    ARVALID  : in  std_logic;
    ARREADY  : out std_logic;

    RDATA    : out std_logic_vector(DATA_WIDTH-1 downto 0);
    RRESP    : out std_logic_vector(1 downto 0);
    RVALID   : out std_logic;
    RREADY   : in  std_logic;

    --------------------------------------------------------------------------
    -- Wishbone Master Interface
    --------------------------------------------------------------------------
    wb_adr_o : out std_logic_vector(ADDR_WIDTH-1 downto 0);
    wb_dat_o : out std_logic_vector(DATA_WIDTH-1 downto 0);
    wb_we_o  : out std_logic;
    wb_stb_o : out std_logic;
    wb_cyc_o : out std_logic;
    wb_sel_o : out std_logic_vector((DATA_WIDTH/8)-1 downto 0);

    wb_dat_i : in  std_logic_vector(DATA_WIDTH-1 downto 0);
    wb_ack_i : in  std_logic;
    wb_err_i : in  std_logic
  );
end entity AXI4Lite_to_Wishbone;

architecture rtl of AXI4Lite_to_Wishbone is

  --------------------------------------------------------------------------
  -- State Machine
  --------------------------------------------------------------------------
  type state_t is (
    IDLE,
    WRITE,
    READ
  );

  signal state : state_t;

  type opt_state_t is (OPT_IDLE, OPT_WRITE, OPT_WRITE_RESP, OPT_READ, OPT_READ_RESP);
  signal opt_state : opt_state_t;
  signal aw_pending, w_pending : std_logic;
  signal saved_awaddr : std_logic_vector(ADDR_WIDTH-1 downto 0);
  signal saved_wdata : std_logic_vector(DATA_WIDTH-1 downto 0);
  signal saved_wstrb : std_logic_vector((DATA_WIDTH/8)-1 downto 0);

begin

  legacy : if not DECOUPLED_WRITE_OPT_IN generate

  --------------------------------------------------------------------------
  -- Main Sequential Process
  --------------------------------------------------------------------------
  process(ACLK, ARESETN)
  begin

    if ARESETN = '0' then

      state <= IDLE;

      AWREADY  <= '0';
      WREADY   <= '0';
      BVALID   <= '0';

      ARREADY  <= '0';
      RVALID   <= '0';

      BRESP    <= (others => '0');
      RRESP    <= (others => '0');

      RDATA    <= (others => '0');

      wb_adr_o <= (others => '0');
      wb_dat_o <= (others => '0');
      wb_sel_o <= (others => '0');

      wb_cyc_o <= '0';
      wb_stb_o <= '0';
      wb_we_o  <= '0';

    elsif rising_edge(ACLK) then

      case state is

        --------------------------------------------------------------------
        -- IDLE STATE
        --------------------------------------------------------------------
        when IDLE =>

          AWREADY <= '1';
          ARREADY <= '1';

          WREADY  <= '0';

          BVALID  <= '0';
          RVALID  <= '0';

          ------------------------------------------------------------------
          -- WRITE TRANSACTION
          ------------------------------------------------------------------
          if (AWVALID = '1') and (AWREADY = '1') then

            wb_adr_o <= AWADDR;
            wb_we_o  <= '1';

            wb_dat_o <= WDATA;
            wb_sel_o <= WSTRB;

            wb_cyc_o <= '1';
            wb_stb_o <= '1';

            AWREADY <= '0';
            WREADY  <= '1';

            state <= WRITE;

          ------------------------------------------------------------------
          -- READ TRANSACTION
          ------------------------------------------------------------------
          elsif (ARVALID = '1') and (ARREADY = '1') then

            wb_adr_o <= ARADDR;

            wb_we_o  <= '0';

            wb_cyc_o <= '1';
            wb_stb_o <= '1';

            ARREADY <= '0';

            state <= READ;

          end if;

        --------------------------------------------------------------------
        -- WRITE STATE
        --------------------------------------------------------------------
        when WRITE =>

          if (WVALID = '1') and (WREADY = '1') then
            WREADY <= '0';
          end if;

          if wb_ack_i = '1' then

            wb_cyc_o <= '0';
            wb_stb_o <= '0';

            BVALID <= '1';

            if wb_err_i = '1' then
              BRESP <= "10"; -- SLVERR
            else
              BRESP <= "00"; -- OKAY
            end if;

            state <= IDLE;

          end if;

        --------------------------------------------------------------------
        -- READ STATE
        --------------------------------------------------------------------
        when READ =>

          if wb_ack_i = '1' then

            wb_cyc_o <= '0';
            wb_stb_o <= '0';

            RDATA <= wb_dat_i;

            if wb_err_i = '1' then
              RRESP <= "10"; -- SLVERR
            else
              RRESP <= "00"; -- OKAY
            end if;

            RVALID <= '1';

            state <= IDLE;

          end if;

        --------------------------------------------------------------------
        -- DEFAULT
        --------------------------------------------------------------------
        when others =>

          state <= IDLE;

      end case;
    end if;
  end process;

  end generate legacy;

  decoupled : if DECOUPLED_WRITE_OPT_IN generate
    AWREADY <= '1' when opt_state = OPT_IDLE and aw_pending = '0' else '0';
    WREADY  <= '1' when opt_state = OPT_IDLE and w_pending = '0' else '0';
    ARREADY <= '1' when opt_state = OPT_IDLE and aw_pending = '0' and
                        w_pending = '0' and AWVALID = '0' and WVALID = '0' else '0';
    BVALID  <= '1' when opt_state = OPT_WRITE_RESP else '0';
    RVALID  <= '1' when opt_state = OPT_READ_RESP else '0';

    process(ACLK, ARESETN)
    begin
      if ARESETN = '0' then
        opt_state <= OPT_IDLE;
        aw_pending <= '0';
        w_pending <= '0';
        saved_awaddr <= (others => '0');
        saved_wdata <= (others => '0');
        saved_wstrb <= (others => '0');
        BRESP <= (others => '0');
        RRESP <= (others => '0');
        RDATA <= (others => '0');
        wb_adr_o <= (others => '0');
        wb_dat_o <= (others => '0');
        wb_sel_o <= (others => '0');
        wb_cyc_o <= '0';
        wb_stb_o <= '0';
        wb_we_o <= '0';
      elsif rising_edge(ACLK) then
        case opt_state is
          when OPT_IDLE =>
            if aw_pending = '1' and w_pending = '1' then
              aw_pending <= '0';
              w_pending <= '0';
              if SINGLE_ALIGNED_ADDR_GUARD and saved_awaddr(1 downto 0) /= "00" then
                BRESP <= "10";
                opt_state <= OPT_WRITE_RESP;
              else
                wb_adr_o <= saved_awaddr;
                wb_dat_o <= saved_wdata;
                wb_sel_o <= saved_wstrb;
                wb_we_o <= '1';
                wb_cyc_o <= '1';
                wb_stb_o <= '1';
                opt_state <= OPT_WRITE;
              end if;
            elsif ARVALID = '1' and ARREADY = '1' then
              if SINGLE_ALIGNED_ADDR_GUARD and ARADDR(1 downto 0) /= "00" then
                RDATA <= (others => '0');
                RRESP <= "10";
                opt_state <= OPT_READ_RESP;
              else
                wb_adr_o <= ARADDR;
                wb_sel_o <= (others => '1');
                wb_we_o <= '0';
                wb_cyc_o <= '1';
                wb_stb_o <= '1';
                opt_state <= OPT_READ;
              end if;
            else
              if AWVALID = '1' and AWREADY = '1' then
                saved_awaddr <= AWADDR;
                aw_pending <= '1';
              end if;
              if WVALID = '1' and WREADY = '1' then
                saved_wdata <= WDATA;
                saved_wstrb <= WSTRB;
                w_pending <= '1';
              end if;
            end if;

          when OPT_WRITE =>
            if wb_ack_i = '1' then
              wb_cyc_o <= '0';
              wb_stb_o <= '0';
              if wb_err_i = '1' then
                BRESP <= "10";
              else
                BRESP <= "00";
              end if;
              opt_state <= OPT_WRITE_RESP;
            end if;

          when OPT_WRITE_RESP =>
            if BREADY = '1' then
              opt_state <= OPT_IDLE;
            end if;

          when OPT_READ =>
            if wb_ack_i = '1' then
              wb_cyc_o <= '0';
              wb_stb_o <= '0';
              RDATA <= wb_dat_i;
              if wb_err_i = '1' then
                RRESP <= "10";
              else
                RRESP <= "00";
              end if;
              opt_state <= OPT_READ_RESP;
            end if;

          when OPT_READ_RESP =>
            if RREADY = '1' then
              opt_state <= OPT_IDLE;
            end if;
        end case;
      end if;
    end process;
  end generate decoupled;

end architecture rtl;
