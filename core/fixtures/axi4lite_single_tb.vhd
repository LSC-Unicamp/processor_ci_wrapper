library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  type memory_t is array (0 to 255) of std_logic_vector(31 downto 0);
  signal memory : memory_t := (16 => x"11223344", others => (others => '0'));
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal core_ack : std_logic := '0';
  signal requests, acks : natural := 0;
begin
  clk <= not clk after 5 ns;
  rst_n <= '1' after 12 ns;
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out, core_data_in => core_data_in,
      core_ack => core_ack
    );

  sink : process
    variable samples : natural := 0;
    variable prior : std_logic_vector(68 downto 0);
    variable seen : natural := 0;
    variable word_index : natural;
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; core_ack <= '0';
    elsif core_cyc = '1' and core_stb = '1' then
      assert unsigned(core_addr) >= to_unsigned(16#1000#, 32) and
             unsigned(core_addr) < to_unsigned(16#1400#, 32) and
             core_addr(1 downto 0) = "00"
        report "memory address outside aligned byte-addressed backing"
        severity failure;
      word_index := (to_integer(unsigned(core_addr)) - 16#1000#) / 4;
      if samples = 0 then
        assert seen < 2 report "duplicate WB request" severity failure;
        if seen = 0 then
          assert core_we = '1' and core_addr = x"00001040" and
                 core_data_out = x"12345678" and core_sel = x"C"
            report "WB write fields mismatch" severity failure;
        else
          assert core_we = '0' and core_addr = x"00001040" and core_sel = x"F"
            report "WB read fields mismatch" severity failure;
        end if;
        prior := core_addr & core_we & core_data_out & core_sel;
        seen := seen + 1; requests <= seen;
      else
        assert (core_addr & core_we & core_data_out & core_sel) = prior
          report "WB request changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then
        if core_we = '1' then
          for lane in 0 to 3 loop
            if core_sel(lane) = '1' then
              memory(word_index)(8*lane+7 downto 8*lane) <=
                core_data_out(8*lane+7 downto 8*lane);
            end if;
          end loop;
        else
          core_data_in <= memory(word_index);
        end if;
        core_ack <= '1';
      end if;
    else
      samples := 0; core_ack <= '0';
    end if;
  end process;

  ack_counter : process(clk)
  begin
    if rising_edge(clk) and rst_n = '0' then
      assert core_cyc = '0' and core_stb = '0' and core_ack = '0'
        report "request or ACK during initial reset" severity failure;
    end if;
    if rising_edge(clk) and rst_n = '1' and core_ack = '1' then
      assert core_cyc = '1' and core_stb = '1'
        report "ACK without request" severity failure;
      acks <= acks + 1;
    end if;
  end process;

  check : process
  begin
    wait for 280 ns;
    assert requests = 2 and acks = 2
      report "WB request/ACK count mismatch" severity failure;
    assert memory(16) = x"12343344"
      report "masked memory state mismatch" severity failure;
    assert core_cyc = '0' and core_stb = '0'
      report "WB request remained active" severity failure;
    report "GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2"
      severity note;
    finish;
  end process;
end architecture;
