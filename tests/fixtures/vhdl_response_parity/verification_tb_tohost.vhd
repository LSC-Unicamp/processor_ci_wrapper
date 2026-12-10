-- Test-only observer for the complete synthetic bus sequence.
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity verification_tb_tohost is
end entity;

architecture rtl of verification_tb_tohost is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal cyc, stb, we : std_logic;
  signal addr, data_out : std_logic_vector(31 downto 0);
begin
  dut : entity work.verification_top
    port map (clk => clk, rst_n => rst_n, cyc => cyc, stb => stb,
              we => we, addr => addr, data_out => data_out);

  clk_process : process
  begin
    while true loop
      clk <= '0';
      wait for 5 ns;
      clk <= '1';
      wait for 5 ns;
    end loop;
  end process;

  reset_process : process
  begin
    wait for 20 ns;
    rst_n <= '1';
    wait;
  end process;

  monitor_process : process
    variable accepted_count : natural := 0;
    variable signature_count : natural := 0;
    variable tohost_count : natural := 0;
    variable cycle_count : natural := 0;
  begin
    loop
      wait until rising_edge(clk);
      cycle_count := cycle_count + 1;
      assert cycle_count <= 20 report "Timeout waiting for final tohost" severity failure;
      if rst_n = '1' and cyc = '1' and stb = '1' then
        accepted_count := accepted_count + 1;
        if we = '1' and addr = x"0000003C" and data_out = x"00000005" then
          signature_count := signature_count + 1;
        end if;
        if we = '1' and addr = x"000000FC" and data_out = x"C0DEF00D" then
          tohost_count := tohost_count + 1;
          assert accepted_count = 4 and signature_count = 1 and tohost_count = 1
            report "Unexpected signature/tohost count or accepted sequence length"
            severity failure;
          -- The master reports the ACK in its own rising-edge process.
          wait until falling_edge(clk);
          assert cyc = '0' and stb = '0'
            report "Master did not finish after final tohost ACK" severity failure;
          report "TOHOST_TB_DONE:4,1,1" severity note;
          stop;
        end if;
      end if;
    end loop;
  end process;
end architecture;
