# Frozen P2-A NEORV32 selected-generic audit — 2026-12-10

Scope: one bounded read-only source/config audit of the selected `neorv32_cpu`. This document records declarations, provenance and the minimum explicit choice/typing boundary for a candidate checked binding. It does not claim a generated binding, HDL execution, protocol behavior, real-core pass, or CFG-02 equality.

## Verified pins and authority

- The prepared RV-Bench `HEAD` is `bc479527debe00bee704f16a86b2ae739114adad`; nested `cores/neorv32` `HEAD` is `352535060d629fe2d268020e85b7959b83774581`. The 20 ordered files in [the accepted XML port observation](p2a-neorv32-xml-ports-2026-12-10.json) and [type follow-up](p2a-neorv32-xml-type-followup-2026-12-10.json) all byte-match both recorded SHA-256 lists. CPU SHA-256: `2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0`; package SHA-256: `16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c`.
- The authored [NEORV32 config](/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/neorv32.json) byte-matches both accepted config pins, SHA-256 `ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87`. The historical [overlay](/home/gabcro/Code/Processor_CI/RV-Bench/overlay/neorv32/wrappers/neorv32.vhd) SHA-256 is `6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b`, matching [the pinned topology observation](neorv32-topology-observation-2026-12-10.md). The overlay is a separate `processorci_top` adapter, not the selected top (`neorv32_cpu`: config L7; overlay L21; CPU L21).
- The authored config contains `"parameters": {}` (L6), no `generic_map` and no `connections` (entire L1–42), and selects `work_library: "neorv32"` (L31). Its `two_memory: false` and `interface: {bus_type: "Custom", memory_interface: "Dual"}` (L33–37) are distinct fields; the selected CPU has two external request/response pairs (CPU L90–95). The accepted XML artifacts report declaration types, not selected values. The [frozen P2-A row](active-phase0-1-2-4-freeze-ledger.md) remains in progress.

## All 47 generic declarations and separate overlay defaults

The [selected CPU declaration](/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32/rtl/core/neorv32_cpu.vhd) at L22–76 has **47 mandatory generics with no declaration defaults**. The accepted XML observation names all 47, and its type follow-up resolves the ten formerly unresolved subtypes (`HART_ID`, four address/ID vectors, `CPU_RF_ARCH_SEL`, `PMP_NUM_REGIONS`, `HPM_NUM_CNTS`, `HPM_CNT_WIDTH`, `NUM_HW_TRIGGERS`); the source lines below give the full subtype for every item. Each row's third column is solely a default on the historical overlay's pass-through generic declaration (overlay L22–77), forwarded to the CPU by name (overlay L126–180). **None of these 47 values is an authored selection for the selected CPU.** For every row, authored config value = absent, CPU default = absent, and effective current generated-wrapper value = unresolved. The overlay's declaration order differs for `RISCV_ISA_Zcb`; names, not ordinal positions, identify the association.

