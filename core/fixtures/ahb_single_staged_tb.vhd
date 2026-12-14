library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal core_cyc,core_stb,core_we : std_logic;
 signal core_sel : std_logic_vector(3 downto 0);
 signal core_addr,core_data_out : std_logic_vector(31 downto 0);
 signal core_ack : std_logic := '0';
 signal samples,acks : natural := 0;
begin
 clk <= not clk after 5 ns;
 dut : entity work.processorci_top port map (
   sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
   core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
   core_data_out=>core_data_out,core_data_in=>x"A5C31D72",core_ack=>core_ack);
 sink : process
   variable count : natural := 0;
   variable held : std_logic_vector(68 downto 0);
 begin
   wait until falling_edge(clk);
   core_ack <= '0';
   if rst_n='1' and core_cyc='1' and core_stb='1' then
     assert core_we='0' and core_addr=x"00001040" and core_sel=x"F"
       report "WB read fields mismatch or unsolicited write" severity failure;
     if count=0 then held:=core_addr & core_we & core_data_out & core_sel;
     else assert core_addr & core_we & core_data_out & core_sel=held
       report "held WB fields changed" severity failure; end if;
     count:=count+1; samples<=count;
     assert count<=3 report "duplicate WB request" severity failure;
     if count=3 then core_ack<='1'; end if;
   end if;
 end process;
 ack_guard : process(clk) begin
   if rising_edge(clk) and rst_n='1' and core_ack='1' then
     assert core_cyc='1' and core_stb='1' and core_we='0'
       report "unqualified ACK" severity failure;
     acks<=acks+1;
   end if;
 end process;
 stimulus : process begin
   wait for 12 ns; rst_n<='1';
   wait for 150 ns;
   assert samples=3 and acks=1 and core_cyc='0' and core_stb='0'
     report "accepted/completed or terminal mismatch" severity failure;
   report "AHB_PUBLIC_VHDL_SINGLE_PASS samples=3 ack=1" severity note;
   finish;
 end process;
 watchdog : process begin
   wait for 220 ns;
   assert false report "bounded watchdog" severity failure;
 end process;
end architecture;
