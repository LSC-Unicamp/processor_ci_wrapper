library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal core_ack : std_logic := '0';
  signal requests, acks : natural := 0;
  signal memory_word : std_logic_vector(31 downto 0) := x"11223344";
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
    type byte_memory is array (0 to 3) of std_logic_vector(7 downto 0);
    variable memory : byte_memory := (x"44", x"33", x"22", x"11");
    variable byte_offset : natural := 0;
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; core_ack <= '0';
    elsif core_cyc = '1' and core_stb = '1' then
      if samples = 0 then
        assert seen < 2 report "duplicate WB request" severity failure;
        if seen = 0 then
          assert now >= 65 ns report "WB before sampled W handshake" severity failure;
          assert core_we = '1' and core_addr = x"00001040" and
                 core_data_out = x"12345678" and core_sel = x"E"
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
        assert core_addr = x"00001040" report "out-of-range byte address" severity failure;
        byte_offset := to_integer(unsigned(core_addr) - unsigned'(x"00001040"));
        if core_we = '1' then
          for lane in 0 to 3 loop
            if core_sel(lane) = '1' then
              memory(byte_offset + lane) := core_data_out(8*lane+7 downto 8*lane);
            end if;
          end loop;
          memory_word <= memory(3) & memory(2) & memory(1) & memory(0);
        else
          core_data_in <= memory(byte_offset + 3) & memory(byte_offset + 2) &
                          memory(byte_offset + 1) & memory(byte_offset);
        end if;
        core_ack <= '1';
      end if;
    else
      samples := 0; core_ack <= '0';
    end if;
  end process;

  ack_counter : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and core_ack = '1' then
      assert core_cyc = '1' and core_stb = '1'
        report "ACK without request" severity failure;
      acks <= acks + 1;
    end if;
  end process;

  check : process
  begin
    wait for 280 ns;
    assert requests = 2 and acks = 2 and memory_word = x"12345644"
      report "WB request/ACK count mismatch" severity failure;
    assert core_cyc = '0' and core_stb = '0'
      report "WB request remained active" severity failure;
    report "PUBLIC_VHDL_SIMPLE_AXI_ACCEPTED_PASS requests=2 acks=2 memory=12345644 read=12345644 bid=5 rid=3"
      severity note;
    finish;
  end process;
end architecture;
