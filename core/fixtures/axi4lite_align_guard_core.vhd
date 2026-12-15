library ieee;
use ieee.std_logic_1164.all;
entity fixture_core is
 port (clk_i,rst_ni : in std_logic;
 AWADDR : out std_logic_vector(31 downto 0); AWPROT : out std_logic_vector(2 downto 0);
 AWVALID : out std_logic; AWREADY : in std_logic;
 WDATA : out std_logic_vector(31 downto 0); WSTRB : out std_logic_vector(3 downto 0);
 WVALID : out std_logic; WREADY : in std_logic;
 BRESP : in std_logic_vector(1 downto 0); BVALID : in std_logic; BREADY : out std_logic;
 ARADDR : out std_logic_vector(31 downto 0); ARPROT : out std_logic_vector(2 downto 0);
 ARVALID : out std_logic; ARREADY : in std_logic;
 RDATA : in std_logic_vector(31 downto 0); RRESP : in std_logic_vector(1 downto 0);
 RVALID : in std_logic; RREADY : out std_logic);
end entity;
architecture rtl of fixture_core is
 type phase_t is (bad_aw,bad_w,bad_b,bad_b_take,bad_ar,bad_r,bad_r_take,
                  good_aw,good_w,good_b,good_b_take,good_ar,good_r,good_r_take,done);
 signal phase : phase_t := bad_aw;
 signal held : natural range 0 to 3 := 0;
begin
 AWADDR <= x"00001041" when phase=bad_aw else x"00001040";
 AWPROT <= "000"; WDATA <= x"A1B2C3D4"; WSTRB <= x"1";
 AWVALID <= '1' when phase=bad_aw or phase=good_aw else '0';
 WVALID <= '1' when phase=bad_w or phase=good_w else '0';
 BREADY <= '1' when phase=bad_b_take or phase=good_b_take else '0';
 ARADDR <= x"00001042" when phase=bad_ar else x"00001040";
 ARPROT <= "000";
 ARVALID <= '1' when phase=bad_ar or phase=good_ar else '0';
 RREADY <= '1' when phase=bad_r_take or phase=good_r_take else '0';
 process(clk_i,rst_ni) begin
  if rst_ni='0' then phase<=bad_aw; held<=0;
  elsif rising_edge(clk_i) then
   case phase is
    when bad_aw => if AWREADY='1' then phase<=bad_w; end if;
    when bad_w => if WREADY='1' then phase<=bad_b; end if;
    when bad_b | good_b =>
     assert held=0 or BVALID='1' report "B response vanished" severity failure;
     if BVALID='1' then
      if phase=bad_b then
       assert BRESP="10" report "invalid B not SLVERR" severity failure;
      else
       assert BRESP="00" report "valid B not OKAY" severity failure;
      end if;
      if held=2 then
       held<=0;
       if phase=bad_b then phase<=bad_b_take; else phase<=good_b_take; end if;
      else held<=held+1; end if;
     end if;
    when bad_b_take =>
     assert BVALID='1' and BRESP="10" report "invalid B hold failed" severity failure;
     if BREADY='1' then phase<=bad_ar; end if;
    when bad_ar => if ARREADY='1' then phase<=bad_r; end if;
    when bad_r | good_r =>
     assert held=0 or RVALID='1' report "R response vanished" severity failure;
     if RVALID='1' then
      if phase=bad_r then
       assert RRESP="10" and RDATA=x"00000000"
        report "invalid R mismatch" severity failure;
      else
       assert RRESP="00" and RDATA=x"112233D4"
        report "stored readback mismatch" severity failure;
      end if;
      if held=2 then
       held<=0;
       if phase=bad_r then phase<=bad_r_take; else phase<=good_r_take; end if;
      else held<=held+1; end if;
     end if;
    when bad_r_take =>
     assert RVALID='1' and RRESP="10" report "invalid R hold failed" severity failure;
     if RREADY='1' then phase<=good_aw; end if;
    when good_aw => if AWREADY='1' then phase<=good_w; end if;
    when good_w => if WREADY='1' then phase<=good_b; end if;
    when good_b_take =>
     assert BVALID='1' and BRESP="00" report "valid B hold failed" severity failure;
     if BREADY='1' then phase<=good_ar; end if;
    when good_ar => if ARREADY='1' then phase<=good_r; end if;
    when good_r_take =>
     assert RVALID='1' and RRESP="00" and RDATA=x"112233D4"
      report "valid R hold failed" severity failure;
     if RREADY='1' then phase<=done; report "AXI4LITE_VHDL_CORE_DONE" severity note; end if;
    when done => null;
   end case;
  end if;
 end process;
end architecture;
