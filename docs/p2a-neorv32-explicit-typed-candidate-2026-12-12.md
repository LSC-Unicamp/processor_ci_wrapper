# NEORV32 explicit typed binding candidate — source-only

This is a **new candidate selection**, not a description of the current selected run. The pinned `neorv32.json` selects `neorv32_cpu` with `parameters: {}`, no `generic_map`, and no `connections`. Its `Custom`/`Dual` interface has two CPU request/response roles although `two_memory` is false. The selected CPU declares 47 required generics without defaults, so the current generated route stops before HDL. No values below are silently inherited from the historical overlay.

## Exact source pins

| Selected input | SHA-256 |
| --- | --- |
| `RV-Bench/config/cores/neorv32.json` | `ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87` |
| `RV-Bench/cores/neorv32/rtl/core/neorv32_cpu.vhd` | `2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0` |
| `RV-Bench/cores/neorv32/rtl/core/neorv32_package.vhd` | `16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c` |
| Historical `RV-Bench/overlay/neorv32/wrappers/neorv32.vhd` | `6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b` |
| Wrapper `main.py` at foundation `98b0be4` | `2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77` |
| Wrapper `core/make_wrapper.py` at foundation `98b0be4` | `7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c` |

RV-Bench HEAD is `bc479527debe00bee704f16a86b2ae739114adad`; nested NEORV32 HEAD is `352535060d629fe2d268020e85b7959b83774581`. The exact ordered 20-source byte inventory is in [the accepted XML port observation](p2a-neorv32-xml-ports-2026-12-10.json). CPU lines 22–76 and overlay lines 22–77 supply the names, types, and historical defaults used to construct this candidate. Package lines 107–149 define the two record types. Any changed pin requires a fresh review before treating this candidate as applicable.

## Candidate generic actuals

Each row is one *proposed explicit VHDL actual* in the selected CPU's name order. The boolean and natural literals are typed by their CPU formal. Each `(others => '0')` is typed by its 32-bit `std_ulogic_vector(31 downto 0)` formal. These values happen to equal the historical overlay's defaults; that provenance does not make them authored selections. The candidate must be stored as an explicit, reviewed `generic_map` or typed manifest before a generated job can use it.

| Generic | Declared type | Candidate actual |
| --- | --- | --- |
| `HART_ID` | natural 0–1023 | `0` |
| `VENDOR_ID` | std_ulogic_vector(31 downto 0) | `(others => '0')` |
| `BOOT_ADDR` | std_ulogic_vector(31 downto 0) | `(others => '0')` |
| `DEBUG_PARK_ADDR` | std_ulogic_vector(31 downto 0) | `(others => '0')` |
| `DEBUG_EXC_ADDR` | std_ulogic_vector(31 downto 0) | `(others => '0')` |
| `RISCV_ISA_C` | boolean | `true` |
| `RISCV_ISA_E` | boolean | `false` |
| `RISCV_ISA_M` | boolean | `true` |
| `RISCV_ISA_U` | boolean | `true` |
| `RISCV_ISA_Zaamo` | boolean | `true` |
| `RISCV_ISA_Zalrsc` | boolean | `true` |
| `RISCV_ISA_Zba` | boolean | `true` |
| `RISCV_ISA_Zbb` | boolean | `true` |
| `RISCV_ISA_Zbkb` | boolean | `false` |
| `RISCV_ISA_Zbkc` | boolean | `false` |
| `RISCV_ISA_Zbkx` | boolean | `false` |
| `RISCV_ISA_Zbs` | boolean | `true` |
| `RISCV_ISA_Zcb` | boolean | `false` |
| `RISCV_ISA_Zfinx` | boolean | `false` |
| `RISCV_ISA_Zibi` | boolean | `false` |
| `RISCV_ISA_Zicntr` | boolean | `true` |
| `RISCV_ISA_Zicond` | boolean | `true` |
| `RISCV_ISA_Zihpm` | boolean | `true` |
| `RISCV_ISA_Zimop` | boolean | `false` |
| `RISCV_ISA_Zknd` | boolean | `false` |
| `RISCV_ISA_Zkne` | boolean | `false` |
| `RISCV_ISA_Zknh` | boolean | `false` |
| `RISCV_ISA_Zksed` | boolean | `false` |
| `RISCV_ISA_Zksh` | boolean | `false` |
| `RISCV_ISA_Zmmul` | boolean | `false` |
| `RISCV_ISA_Sdext` | boolean | `false` |
| `RISCV_ISA_Sdtrig` | boolean | `false` |
| `RISCV_ISA_Smcntrpmf` | boolean | `false` |
| `RISCV_ISA_Smpmp` | boolean | `false` |
| `RISCV_ISA_Xcfu` | boolean | `false` |
| `CPU_TRACE_EN` | boolean | `false` |
| `CPU_CONSTT_BR_EN` | boolean | `false` |
| `CPU_FAST_MUL_EN` | boolean | `true` |
| `CPU_FAST_SHIFT_EN` | boolean | `true` |
| `CPU_RF_ARCH_SEL` | natural 0–3 | `0` |
| `PMP_NUM_REGIONS` | natural 0–16 | `0` |
| `PMP_MIN_GRANULARITY` | natural | `4` |
| `PMP_TOR_MODE_EN` | boolean | `false` |
| `PMP_NAP_MODE_EN` | boolean | `false` |
| `HPM_NUM_CNTS` | natural 0–13 | `0` |
| `HPM_CNT_WIDTH` | natural 0–64 | `32` |
| `NUM_HW_TRIGGERS` | natural 0–16 | `0` |

