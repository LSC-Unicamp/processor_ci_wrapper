library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal core_cyc,core_stb,core_we,core_ack : std_logic := '0';
 signal core_sel : std_logic_vector(3 downto 0);
 signal core_addr,core_data_out : std_logic_vector(31 downto 0);
 signal stored_word : std_logic_vector(31 downto 0) := x"11223344";
 signal requests,acks : natural := 0;
begin
 clk <= not clk after 5 ns;
 rst_n <= '1' after 12 ns;
 dut : entity work.processorci_top port map (
  sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
  core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
  core_data_out=>core_data_out,core_data_in=>stored_word,core_ack=>core_ack);
 sink : process
  variable samples : natural := 0;
  variable held : std_logic_vector(68 downto 0);
 begin
  wait until falling_edge(clk);
  core_ack<='0';
  if rst_n='1' and core_cyc='1' and core_stb='1' then
   assert core_addr=x"00001040" and acks<2
    report "invalid request reached WB or extra request" severity failure;
   if acks=0 then
    assert core_we='1' and core_sel=x"1" and core_data_out=x"A1B2C3D4"
     report "recovery write fields mismatch" severity failure;
   else
    assert core_we='0' and core_sel=x"F" and stored_word=x"112233D4"
     report "recovery read before store or wrong fields" severity failure;
   end if;
   if samples=0 then
    held:=core_addr & core_we & core_data_out & core_sel;
    requests<=requests+1;
   else
    assert core_addr & core_we & core_data_out & core_sel=held
     report "held WB fields changed" severity failure;
   end if;
   samples:=samples+1;
   assert samples<=2 report "duplicate WB request" severity failure;
   if samples=2 then
    if core_we='1' then stored_word(7 downto 0)<=core_data_out(7 downto 0); end if;
    core_ack<='1';
   end if;
  else samples:=0; end if;
 end process;
 ack_check : process(clk) begin
  if rising_edge(clk) and rst_n='1' and core_ack='1' then
   assert core_cyc='1' and core_stb='1' report "unqualified ACK" severity failure;
   acks<=acks+1;
  end if;
 end process;
 check : process begin
  wait for 450 ns;
  assert requests=2 and acks=2 and stored_word=x"112233D4" and
         core_cyc='0' and core_stb='0'
   report "alignment guard terminal mismatch" severity failure;
  report "AXI4LITE_VHDL_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4"
   severity note;
  finish;
 end process;
end architecture;
