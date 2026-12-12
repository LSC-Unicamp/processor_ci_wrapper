"""Pinned T02x VHDL instruction/data bridge for the selected true-only route.

The public preflight and entity hash check live in main.py and make_wrapper.py.
This module only emits the two finite one-outstanding edge machines measured by
the T02x held-request fixture. No general Wishbone protocol claim is implied.
"""

T02X_PORTS = {
    "instr_req_o": "t02x_req",
    "instr_gnt_i": "t02x_grant",
    "instr_rvalid_i": "t02x_valid",
    "instr_addr_o": "t02x_addr",
    "instr_rdata_i": "t02x_response_word",
    "data_req_o": "t02x_data_req",
    "data_gnt_i": "t02x_data_grant",
    "data_rvalid_i": "t02x_data_valid",
    "data_we_o": "t02x_data_we",
    "data_be_o": "t02x_data_be",
    "data_addr_o": "t02x_data_addr",
    "data_wdata_o": "t02x_data_wdata",
    "data_rdata_i": "t02x_data_response_word",
}

INSTRUCTION_DECLARATIONS = """  -- One outstanding pinned T02x instruction fetch.
  type t02x_fetch_state_t is (fetch_idle, fetch_wait_ack, fetch_response);
  signal t02x_fetch_state : t02x_fetch_state_t := fetch_idle;
  signal t02x_req, t02x_grant, t02x_valid : std_logic;
  signal t02x_addr, t02x_held_addr, t02x_response_word : std_logic_vector(31 downto 0);
"""

INSTRUCTION_LOGIC = """  t02x_grant <= '1' when t02x_fetch_state = fetch_idle and
                            t02x_req = '1' and core_ack = '0' and
                            rst_core = '0' else '0';
  core_cyc <= '1' when t02x_fetch_state = fetch_wait_ack else '0';
  core_addr <= t02x_held_addr;
  t02x_valid <= '1' when t02x_fetch_state = fetch_response else '0';

  process(clk_core, rst_core)
  begin
    if rst_core = '1' then
      t02x_fetch_state <= fetch_idle;
      t02x_held_addr <= (others => '0');
      t02x_response_word <= (others => '0');
    elsif rising_edge(clk_core) then
      case t02x_fetch_state is
        when fetch_idle =>
          if t02x_req = '1' and core_ack = '0' then
            t02x_held_addr <= t02x_addr;
            t02x_fetch_state <= fetch_wait_ack;
          end if;
        when fetch_wait_ack =>
          if core_ack = '1' then
            t02x_response_word <= core_data_in;
            t02x_fetch_state <= fetch_response;
          end if;
        when fetch_response =>
          t02x_fetch_state <= fetch_idle;
      end case;
    end if;
  end process;
"""

DATA_DECLARATIONS = """  -- One outstanding pinned T02x data request.
  type t02x_data_state_t is (data_idle, data_wait_ack, data_response);
  signal t02x_data_state : t02x_data_state_t := data_idle;
  signal t02x_data_req, t02x_data_grant, t02x_data_valid : std_logic;
  signal t02x_data_we, t02x_held_we : std_logic;
  signal t02x_data_be, t02x_held_be : std_logic_vector(3 downto 0);
  signal t02x_data_addr, t02x_held_data_addr : std_logic_vector(31 downto 0);
  signal t02x_data_wdata, t02x_held_wdata : std_logic_vector(31 downto 0);
  signal t02x_data_response_word : std_logic_vector(31 downto 0);
"""

DATA_LOGIC = """  t02x_data_grant <= '1' when t02x_data_state = data_idle and
                                 t02x_data_req = '1' and data_mem_ack = '0' and
                                 rst_core = '0' else '0';
  data_mem_cyc <= '1' when t02x_data_state = data_wait_ack else '0';
  data_mem_we <= t02x_held_we;
  data_mem_sel <= t02x_held_be;
  data_mem_addr <= t02x_held_data_addr;
  data_mem_data_out <= t02x_held_wdata;
  t02x_data_valid <= '1' when t02x_data_state = data_response else '0';

  process(clk_core, rst_core)
  begin
    if rst_core = '1' then
      t02x_data_state <= data_idle;
      t02x_held_we <= '0';
      t02x_held_be <= (others => '0');
      t02x_held_data_addr <= (others => '0');
      t02x_held_wdata <= (others => '0');
      t02x_data_response_word <= (others => '0');
    elsif rising_edge(clk_core) then
      case t02x_data_state is
        when data_idle =>
          if t02x_data_req = '1' and data_mem_ack = '0' then
            t02x_held_we <= t02x_data_we;
            t02x_held_be <= t02x_data_be;
            t02x_held_data_addr <= t02x_data_addr;
            t02x_held_wdata <= t02x_data_wdata;
            t02x_data_state <= data_wait_ack;
          end if;
        when data_wait_ack =>
          if data_mem_ack = '1' then
            t02x_data_response_word <= data_mem_data_in;
            t02x_data_state <= data_response;
          end if;
        when data_response =>
          t02x_data_state <= data_idle;
      end case;
    end if;
  end process;
"""


def render_t02x_held_bridge() -> tuple[str, str]:
    """Return declarations and statements for the exact pinned VHDL route."""
    return INSTRUCTION_DECLARATIONS + DATA_DECLARATIONS, INSTRUCTION_LOGIC + DATA_LOGIC