| CPU generic | CPU subtype and line | Historical overlay pass-through default and line |
| --- | --- | --- |
| `HART_ID` | `natural range 0 to 1023` (CPU L24) | `0` (overlay L25) |
| `VENDOR_ID` | `std_ulogic_vector(31 downto 0)` (CPU L25) | `(others => '0')` (overlay L26) |
| `BOOT_ADDR` | `std_ulogic_vector(31 downto 0)` (CPU L26) | `(others => '0')` (overlay L27) |
| `DEBUG_PARK_ADDR` | `std_ulogic_vector(31 downto 0)` (CPU L27) | `(others => '0')` (overlay L28) |
| `DEBUG_EXC_ADDR` | `std_ulogic_vector(31 downto 0)` (CPU L28) | `(others => '0')` (overlay L29) |
| `RISCV_ISA_C` | `boolean` (CPU L30) | `true` (overlay L31) |
| `RISCV_ISA_E` | `boolean` (CPU L31) | `false` (overlay L32) |
| `RISCV_ISA_M` | `boolean` (CPU L32) | `true` (overlay L33) |
| `RISCV_ISA_U` | `boolean` (CPU L33) | `true` (overlay L34) |
| `RISCV_ISA_Zaamo` | `boolean` (CPU L34) | `true` (overlay L35) |
| `RISCV_ISA_Zalrsc` | `boolean` (CPU L35) | `true` (overlay L36) |
| `RISCV_ISA_Zba` | `boolean` (CPU L36) | `true` (overlay L38) |
| `RISCV_ISA_Zbb` | `boolean` (CPU L37) | `true` (overlay L39) |
| `RISCV_ISA_Zbkb` | `boolean` (CPU L38) | `false` (overlay L40) |
| `RISCV_ISA_Zbkc` | `boolean` (CPU L39) | `false` (overlay L41) |
| `RISCV_ISA_Zbkx` | `boolean` (CPU L40) | `false` (overlay L42) |
| `RISCV_ISA_Zbs` | `boolean` (CPU L41) | `true` (overlay L43) |
| `RISCV_ISA_Zcb` | `boolean` (CPU L42) | `false` (overlay L37) |
| `RISCV_ISA_Zfinx` | `boolean` (CPU L43) | `false` (overlay L44) |
| `RISCV_ISA_Zibi` | `boolean` (CPU L44) | `false` (overlay L45) |
| `RISCV_ISA_Zicntr` | `boolean` (CPU L45) | `true` (overlay L46) |
| `RISCV_ISA_Zicond` | `boolean` (CPU L46) | `true` (overlay L47) |
| `RISCV_ISA_Zihpm` | `boolean` (CPU L47) | `true` (overlay L48) |
| `RISCV_ISA_Zimop` | `boolean` (CPU L48) | `false` (overlay L49) |
| `RISCV_ISA_Zknd` | `boolean` (CPU L49) | `false` (overlay L50) |
| `RISCV_ISA_Zkne` | `boolean` (CPU L50) | `false` (overlay L51) |
| `RISCV_ISA_Zknh` | `boolean` (CPU L51) | `false` (overlay L52) |
| `RISCV_ISA_Zksed` | `boolean` (CPU L52) | `false` (overlay L53) |
| `RISCV_ISA_Zksh` | `boolean` (CPU L53) | `false` (overlay L54) |
| `RISCV_ISA_Zmmul` | `boolean` (CPU L54) | `false` (overlay L55) |
| `RISCV_ISA_Sdext` | `boolean` (CPU L55) | `false` (overlay L56) |
| `RISCV_ISA_Sdtrig` | `boolean` (CPU L56) | `false` (overlay L57) |
| `RISCV_ISA_Smcntrpmf` | `boolean` (CPU L57) | `false` (overlay L58) |
| `RISCV_ISA_Smpmp` | `boolean` (CPU L58) | `false` (overlay L59) |
| `RISCV_ISA_Xcfu` | `boolean` (CPU L59) | `false` (overlay L60) |
| `CPU_TRACE_EN` | `boolean` (CPU L61) | `false` (overlay L62) |
| `CPU_CONSTT_BR_EN` | `boolean` (CPU L62) | `false` (overlay L63) |
| `CPU_FAST_MUL_EN` | `boolean` (CPU L63) | `true` (overlay L64) |
| `CPU_FAST_SHIFT_EN` | `boolean` (CPU L64) | `true` (overlay L65) |
| `CPU_RF_ARCH_SEL` | `natural range 0 to 3` (CPU L65) | `0` (overlay L66) |
| `PMP_NUM_REGIONS` | `natural range 0 to 16` (CPU L67) | `0` (overlay L68) |
| `PMP_MIN_GRANULARITY` | `natural` (CPU L68) | `4` (overlay L69) |
| `PMP_TOR_MODE_EN` | `boolean` (CPU L69) | `false` (overlay L70) |
| `PMP_NAP_MODE_EN` | `boolean` (CPU L70) | `false` (overlay L71) |
| `HPM_NUM_CNTS` | `natural range 0 to 13` (CPU L72) | `0` (overlay L73) |
| `HPM_CNT_WIDTH` | `natural range 0 to 64` (CPU L73) | `32` (overlay L74) |
| `NUM_HW_TRIGGERS` | `natural range 0 to 16` (CPU L75) | `0` (overlay L76) |