This table contains 47 distinct CPU generic names. `PMP_MIN_GRANULARITY=4` also follows the source comment's power-of-two/minimum-four constraint; a generic type check alone would not enforce that semantic rule.

## Separate record and external binding candidate

The CPU source declares `ibus_req_o: out bus_req_t`, `ibus_rsp_i: in bus_rsp_t`, `dbus_req_o: out bus_req_t`, and `dbus_rsp_i: in bus_rsp_t` (CPU lines 90–95). They must remain two distinct roles. A typed wrapper would import `neorv32.neorv32_package.all`, declare `ibus_req, dbus_req: bus_req_t` and `ibus_rsp, dbus_rsp: bus_rsp_t`, and associate those four names one-to-one. A dedicated bridge, separately reviewed from the generic choices, would connect the instruction pair to `core_*` and the data pair to `data_mem_*`.

| CPU association | Candidate typed wrapper object | Required external bridge decision |
| --- | --- | --- |
| `ibus_req_o` | distinct `ibus_req: bus_req_t` | `addr`, `data`, `ben`, `stb`, `rw` to instruction `core_*`; explicitly disposition `meta`, `amo`, `amoop`, `burst`, `lock`, `fence` |
| `ibus_rsp_i` | distinct `ibus_rsp: bus_rsp_t` | `ack`, `err`, `data` from instruction response; decide registered versus direct ACK/data and error behavior |
| `dbus_req_o` | distinct `dbus_req: bus_req_t` | Same member review to data `data_mem_*`, with no cross-role alias |
| `dbus_rsp_i` | distinct `dbus_rsp: bus_rsp_t` | Same response review from data channel, independent of instruction channel |
| `clk_i`, `rstn_i` | clock, active-low reset | Explicit clock/reset polarity and timing |
| `msi_i`, `mei_i`, `mti_i`, `firq_i`, `dbi_i` | five explicit interrupt choices | Historical overlay ties them low; new route must opt into those choices |
| `trace_o`, `sleep_o` | explicit output destinations or `open` | Historical overlay opens them; new route must state that choice |

The package defines request fields `meta[4:0]`, `addr[31:0]`, `data[31:0]`, `ben[3:0]`, `stb`, `rw`, `amo`, `amoop[3:0]`, `burst`, `lock`, `fence`; response fields are `ack`, `err`, `data[31:0]`. The historical overlay (lines 203–252) uses registered ACK/data, `core_cyc='1'` and `data_mem_cyc='1'`, and fixed `err='0'`. Those are candidate bridge policies requiring explicit approval and independent response evidence, not implied generated behavior. The CPU's two roles and `two_memory=false` do not prove two physical RAMs or determine a split image.

## Adversarial admission matrix

| Mutation of the candidate | Expected result before promotion | Reason |
| --- | --- | --- |
| Omit any one of 47 generic names, including `RISCV_ISA_Zcb` | Reject | CPU has no declaration default; current renderer already rejects missing values. |
| Add unknown generic or case-duplicate spelling | Reject | Require exact 47-name set under VHDL case-insensitive identity. |
| Replace a boolean with JSON string `"true"`, integer `1`, or null | Reject | A typed selection must distinguish booleans from strings and numbers. |
| Change `HART_ID` to `-1` or `1024`; `CPU_RF_ARCH_SEL` to `4`; `HPM_CNT_WIDTH` to `65` | Reject | CPU subtype ranges. |
| Change `PMP_MIN_GRANULARITY` to `0`, `3`, or `6` | Reject | Natural and documented minimum-four/power-of-two constraint. |
| Change one vector to 31 or 33 bits, or use an unreviewed expression | Reject | Four exact 32-bit `std_ulogic_vector` formals. |
| Reuse `ibus_req`/`ibus_rsp` for the data role, swap roles, or use an untyped scalar | Reject | Distinct native record types and role identity. |
| Omit or mistype any `bus_rsp_t` member, map a response to a request object, or tie ACK to a constant without a reviewed policy | Reject | Complete typed response contract and independent completion. |
| Change the CPU/package/config byte pin or any member of the ordered 20-source inventory | Reject pending review | Candidate applies only to the frozen source set. |
| Omit/false opt-in on the existing config | Preserve existing behavior | Historical defaults are not an implicit fill. |

## First implementation decision

The current public route passes `config_data.get('generic_map', {})` to `generate_instance_vhdl` (`main.py` lines 1114–1122). With the pinned config that is empty, and the renderer raises on required missing generics (`core/make_wrapper.py` lines 816–830). Its record-input helper accepts a caller-supplied aggregate but does not prove package identity, all record members, role separation, or response timing (`core/make_wrapper.py` lines 101–114, 1073–1092). The route presently asks a model for connections when none are authored (`main.py` lines 1076–1098). Thus a safe *public* typed selection cannot be established solely by a tests/docs change while leaving both public route and renderer untouched.

The first decision is to accept or revise the **47 explicit candidate values** and, separately, the two typed record bridges including interrupt/status and response timing policies. Once those are explicit, a finite default-off NEORV32-only manifest and public preflight can pin all 20 sources, validate exact generic names/types/ranges and record roles, then render and compile one generated wrapper. The selected legacy config must remain unfilled. No HDL, simulator, model, real-core signature, topology, or CFG-02 equality check ran here; P2-A, P2-B, P4-B and P4-C remain open.
