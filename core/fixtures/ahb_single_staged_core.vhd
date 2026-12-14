library ieee;
use ieee.std_logic_1164.all;
entity fixture_core is
 port (clk_i, rst_ni : in std_logic;
 HADDR : out std_logic_vector(31 downto 0);
 HTRANS : out std_logic_vector(1 downto 0);
 HWRITE : out std_logic;
 HSIZE, HBURST : out std_logic_vector(2 downto 0);
 HPROT : out std_logic_vector(3 downto 0);
 HMASTLOCK : out std_logic;
 HWDATA : out std_logic_vector(31 downto 0);
 HRDATA : in std_logic_vector(31 downto 0);
 HREADY : in std_logic;
 HRESP : in std_logic_vector(1 downto 0));
end entity;
architecture rtl of fixture_core is
 signal launched, saw_wait, completed : std_logic := '0';
begin
 process(clk_i, rst_ni) begin
   if rst_ni = '0' then
     launched <= '0'; saw_wait <= '0'; completed <= '0';
   elsif rising_edge(clk_i) then
     if launched = '0' and HTRANS = "10" and HREADY = '1' then launched <= '1'; end if;
     if launched = '1' and HREADY = '0' then saw_wait <= '1'; end if;
     if launched = '1' and saw_wait = '1' and HREADY = '1' and completed = '0' then
       assert HRDATA = x"A5C31D72" and HRESP = "00"
         report "AHB read response mismatch" severity failure;
       completed <= '1';
       report "AHB_PUBLIC_VHDL_CORE_COMPLETED" severity note;
     end if;
   end if;
 end process;
 HADDR <= x"00001040"; HTRANS <= "10" when rst_ni = '1' and launched = '0' else "00";
 HWRITE <= '0'; HSIZE <= "010"; HBURST <= "000";
 HPROT <= "0000"; HMASTLOCK <= '0'; HWDATA <= (others => '0');
end architecture;
