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
 signal phase : natural range 0 to 4 := 0;
 signal saw_write_wait, saw_read_wait, completed : std_logic := '0';
begin
 process(clk_i, rst_ni) begin
   if rst_ni = '0' then
     phase <= 0; saw_write_wait <= '0'; saw_read_wait <= '0'; completed <= '0';
   elsif rising_edge(clk_i) then
     case phase is
       when 0 => if HREADY = '1' then phase <= 1; end if;
       when 1 =>
         if HREADY = '0' then saw_write_wait <= '1'; end if;
         if saw_write_wait = '1' and HREADY = '1' then
           assert HRESP = "00" report "AHB write response mismatch" severity failure;
           phase <= 2;
         end if;
       when 2 => if HREADY = '1' then phase <= 3; end if;
       when 3 =>
         if HREADY = '0' then saw_read_wait <= '1'; end if;
         if saw_read_wait = '1' and HREADY = '1' then
           assert HRDATA = x"1122AA44" and HRESP = "00"
             report "AHB stored readback mismatch" severity failure;
           completed <= '1'; phase <= 4;
           report "AHB_PUBLIC_VHDL_CORE_COMPLETED" severity note;
         end if;
       when others => null;
     end case;
   end if;
 end process;
 HADDR <= x"00001041";
 HTRANS <= "10" when rst_ni = '1' and (phase = 0 or phase = 2) else "00";
 HWRITE <= '1' when phase = 0 or phase = 1 else '0';
 HSIZE <= "000"; HBURST <= "000";
 HPROT <= "0000"; HMASTLOCK <= '0'; HWDATA <= x"0000AA00";
end architecture;
