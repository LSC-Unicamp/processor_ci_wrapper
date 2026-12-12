-- Bus type: Custom

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

library ieee;
use ieee.std_logic_1164.all;
library neorv32;
use neorv32.neorv32_package.all;

entity processorci_top is
  generic (
    CLK_FREQ            : natural := 50000000;
    BIT_RATE            : natural := 115200;
    PAYLOAD_BITS        : natural := 8;
    BUFFER_SIZE         : natural := 8;
    PULSE_CONTROL_BITS  : natural := 1;
    BUS_WIDTH           : natural := 32;
    WORD_SIZE_BY        : natural := 4;
    ID                  : natural := 0;
    RESET_CLK_CYCLES    : natural := 0;
    MEMORY_FILE         : string  := "";
    MEMORY_SIZE         : natural := 4096;
    PIPELINED_WISHBONE  : boolean := false
  );
  port (

    sys_clk        : in  std_logic;  -- Clock de sistema
    rst_n          : in  std_logic;  -- Reset do sistema

    core_cyc       : out std_logic;  -- Indica uma transação ativa
    core_stb       : out std_logic;  -- Indica uma solicitação ativa
    core_we        : out std_logic;  -- 1 = Write, 0 = Read
    core_sel       : out std_logic_vector(3 downto 0);   -- Seletores de byte
    core_addr      : out std_logic_vector(31 downto 0);  -- Endereço
    core_data_out  : out std_logic_vector(31 downto 0);  -- Dados de entrada (para escrita)
    core_data_in   : in  std_logic_vector(31 downto 0);  -- Dados de saída (para leitura)
    core_ack       : in  std_logic   -- Confirmação da transação

    ;
    data_mem_cyc       : out std_logic;
    data_mem_stb       : out std_logic;
    data_mem_we        : out std_logic;
    data_mem_sel       : out std_logic_vector(3 downto 0);
    data_mem_addr      : out std_logic_vector(31 downto 0);
    data_mem_data_out  : out std_logic_vector(31 downto 0);
    data_mem_data_in   : in  std_logic_vector(31 downto 0);
    data_mem_ack       : in  std_logic



  );
end entity processorci_top;

architecture rtl of processorci_top is

  

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;


  signal data_mem_data_in_mux : std_logic_vector(31 downto 0);
  signal data_mem_ack_mux     : std_logic;


    signal ibus_req, dbus_req : bus_req_t;
  signal ibus_rsp, dbus_rsp : bus_rsp_t;
  signal ibus_pending : std_logic := '0';
  signal ibus_addr_q, ibus_data_q : std_logic_vector(31 downto 0) := (others => '0');
  signal ibus_sel_q : std_logic_vector(3 downto 0) := (others => '0');
  signal ibus_we_q : std_logic := '0';
  signal ibus_rsp_ack : std_ulogic := '0';
  signal ibus_rsp_data : std_ulogic_vector(31 downto 0) := (others => '0');
  signal dbus_pending : std_logic := '0';
  signal dbus_addr_q, dbus_data_q : std_logic_vector(31 downto 0) := (others => '0');
  signal dbus_sel_q : std_logic_vector(3 downto 0) := (others => '0');
  signal dbus_we_q : std_logic := '0';
  signal dbus_rsp_ack : std_ulogic := '0';
  signal dbus_rsp_data : std_ulogic_vector(31 downto 0) := (others => '0');

  

