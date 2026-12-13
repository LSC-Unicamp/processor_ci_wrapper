library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;
use ieee.std_logic_textio.all;
use ieee.math_real.all;

entity Memory is
  generic (
    MEMORY_FILE : string  := "";
    MEMORY_SIZE : natural := 4096;
    -- Opt-in byte-address validation. The historical truncated address path
    -- remains the default for existing generated wrappers.
    STRICT_ADDRESS_CHECKS : boolean := false;
    -- Fixed classic Wishbone wait cycles. Zero preserves the legacy response.
    ACK_DELAY_CYCLES : natural := 0
  );
  port (
    clk    : in  std_logic;

    cyc_i  : in  std_logic;
    stb_i  : in  std_logic;
    we_i   : in  std_logic;

    addr_i : in  std_logic_vector(31 downto 0);
    data_i : in  std_logic_vector(31 downto 0);
    data_o : out std_logic_vector(31 downto 0);

    ack_o  : out std_logic
  );
end entity Memory;

architecture rtl of Memory is

  ----------------------------------------------------------------------------
  -- Utility function
  ----------------------------------------------------------------------------
  function clog2(n : natural) return natural is
    variable ret : natural := 0;
    variable val : natural := n - 1;
  begin
    while val > 0 loop
      ret := ret + 1;
      val := val / 2;
    end loop;
    return ret;
  end function;

  ----------------------------------------------------------------------------
  -- Memory configuration
  ----------------------------------------------------------------------------
  constant WORD_COUNT : natural := MEMORY_SIZE / 4;
  constant BIT_INDEX  : natural := clog2(MEMORY_SIZE) - 1;

  ----------------------------------------------------------------------------
  -- Memory type
  ----------------------------------------------------------------------------
  type memory_array_t is array (0 to WORD_COUNT-1)
    of std_logic_vector(31 downto 0);

  ----------------------------------------------------------------------------
  -- Memory initialization function (GHDL compatible)
  ----------------------------------------------------------------------------
  impure function init_memory return memory_array_t is
    file mem_file : text;
    variable line_v : line;
    variable tmp    : std_logic_vector(31 downto 0);
    variable mem    : memory_array_t := (others => (others => '0'));
    variable idx    : integer := 0;
  begin

    if MEMORY_FILE /= "" then

      file_open(mem_file, MEMORY_FILE, read_mode);

      while not endfile(mem_file) and idx < WORD_COUNT loop
        readline(mem_file, line_v);
        hread(line_v, tmp);
        mem(idx) := tmp;
        idx := idx + 1;
      end loop;

      file_close(mem_file);

    end if;

    return mem;
  end function;

  ----------------------------------------------------------------------------
  -- Memory storage
  ----------------------------------------------------------------------------
  signal word_aligned  : boolean;
  signal beat_in_range : boolean;
  signal request_valid : boolean;
  signal memory : memory_array_t := init_memory;

begin

  word_aligned <= addr_i(1 downto 0) = "00";
  beat_in_range <= unsigned('0' & addr_i) + to_unsigned(4, 33) <=
                   to_unsigned(MEMORY_SIZE, 33);
  request_valid <= cyc_i = '1' and stb_i = '1' and
                   (not STRICT_ADDRESS_CHECKS or
                    (word_aligned and beat_in_range));

  ----------------------------------------------------------------------------
  -- Asynchronous Read
  ----------------------------------------------------------------------------
  strict_failure : if STRICT_ADDRESS_CHECKS generate
    process(clk)
    begin
      if rising_edge(clk) and cyc_i = '1' and stb_i = '1' then
        assert word_aligned
          report "Memory: misaligned byte address" severity failure;
        assert beat_in_range
          report "Memory: out-of-range 4-byte access" severity failure;
      end if;
    end process;
  end generate;

  zero_delay : if ACK_DELAY_CYCLES = 0 generate
    strict_response : if STRICT_ADDRESS_CHECKS generate
      data_o <= memory(
                  to_integer(unsigned(addr_i(BIT_INDEX downto 2)))
                )
                when (request_valid and we_i = '0')
                else (others => '0');
      ack_o <= '1' when request_valid else '0';
    end generate;

    legacy_response : if not STRICT_ADDRESS_CHECKS generate
      data_o <= memory(
                  to_integer(unsigned(addr_i(BIT_INDEX downto 2)))
                )
                when (cyc_i = '1' and stb_i = '1' and we_i = '0')
                else (others => '0');
      ack_o <= cyc_i and stb_i;
    end generate;

    process(clk)
    begin
      if rising_edge(clk) then
        if request_valid and we_i = '1' then
          memory(
            to_integer(unsigned(addr_i(BIT_INDEX downto 2)))
          ) <= data_i;
        end if;
      end if;
    end process;
  end generate;

  delayed : if ACK_DELAY_CYCLES > 0 generate
    -- One captured classic request. ACK is high in the cycle before the
    -- completion edge; withdrawal suppresses it immediately and cancels the
    -- pending write. The master holds its fields through that edge.
    signal pending   : boolean := false;
    signal countdown : natural range 0 to ACK_DELAY_CYCLES := 0;
    signal we_q      : std_logic := '0';
    signal addr_q    : std_logic_vector(31 downto 0) := (others => '0');
    signal data_q    : std_logic_vector(31 downto 0) := (others => '0');
  begin
    data_o <= memory(to_integer(unsigned(addr_q(BIT_INDEX downto 2))))
              when (pending and request_valid and we_q = '0')
              else (others => '0');
    ack_o <= '1' when (pending and request_valid and countdown = 1) else '0';

    process(clk)
    begin
      if rising_edge(clk) then
        if pending then
          if not request_valid then
            pending <= false;
            countdown <= 0;
          elsif countdown = 1 then
            if we_q = '1' then
              memory(to_integer(unsigned(addr_q(BIT_INDEX downto 2)))) <= data_q;
            end if;
            pending <= false;
            countdown <= 0;
          else
            countdown <= countdown - 1;
          end if;
        elsif request_valid then
          pending <= true;
          countdown <= ACK_DELAY_CYCLES;
          we_q <= we_i;
          addr_q <= addr_i;
          data_q <= data_i;
        end if;
      end if;
    end process;
  end generate;

end architecture rtl;
