-- Synthetic bus master for the bounded classic SV/VHDL response comparison.
-- The stock VHDL verification_tb stops at the signature request; the
-- test-only tohost testbench observes the complete sequence.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity processorci_top is
  generic (BAD_LOAD_ADDRESS : boolean := false);
  port (
    sys_clk       : in  std_logic;
    rst_n         : in  std_logic;
    core_cyc      : out std_logic;
    core_stb      : out std_logic;
    core_we       : out std_logic;
    core_addr     : out std_logic_vector(31 downto 0);
    core_data_out : out std_logic_vector(31 downto 0);
    core_data_in  : in  std_logic_vector(31 downto 0);
    core_ack      : in  std_logic
  );
end entity processorci_top;

architecture rtl of processorci_top is
  type state_t is (idle, store_word, load_word, signature, tohost, finished);
  signal state : state_t := idle;
begin
  process(all)
  begin
    core_cyc <= '0';
    core_stb <= '0';
    core_we <= '0';
    core_addr <= (others => '0');
    core_data_out <= (others => '0');
    case state is
      when store_word =>
        core_cyc <= '1';
        core_stb <= '1';
        core_we <= '1';
        core_addr <= x"00000020";
        core_data_out <= x"A1B2C3D4";
      when load_word =>
        core_cyc <= '1';
        core_stb <= '1';
        if BAD_LOAD_ADDRESS then
          core_addr <= x"00000024";
        else
          core_addr <= x"00000020";
        end if;
      when signature =>
        core_cyc <= '1';
        core_stb <= '1';
        core_we <= '1';
        core_addr <= x"0000003C";
        core_data_out <= x"00000005";
      when tohost =>
        core_cyc <= '1';
        core_stb <= '1';
        core_we <= '1';
        core_addr <= x"000000FC";
        core_data_out <= x"C0DEF00D";
      when others => null;
    end case;
  end process;

  process(sys_clk, rst_n)
    variable cycle_count : natural := 0;
    variable kind : character;
  begin
    if rst_n = '0' then
      state <= idle;
      cycle_count := 0;
    elsif rising_edge(sys_clk) then
      cycle_count := cycle_count + 1;
      if core_cyc = '1' and core_stb = '1' and core_ack = '1' then
        if core_we = '1' then
          kind := 'W';
        else
          kind := 'R';
        end if;
        report "VHDL_ACCEPT:" & kind & ",0x" & to_hstring(core_addr) &
          ",0x" & to_hstring(core_data_out) & "," & integer'image(cycle_count)
          severity note;
        -- This is the actual memory data port sampled with ACK, including
        -- readback. The independent Python oracle checks this response.
        report "VHDL_RESPONSE:" & kind & ",0x" & to_hstring(core_data_in) &
          "," & integer'image(cycle_count) severity note;
        case state is
          when store_word => state <= load_word;
          when load_word => state <= signature;
          when signature => state <= tohost;
          when tohost => state <= finished;
          when others => null;
        end case;
      elsif state = idle then
        state <= store_word;
      end if;
    end if;
  end process;
end architecture rtl;
