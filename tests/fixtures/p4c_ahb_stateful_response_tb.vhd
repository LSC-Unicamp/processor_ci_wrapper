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
  signal stored_word : std_logic_vector(31 downto 0) := x"11223344";
  signal response_word : std_logic_vector(31 downto 0);
  signal write_samples, read_samples, acks : natural := 0;
begin
  clk <= not clk after 5 ns;
  response_word <= stored_word xor x"00000001" when CORRUPT else stored_word;
  dut : entity work.processorci_top port map (
    sys_clk=>clk, rst_n=>rst_n, core_cyc=>core_cyc, core_stb=>core_stb,
    core_we=>core_we, core_sel=>core_sel, core_addr=>core_addr,
    core_data_out=>core_data_out, core_data_in=>response_word, core_ack=>core_ack);

  sink : process
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    core_ack <= '0';
    if rst_n='1' and core_cyc='1' and core_stb='1' then
      assert core_addr=x"00001040" and core_sel=x"2" and acks<=1
        report "P4C_UNEXPECTED_REQUEST" severity failure;
      if acks=0 then
        assert core_we='1' and core_data_out=x"0000AA00" and
               stored_word=x"11223344"
          report "P4C_WRITE_OR_PRESTORE_MISMATCH" severity failure;
        if write_samples=0 then held:=core_addr & core_we & core_data_out & core_sel;
        else assert core_addr & core_we & core_data_out & core_sel=held
          report "P4C_UNSTABLE_WRITE" severity failure; end if;
        write_samples<=write_samples+1;
        assert write_samples<3 report "P4C_DUPLICATE_WRITE" severity failure;
        report "P4C_ACCEPT role=write sample=" & integer'image(write_samples+1) &
               " addr=" & to_hstring(core_addr) severity note;
        if write_samples=2 then core_ack<='1'; end if;
      else
        assert core_we='0' and stored_word=x"1122AA44"
          report "P4C_READ_BEFORE_STORE" severity failure;
        if read_samples=0 then held:=core_addr & core_we & core_data_out & core_sel;
        else assert core_addr & core_we & core_data_out & core_sel=held
          report "P4C_UNSTABLE_READ" severity failure; end if;
        read_samples<=read_samples+1;
        assert read_samples<2 report "P4C_DUPLICATE_READ" severity failure;
        report "P4C_ACCEPT role=read sample=" & integer'image(read_samples+1) &
               " addr=" & to_hstring(core_addr) severity note;
        if read_samples=1 then
          core_ack<='1';
          report "P4C_RESPONSE role=read value=" & to_hstring(response_word) severity note;
        end if;
      end if;
    end if;
  end process;

  ack_guard : process(clk) begin
    if rising_edge(clk) and rst_n='1' and core_ack='1' then
      assert core_cyc='1' and core_stb='1'
        report "P4C_UNQUALIFIED_ACK" severity failure;
      if acks=0 then
        assert core_we='1' and core_sel=x"2"
          report "P4C_WRITE_ACK_FIELDS_CHANGED" severity failure;
        stored_word(15 downto 8)<=core_data_out(15 downto 8);
      elsif acks=1 then
        assert core_we='0' and stored_word=x"1122AA44"
          report "P4C_READ_ACK_BEFORE_STORE" severity failure;
      else
        assert false report "P4C_EXTRA_ACK" severity failure;
      end if;
      acks<=acks+1;
    end if;
  end process;

  stimulus : process begin
    wait for 12 ns; rst_n<='1';
    wait for 150 ns;
    assert write_samples=3 and read_samples=2 and acks=2 and
           stored_word=x"1122AA44" and core_cyc='0' and core_stb='0'
      report "P4C_TERMINAL_MISMATCH" severity failure;
    report "P4C_RESPONSE_PAIR_POSITIVE_PASS" severity note;
    finish;
  end process;
  watchdog : process begin
    wait for 220 ns;
    assert false report "P4C_WATCHDOG" severity failure;
  end process;
end architecture;
