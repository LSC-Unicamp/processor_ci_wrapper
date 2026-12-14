library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is
  generic (CORRUPT : boolean := false);
end entity;

architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_ack : std_logic := '0';
  signal response_word : std_logic_vector(31 downto 0);
  signal samples, acks : natural := 0;
begin
  clk <= not clk after 5 ns;
  response_word <= x"A5C31D73" when CORRUPT else x"A5C31D72";
  dut : entity work.processorci_top port map (
    sys_clk=>clk, rst_n=>rst_n, core_cyc=>core_cyc,
    core_stb=>core_stb, core_we=>core_we, core_sel=>core_sel,
    core_addr=>core_addr, core_data_out=>core_data_out,
    core_data_in=>response_word, core_ack=>core_ack);

  sink : process
    variable count : natural := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    core_ack <= '0';
    if rst_n='1' and core_cyc='1' and core_stb='1' then
      assert core_we='0' and core_addr=x"00001040" and core_sel=x"F"
        report "P4C_UNEXPECTED_REQUEST" severity failure;
      if count=0 then held:=core_addr & core_we & core_data_out & core_sel;
      else assert core_addr & core_we & core_data_out & core_sel=held
        report "P4C_UNSTABLE_REQUEST" severity failure; end if;
      count:=count+1; samples<=count;
      assert count<=3 report "P4C_DUPLICATE_REQUEST" severity failure;
      report "P4C_ACCEPT sample=" & integer'image(count) &
             " addr=" & to_hstring(core_addr) severity note;
      if count=3 then
        core_ack<='1';
        report "P4C_RESPONSE value=" & to_hstring(response_word) severity note;
      end if;
    end if;
  end process;

  ack_guard : process(clk) begin
    if rising_edge(clk) and rst_n='1' and core_ack='1' then
      assert core_cyc='1' and core_stb='1' and core_we='0'
        report "P4C_UNQUALIFIED_ACK" severity failure;
      acks<=acks+1;
    end if;
  end process;

  stimulus : process begin
    wait for 12 ns; rst_n<='1';
    wait for 150 ns;
    assert samples=3 and acks=1 and core_cyc='0' and core_stb='0'
      report "P4C_TERMINAL_MISMATCH" severity failure;
    report "P4C_RESPONSE_PAIR_POSITIVE_PASS" severity note;
    finish;
  end process;

  watchdog : process begin
    wait for 220 ns;
    assert false report "P4C_WATCHDOG" severity failure;
  end process;
end architecture;
