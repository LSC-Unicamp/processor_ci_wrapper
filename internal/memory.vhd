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
    ACK_DELAY_CYCLES : natural := 0;
    -- Per-instance seeded wait within 1..ACK_DELAY_CYCLES. Zero retains the
    -- fixed-delay path; it is invalid to seed an immediate responder.
    ACK_DELAY_SEED : natural := 0;
    -- Existing instances retain whole-word writes until explicitly selected.
    BYTE_MASK_OPT_IN : boolean := false
  );
  port (
    clk    : in  std_logic;

    cyc_i  : in  std_logic;
    stb_i  : in  std_logic;
    we_i   : in  std_logic;
    sel_i  : in  std_logic_vector(3 downto 0) := (others => '1');

    addr_i : in  std_logic_vector(31 downto 0);
    data_i : in  std_logic_vector(31 downto 0);
    data_o : out std_logic_vector(31 downto 0);

    ack_o  : out std_logic
  );
end entity Memory;

architecture rtl of Memory is

  -- Match the selected 32-bit xorshift draw used by the SV responder. A
  -- natural seed has a known, nonnegative value on every VHDL implementation.
  function xorshift32(state : unsigned(31 downto 0)) return unsigned is
    variable next_state : unsigned(31 downto 0);
  begin
    next_state := state xor shift_left(state, 13);
    next_state := next_state xor shift_right(next_state, 17);
    next_state := next_state xor shift_left(next_state, 5);
    return next_state;
  end function;

  function seeded_wait(state : unsigned(31 downto 0);
                       upper_bound : natural) return natural is
  begin
    return 1 + to_integer(state mod to_unsigned(upper_bound, 32));
  end function;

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

  invalid_seed : if ACK_DELAY_CYCLES = 0 and ACK_DELAY_SEED /= 0 generate
    assert false report "Memory: ACK_DELAY_SEED requires positive ACK_DELAY_CYCLES"
      severity failure;
  end generate;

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
          if BYTE_MASK_OPT_IN then
            assert not is_x(sel_i)
              report "Memory: unknown byte select" severity failure;
            for byte_index in 0 to 3 loop
              if sel_i(byte_index) = '1' then
                memory(to_integer(unsigned(addr_i(BIT_INDEX downto 2))))
                  (byte_index*8+7 downto byte_index*8) <=
                  data_i(byte_index*8+7 downto byte_index*8);
              end if;
            end loop;
          else
            memory(to_integer(unsigned(addr_i(BIT_INDEX downto 2)))) <= data_i;
          end if;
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
    signal sel_q     : std_logic_vector(3 downto 0) := (others => '1');
    signal next_wait : natural range 1 to ACK_DELAY_CYCLES;
    signal completion_ready : boolean;
  begin
    fixed_wait : if ACK_DELAY_SEED = 0 generate
      next_wait <= ACK_DELAY_CYCLES;
    end generate;

    seeded_wait_generator : if ACK_DELAY_SEED /= 0 generate
      signal state : unsigned(31 downto 0) :=
                     to_unsigned(ACK_DELAY_SEED, 32);
      signal next_state : unsigned(31 downto 0);
    begin
      next_state <= xorshift32(state);
      next_wait <= seeded_wait(next_state, ACK_DELAY_CYCLES);
      -- Cancellation and idle time leave the next draw available. Only an
      -- acknowledged request advances this Memory instance's sequence.
      process(clk)
      begin
        if rising_edge(clk) and completion_ready then
          state <= next_state;
        end if;
      end process;
    end generate;

    data_o <= memory(to_integer(unsigned(addr_q(BIT_INDEX downto 2))))
              when (pending and request_valid and we_q = '0')
              else (others => '0');
    completion_ready <= pending and request_valid and countdown = 1;
    ack_o <= '1' when completion_ready else '0';

    process(clk)
    begin
      if rising_edge(clk) then
        if pending then
          if not request_valid then
            pending <= false;
            countdown <= 0;
          elsif countdown = 1 then
            if we_q = '1' then
              if BYTE_MASK_OPT_IN then
                for byte_index in 0 to 3 loop
                  if sel_q(byte_index) = '1' then
                    memory(to_integer(unsigned(addr_q(BIT_INDEX downto 2))))
                      (byte_index*8+7 downto byte_index*8) <=
                      data_q(byte_index*8+7 downto byte_index*8);
                  end if;
                end loop;
              else
                memory(to_integer(unsigned(addr_q(BIT_INDEX downto 2)))) <= data_q;
              end if;
            end if;
            pending <= false;
            countdown <= 0;
          else
            countdown <= countdown - 1;
          end if;
        elsif request_valid then
          if BYTE_MASK_OPT_IN then
            assert not is_x(sel_i)
              report "Memory: unknown byte select" severity failure;
          end if;
          pending <= true;
          countdown <= next_wait;
          we_q <= we_i;
          addr_q <= addr_i;
          data_q <= data_i;
          sel_q <= sel_i;
        end if;
      end if;
    end process;
  end generate;

end architecture rtl;
