-- Synthetic two-role reader for the explicit VHDL image selection check.
library ieee;
use ieee.std_logic_1164.all;

entity processorci_top is
  port (
    sys_clk          : in  std_logic;
    rst_n            : in  std_logic;
    core_cyc         : out std_logic;
    core_stb         : out std_logic;
    core_we          : out std_logic;
    core_addr        : out std_logic_vector(31 downto 0);
    core_data_out    : out std_logic_vector(31 downto 0);
    core_data_in     : in  std_logic_vector(31 downto 0);
    core_ack         : in  std_logic;
    data_mem_cyc     : out std_logic;
    data_mem_stb     : out std_logic;
    data_mem_we      : out std_logic;
    data_mem_addr    : out std_logic_vector(31 downto 0);
    data_mem_data_out: out std_logic_vector(31 downto 0);
    data_mem_data_in : in  std_logic_vector(31 downto 0);
    data_mem_ack     : in  std_logic
  );
end entity;

architecture rtl of processorci_top is
  type state_t is (idle, read_both, signature, finished);
  signal state : state_t := idle;
begin
  core_cyc <= '1' when state = read_both else '0';
  core_stb <= '1' when state = read_both else '0';
  core_we <= '0';
  core_addr <= x"00000020";
  core_data_out <= (others => '0');

  data_mem_cyc <= '1' when state = read_both or state = signature else '0';
  data_mem_stb <= '1' when state = read_both or state = signature else '0';
  data_mem_we <= '1' when state = signature else '0';
  data_mem_addr <= x"0000003C" when state = signature else x"00000020";
  data_mem_data_out <= x"00000005" when state = signature else (others => '0');

  process(sys_clk, rst_n)
  begin
    if rst_n = '0' then
      state <= idle;
    elsif rising_edge(sys_clk) then
      case state is
        when idle => state <= read_both;
        when read_both =>
          assert core_ack = '1' and data_mem_ack = '1'
            report "SPLIT_IMAGE_ACK_MISMATCH" severity failure;
          assert core_data_in = x"A1B2C3D4" and data_mem_data_in = x"11223344"
            report "SPLIT_IMAGE_VALUE_MISMATCH" severity failure;
          report "SPLIT_IMAGE_READ core=" & to_hstring(core_data_in)
            & " data=" & to_hstring(data_mem_data_in) severity note;
          state <= signature;
        when signature => state <= finished;
        when finished => null;
      end case;
    end if;
  end process;
end architecture;