begin

  clk_core <= sys_clk;
  rst_core <= not rst_n;



  p_core_pipeline : if PIPELINED_WISHBONE generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        if rst_core = '1' then
          core_ack_mux     <= '0';
          core_data_in_mux <= (others => '0');
        else
          core_ack_mux     <= core_ack;
          core_data_in_mux <= core_data_in;
        end if;
      end if;
    end process;
  end generate;

  p_core_passthrough : if not PIPELINED_WISHBONE generate
    core_ack_mux     <= core_ack;
    core_data_in_mux <= core_data_in;
  end generate;


  p_data_mem_pipeline : if PIPELINED_WISHBONE generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        if rst_core = '1' then
          data_mem_ack_mux     <= '0';
          data_mem_data_in_mux <= (others => '0');
        else
          data_mem_ack_mux     <= data_mem_ack;
          data_mem_data_in_mux <= data_mem_data_in;
        end if;
      end if;
    end process;
  end generate;

  p_data_mem_passthrough : if not PIPELINED_WISHBONE generate
    data_mem_ack_mux     <= data_mem_ack;
    data_mem_data_in_mux <= data_mem_data_in;
  end generate;


  -- Core space
  

  u_processor : entity neorv32.neorv32_cpu
  generic map (
    HART_ID => 0,
    VENDOR_ID => (others => '0'),
    BOOT_ADDR => (others => '0'),
    DEBUG_PARK_ADDR => (others => '0'),
    DEBUG_EXC_ADDR => (others => '0'),
    RISCV_ISA_C => true,
    RISCV_ISA_E => false,
    RISCV_ISA_M => true,
    RISCV_ISA_U => true,
    RISCV_ISA_Zaamo => true,
    RISCV_ISA_Zalrsc => true,
    RISCV_ISA_Zba => true,
    RISCV_ISA_Zbb => true,
    RISCV_ISA_Zbkb => false,
    RISCV_ISA_Zbkc => false,
    RISCV_ISA_Zbkx => false,
    RISCV_ISA_Zbs => true,
    RISCV_ISA_Zcb => false,
    RISCV_ISA_Zfinx => false,
    RISCV_ISA_Zibi => false,
    RISCV_ISA_Zicntr => true,
    RISCV_ISA_Zicond => true,
    RISCV_ISA_Zihpm => true,
    RISCV_ISA_Zimop => false,
    RISCV_ISA_Zknd => false,
    RISCV_ISA_Zkne => false,
    RISCV_ISA_Zknh => false,
    RISCV_ISA_Zksed => false,
    RISCV_ISA_Zksh => false,
    RISCV_ISA_Zmmul => false,
    RISCV_ISA_Sdext => false,
    RISCV_ISA_Sdtrig => false,
    RISCV_ISA_Smcntrpmf => false,
    RISCV_ISA_Smpmp => false,
    RISCV_ISA_Xcfu => false,
    CPU_TRACE_EN => false,
    CPU_CONSTT_BR_EN => false,
    CPU_FAST_MUL_EN => true,
    CPU_FAST_SHIFT_EN => true,
    CPU_RF_ARCH_SEL => 0,
    PMP_NUM_REGIONS => 0,
    PMP_MIN_GRANULARITY => 4,
    PMP_TOR_MODE_EN => false,
    PMP_NAP_MODE_EN => false,
    HPM_NUM_CNTS => 0,
    HPM_CNT_WIDTH => 32,
    NUM_HW_TRIGGERS => 0
  )
  port map (
    clk_i      => clk_core,
    rstn_i     => not rst_core,
    trace_o    => open,
    sleep_o    => open,
    msi_i      => '0',
    mei_i      => '0',
    mti_i      => '0',
    firq_i     => (others => '0'),
    dbi_i      => '0',
    ibus_req_o => ibus_req,
    ibus_rsp_i => ibus_rsp,
    dbus_req_o => dbus_req,
    dbus_rsp_i => dbus_rsp 
  );

  -- assign mappings
  
  -- Explicit ibus policy: one outstanding scalar request, zero error.
  core_cyc <= ibus_pending;
  core_stb <= ibus_pending;
  core_addr <= ibus_addr_q;
  core_data_out <= ibus_data_q;
  core_sel <= ibus_sel_q;
  core_we <= ibus_we_q;
  ibus_rsp <= (ack => ibus_rsp_ack, err => '0', data => ibus_rsp_data);

  p_ibus_bridge : process (clk_core)
  begin
    if rising_edge(clk_core) then
      if rst_core = '1' then
        ibus_pending <= '0';
        ibus_rsp_ack <= '0';
        ibus_rsp_data <= (others => '0');
        ibus_addr_q <= (others => '0');
        ibus_data_q <= (others => '0');
        ibus_sel_q <= (others => '0');
        ibus_we_q <= '0';
      else
        ibus_rsp_ack <= '0';
        assert ibus_req.fence = '0'
          report "NEORV32 ibus fence event is unsupported" severity failure;
        if ibus_pending = '0' then
          if ibus_req.stb = '1' then
            if ibus_req.amo = '1' or ibus_req.burst = '1' or
               ibus_req.lock = '1' then
              assert false report "NEORV32 ibus atomic/burst/lock request is unsupported"
                severity failure;
            else
              ibus_addr_q <= std_logic_vector(ibus_req.addr);
              ibus_data_q <= std_logic_vector(ibus_req.data);
              ibus_sel_q <= std_logic_vector(ibus_req.ben);
              ibus_we_q <= ibus_req.rw;
              ibus_pending <= '1';
            end if;
          end if;
        else
          assert ibus_req.stb = '0'
            report "NEORV32 ibus overlapping request is unsupported" severity failure;
          if core_ack = '1' then
            ibus_rsp_data <= std_ulogic_vector(core_data_in);
            ibus_rsp_ack <= '1';
            ibus_pending <= '0';
          end if;
        end if;
      end if;
    end if;
  end process;


  -- Explicit dbus policy: one outstanding scalar request, zero error.
  data_mem_cyc <= dbus_pending;
  data_mem_stb <= dbus_pending;
  data_mem_addr <= dbus_addr_q;
  data_mem_data_out <= dbus_data_q;
  data_mem_sel <= dbus_sel_q;
  data_mem_we <= dbus_we_q;
  dbus_rsp <= (ack => dbus_rsp_ack, err => '0', data => dbus_rsp_data);

  p_dbus_bridge : process (clk_core)
  begin
    if rising_edge(clk_core) then
      if rst_core = '1' then
        dbus_pending <= '0';
        dbus_rsp_ack <= '0';
        dbus_rsp_data <= (others => '0');
        dbus_addr_q <= (others => '0');
        dbus_data_q <= (others => '0');
        dbus_sel_q <= (others => '0');
        dbus_we_q <= '0';
      else
        dbus_rsp_ack <= '0';
        assert dbus_req.fence = '0'
          report "NEORV32 dbus fence event is unsupported" severity failure;
        if dbus_pending = '0' then
          if dbus_req.stb = '1' then
            if dbus_req.amo = '1' or dbus_req.burst = '1' or
               dbus_req.lock = '1' then
              assert false report "NEORV32 dbus atomic/burst/lock request is unsupported"
                severity failure;
            else
              dbus_addr_q <= std_logic_vector(dbus_req.addr);
              dbus_data_q <= std_logic_vector(dbus_req.data);
              dbus_sel_q <= std_logic_vector(dbus_req.ben);
              dbus_we_q <= dbus_req.rw;
              dbus_pending <= '1';
            end if;
          end if;
        else
          assert dbus_req.stb = '0'
            report "NEORV32 dbus overlapping request is unsupported" severity failure;
          if data_mem_ack = '1' then
            dbus_rsp_data <= std_ulogic_vector(data_mem_data_in);
            dbus_rsp_ack <= '1';
            dbus_pending <= '0';
          end if;
        end if;
      end if;
    end if;
  end process;


end architecture rtl;