The table gives 47 of 47 CPU declarations and 47 of 47 overlay defaults. The four vector declarations have exact 32-bit `std_ulogic_vector(31 downto 0)` types; the ten subtype origins and bounds are corroborated by the [accepted XML type follow-up](p2a-neorv32-xml-type-followup-2026-12-10.json). There are **zero authored generic selections** in the selected config. Thus selected CPU generic values are **unavailable**, including the values that happen to appear as overlay defaults. A test-only candidate that copied those defaults would be a newly explicit candidate choice, not historical selected-value evidence.

## Finite boundary for a candidate checked binding

1. A reviewed candidate selection must name **all 47 generics in the table**, with one explicit actual of each declared subtype and range. The four vectors require 32-bit typed expressions; the natural values must satisfy their stated ranges. The source supplies no default for any omission. Record provenance for each chosen actual as a candidate choice; do not label overlay defaults or omitted `generic_map` as authored choices. This is the full finite generic selection boundary, not a request for more generic discovery.
2. Import the 20 pinned sources in their accepted order into `neorv32` under VHDL-2008, make `neorv32.neorv32_package` visible, and bind `entity neorv32.neorv32_cpu` from that library. Config L31 and CPU L18–19 require that library choice. The frozen legacy three-command import used effective `work`; the saved current four-command projection uses source `neorv32` and generated-wrapper/harness `work` ([topology observation](neorv32-topology-observation-2026-12-10.md), “Selection and comparison limits”). This library drift needs the existing P4-C/CFG-02 comparison, not an invented acceptance gate.
3. Associate `clk_i` with a rising-edge clock and `rstn_i` with a low-active asynchronous reset (CPU L77–80). Explicitly decide the five interrupt inputs `msi_i`, `mei_i`, `mti_i`, `firq_i(15 downto 0)`, `dbi_i` and handle output `trace_o: trace_port_t` and `sleep_o: std_ulogic` (CPU L81–89). The overlay ties interrupts low and opens status outputs (L187–194), but the config has no authored connections. The XML follow-up resolves the 27-member `trace_o` record; an output may be deliberately open only if the candidate binding makes that choice explicitly.
4. Bind the instruction pair `ibus_req_o: out bus_req_t` / `ibus_rsp_i: in bus_rsp_t` and data pair `dbus_req_o: out bus_req_t` / `dbus_rsp_i: in bus_rsp_t` by distinct roles (CPU L90–95). The [package](/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32/rtl/core/neorv32_package.vhd) defines request members `meta[4:0]`, `addr[31:0]`, `data[31:0]`, `ben[3:0]`, `stb`, `rw`, `amo`, `amoop[3:0]`, `burst`, `lock`, `fence` (L107–120); each response has `ack`, `err`, `data[31:0]` (L137–149). A candidate must provide typed response values for both inputs and preserve separate request destinations. A constant terminated response (package L144–149) can satisfy type shape but cannot demonstrate response behavior. The historical overlay's scalar groups and registered ACK/data wiring (L203–252) are adapter evidence, not a generated binding or classic Wishbone qualification.

These four items are the minimally sufficient explicit *selection and typing* boundary for a candidate checked binding; they do not establish transaction timing or physical backing. The already frozen original criteria still require P2-A selected generic/role observation, P2-B checked typed mapping, P4-B storage/topology disposition, and P4-C effective VHDL job and response evidence before their respective claims. No new gate is introduced. Physical storage arrangement remains **UNKNOWN**; the two external roles and `two_memory: false` do not count RAM instances. NEORV32 executable CFG-02 equality remains **unavailable** because the authored generic/connection selections are missing and saved current mapping/subprocesses were stubbed. There was no simulator run or behavioral/real-core pass in this audit.
