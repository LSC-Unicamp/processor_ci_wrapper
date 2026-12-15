library ieee;
use ieee.std_logic_1164.all;

entity fixture_core is
  port (
    clk_i : in std_logic; rst_ni : in std_logic;
    AXI_AWADDR : out std_logic_vector(31 downto 0);
    AXI_AWID : out std_logic_vector(3 downto 0);
    AXI_AWVALID : out std_logic; AXI_AWREADY : in std_logic;
    AXI_WDATA : out std_logic_vector(31 downto 0);
    AXI_WSTRB : out std_logic_vector(3 downto 0);
    AXI_WVALID : out std_logic; AXI_WREADY : in std_logic;
    AXI_BID : in std_logic_vector(3 downto 0);
    AXI_BRESP : in std_logic_vector(1 downto 0);
    AXI_BVALID : in std_logic; AXI_BREADY : out std_logic;
    AXI_ARADDR : out std_logic_vector(31 downto 0);
    AXI_ARID : out std_logic_vector(3 downto 0);
    AXI_ARVALID : out std_logic; AXI_ARREADY : in std_logic;
    AXI_RID : in std_logic_vector(3 downto 0);
    AXI_RDATA : in std_logic_vector(31 downto 0);
    AXI_RRESP : in std_logic_vector(1 downto 0);
    AXI_RVALID : in std_logic; AXI_RREADY : out std_logic
  );
end entity;

architecture rtl of fixture_core is
  type state_t is (send_aw, delay_w, send_w, wait_b, hold_b, take_b,
                   send_ar, wait_r, hold_r, take_r, done);
  signal state : state_t := send_aw;
  signal delay_count : natural := 0;
  signal aw_count, w_count, b_count, ar_count, r_count : natural := 0;
  signal done_reported : boolean := false;
begin
  AXI_AWADDR <= x"00001040"; AXI_AWID <= "0101";
  AXI_WDATA <= x"12345678"; AXI_WSTRB <= x"E";
  AXI_ARADDR <= x"00001040"; AXI_ARID <= "0011";
  AXI_AWVALID <= '1' when state = send_aw else '0';
  AXI_WVALID <= '1' when state = send_w else '0';
  AXI_BREADY <= '1' when state = take_b else '0';
  AXI_ARVALID <= '1' when state = send_ar else '0';
  AXI_RREADY <= '1' when state = take_r else '0';

  process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      state <= send_aw;
      delay_count <= 0;
      aw_count <= 0; w_count <= 0; b_count <= 0;
      ar_count <= 0; r_count <= 0;
      done_reported <= false;
    elsif rising_edge(clk_i) then
      if AXI_AWVALID = '1' and AXI_AWREADY = '1' then
        assert aw_count = 0 report "duplicate AW handshake" severity failure;
        aw_count <= aw_count + 1;
      end if;
      if AXI_WVALID = '1' and AXI_WREADY = '1' then
        assert w_count = 0 report "duplicate W handshake" severity failure;
        w_count <= w_count + 1;
      end if;
      if AXI_BVALID = '1' and AXI_BREADY = '1' then
        assert b_count = 0 report "duplicate B handshake" severity failure;
        b_count <= b_count + 1;
      end if;
      if AXI_ARVALID = '1' and AXI_ARREADY = '1' then
        assert ar_count = 0 report "duplicate AR handshake" severity failure;
        ar_count <= ar_count + 1;
      end if;
      if AXI_RVALID = '1' and AXI_RREADY = '1' then
        assert r_count = 0 report "duplicate R handshake" severity failure;
        r_count <= r_count + 1;
      end if;
      case state is
        when send_aw =>
          if AXI_AWREADY = '1' then state <= delay_w; end if;
        when delay_w =>
          if delay_count = 3 then state <= send_w;
          else delay_count <= delay_count + 1; end if;
        when send_w =>
          if AXI_WREADY = '1' then state <= wait_b; end if;
        when wait_b =>
          if AXI_BVALID = '1' then
            assert AXI_BID = "0101" and AXI_BRESP = "00" report "B response error" severity failure;
            delay_count <= 0; state <= hold_b;
          end if;
        when hold_b =>
          assert AXI_BVALID = '1' and AXI_BID = "0101" and AXI_BRESP = "00"
            report "B response not held" severity failure;
          if delay_count = 2 then state <= take_b;
          else delay_count <= delay_count + 1; end if;
        when take_b =>
          assert AXI_BVALID = '1' report "B response vanished" severity failure;
          state <= send_ar;
        when send_ar =>
          if AXI_ARREADY = '1' then state <= wait_r; end if;
        when wait_r =>
          if AXI_RVALID = '1' then
            assert AXI_RID = "0011" and AXI_RDATA = x"12345644" and AXI_RRESP = "00"
              report "R response mismatch" severity failure;
            delay_count <= 0; state <= hold_r;
          end if;
        when hold_r =>
          assert AXI_RVALID = '1' and AXI_RID = "0011" and AXI_RDATA = x"12345644" and AXI_RRESP = "00"
            report "R response not held" severity failure;
          if delay_count = 2 then state <= take_r;
          else delay_count <= delay_count + 1; end if;
        when take_r =>
          assert AXI_RVALID = '1' report "R response vanished" severity failure;
          state <= done;
        when done =>
          assert aw_count = 1 and w_count = 1 and b_count = 1 and
                 ar_count = 1 and r_count = 1
            report "AXI handshake count mismatch" severity failure;
          if not done_reported then
            report "PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1" severity note;
            done_reported <= true;
          end if;
      end case;
    end if;
  end process;
end architecture;
