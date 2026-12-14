-- Bus type: AHB

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

library ieee;
use ieee.std_logic_1164.all;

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



  );
end entity processorci_top;

architecture rtl of processorci_top is

  component fixture_core is
  port (
    clk_i : in std_logic;
    rst_ni : in std_logic;
    HADDR : out std_logic_vector(31 downto 0);
    HTRANS : out std_logic_vector(1 downto 0);
    HWRITE : out std_logic;
    HSIZE : out std_logic_vector(2 downto 0);
    HBURST : out std_logic_vector(2 downto 0);
    HPROT : out std_logic_vector(3 downto 0);
    HMASTLOCK : out std_logic;
    HWDATA : out std_logic_vector(31 downto 0);
    HRDATA : in std_logic_vector(31 downto 0);
    HREADY : in std_logic;
    HRESP : in std_logic_vector(1 downto 0)
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;



  

  
-- AHB - Instruction bus
signal HADDR      : std_logic_vector(31 downto 0);
signal HWRITE     : std_logic;
signal HSIZE      : std_logic_vector(2 downto 0);
signal HBURST     : std_logic_vector(2 downto 0);
signal HMASTLOCK  : std_logic;
signal HPROT      : std_logic_vector(3 downto 0);
signal HTRANS     : std_logic_vector(1 downto 0);
signal HWDATA     : std_logic_vector(31 downto 0);
signal HRDATA     : std_logic_vector(31 downto 0);
signal HREADY     : std_logic;
signal HRESP      : std_logic_vector(1 downto 0);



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



  -- Core space
  ahb2wb_inst : entity work.ahb_to_wishbone
  generic map (
    ADDR_WIDTH => 32,
    DATA_WIDTH => 32,
    HOLD_SINGLE_REQUEST => true,
    REQUIRE_VALID_HTRANS => true,
    SINGLE_ONLY_RUNTIME_GUARD => true
  )
  port map (
    -- Clock & Reset
    HCLK      => clk_core,
    HRESETn   => not rst_core,

    -- AHB interface
    HADDR     => HADDR,
    HTRANS    => HTRANS,
    HWRITE    => HWRITE,
    HSIZE     => HSIZE,
    HBURST    => HBURST,
    HPROT     => HPROT,
    HLOCK     => HMASTLOCK,
    HWDATA    => HWDATA,
    HREADY    => HREADY,
    HRDATA    => HRDATA,
    HREADYOUT => HREADY,
    HRESP     => HRESP,

    -- Wishbone interface
    wb_cyc    => core_cyc,
    wb_stb    => core_stb,
    wb_we     => core_we,
    wb_wstrb  => core_sel,
    wb_adr    => core_addr,
    wb_dat_w  => core_data_out,
    wb_dat_r  => core_data_in,
    wb_ack    => core_ack
  );


  u_processor : fixture_core
  port map (
    clk_i     => clk_core,
    rst_ni    => not rst_core,
    HADDR     => HADDR,
    HTRANS    => HTRANS,
    HWRITE    => HWRITE,
    HSIZE     => HSIZE,
    HBURST    => HBURST,
    HPROT     => HPROT,
    HMASTLOCK => HMASTLOCK,
    HWDATA    => HWDATA,
    HRDATA    => HRDATA,
    HREADY    => HREADY,
    HRESP     => HRESP 
  );

  -- assign mappings
  

end architecture rtl;