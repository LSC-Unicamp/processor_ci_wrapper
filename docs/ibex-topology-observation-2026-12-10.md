# WRAP-02/M2: pinned ibex top-port observation (2026-12-10)

This is one read-only observation of `ibex_top` using the accepted `c6684f9` context. It is not a production connection plan, CFG-02 migration, or M2 closure. The neutral `core-config/v1` 1.1.0 contract and saved CFG-02 consumer comparisons are unchanged.

## Pins and scope

| Item | Verified value |
| --- | --- |
| RV-Bench root | `/home/gabcro/Code/Processor_CI/RV-Bench` |
| RV-Bench config repository | HEAD `bc479527debe00bee704f16a86b2ae739114adad`; equals legacy baseline `source_config_repo_commit` |
| Config | `config/cores/ibex.json`, SHA-256 `4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216`; equals both saved job and legacy baseline |
| Source | `cores/ibex` HEAD `19592a1fc7ba7e85427906cd4d86b8356b91a45d`; equals saved job; all 65 selected compile-source files exist and each working-tree Git blob equals that revision's blob |
| Selected-source byte digest | SHA-256 `9a0eee8de07a23663291b39949ed6d703d1b35830de0fb46750a29f9863e1633`, computed in saved order over each UTF-8 relative path, NUL byte, and raw SHA-256 digest of file bytes, concatenated; this records the verified 65-file selection, not a saved baseline digest |
| Top source | `rtl/ibex_top.sv` SHA-256 `4ac2430fa4467bf9be66afc90465240c216f36d0158ec6d0f7064bb36d9a200e` |
| Saved overlay | `overlay/ibex/wrappers/ibex.sv` SHA-256 `795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021`; equals saved overlay hash, but was not elaborated here |
| Source checkout state | No tracked changes; pre-existing untracked `obj_dir/` was ignored and not used |

The selected list is `selected_compile_sources` (65 ordered files) in `docs/cfg02-wrapper-ibex-main-actual-job.json`, including the seven previously discovered files. Its saved preprocessing list is 58 authored base files; the separate eight-file simulation list is not this observation's input. The legacy baseline's ibex case identifies `ibex_top`, the same config hash, and `two_memory=true`. That setting is a legacy configuration value, not evidence of physical backing storage.

## Bounded tool observation

Verilator version: `Verilator 5.054 2026-11-01 rev v5.054`. Exactly one elaboration attempt was run, with return code **0**, zero stdout/stderr bytes, and a JSON netlist. No build or simulation was run. The command shape, with `S=/home/gabcro/Code/Processor_CI/RV-Bench/cores/ibex` and `T=/tmp/ibex-topology-json-okufzd3e`, was:

```text
verilator --json-only --json-only-output T/netlist.json --json-only-meta-output T/meta.json --top-module ibex_top \
  --no-assert --timing --bbox-unsup -Wno-fatal \
  -DSIMULATION -DSYNTHESIS -DSYNTH -DEN_EXCEPT -DEN_RVZICSR \
  -Wall -Wno-PROCASSWIRE -Wno-UNOPTFLAT -Wno-IMPLICIT -Wno-TIMESCALEMOD -Wno-UNUSED -Wno-EOFNEWLINE \
  -Wno-DECLFILENAME -Wno-DEFOVERRIDE -Wno-PINCONNECTEMPTY -Wno-PINMISSING -Wno-WIDTHEXPAND \
  -Wno-IMPLICITSTATIC -Wno-MODDUP -Wno-style -Wno-BLKANDNBLK -Wno-SYMRSVDWORD -Wno-STMTDLY -Wno-SELRANGE \
  --quiet -DPIPELINED_WISHBONE \
  [each of the 65 selected_compile_sources, in JSON order, prefixed by S/] \
  -IS/rtl -IS/vendor/lowrisc_ip/ip/prim_generic/rtl -IS/vendor/lowrisc_ip/ip/prim/rtl \
  -IS/vendor/lowrisc_ip/ip/prim_xilinx/rtl -IS/vendor/lowrisc_ip/dv/sv/dv_utils -IS
```

`T` and `S` above are notation for literal absolute paths, not shell variables in the executed argv. The literal argv is saved ephemerally as `T/argv.json`. The flags and include paths were taken from the saved final job; `--cc`, `--exe`, `--build`, harness sources and output paths were excluded because this is JSON-only observation. `-DPIPELINED_WISHBONE` is a saved harness compile flag; it does not establish a Wishbone protocol on `ibex_top`.

The JSON has one `MODULE` named `ibex_top` among 38 `modulesp` entries (29 are `MODULE` entries). It exposes primary I/O variables and resolved `BASICDTYPE logic` ranges for the following ports. A missing range means width 1. Direction is relative to `ibex_top`.

| Group | Tool-observed primary ports (direction, resolved width in bits) |
| --- | --- |
| Clock/reset | `clk_i` (input, 1); `rst_ni` (input, 1) |
| Instruction request/response | `instr_req_o` (output, 1); `instr_gnt_i` (input, 1); `instr_rvalid_i` (input, 1); `instr_addr_o` (output, 32); `instr_rdata_i` (input, 32); `instr_rdata_intg_i` (input, 7); `instr_err_i` (input, 1) |
| Data request/response | `data_req_o` (output, 1); `data_gnt_i` (input, 1); `data_rvalid_i` (input, 1); `data_we_o` (output, 1); `data_be_o` (output, 4); `data_addr_o` (output, 32); `data_wdata_o` (output, 32); `data_wdata_intg_o` (output, 7); `data_rdata_i` (input, 32); `data_rdata_intg_i` (input, 7); `data_err_i` (input, 1) |

Other top ports exist, including structured RAM configuration and crash dump types; this table is deliberately limited to clock/reset and instruction/data external groups. The JSON netlist and metadata live only under disposable `/tmp/ibex-topology-json-okufzd3e/`: netlist SHA-256 `c5183c89cd06b2b5d6a64e897941caca72fa379d8f2662b25bc6b8012c32bbcf`, metadata SHA-256 `d4ca7c882f88198cdcfa946e41eceb9de05f270223c65fec79f220b467d7d9da`. The report saves the command shape, pins, return code, top identity, and relevant observed port tuples; the full netlist and argv are **not** copied into the repository and may disappear.

## Interpretation and limits

Manual `ibex_top.sv` cross-check: lines 60–61 declare the clock and active-low reset; lines 73–93 label separate instruction and data memory interfaces and declare the ports above. Lines 345–366 pass these external signals into `ibex_core`; lines 294–303 and 777–785 show the external 32-bit data and 7-bit integrity lanes. These are source interpretations, separate from the JSON direction/width evidence.

**Separate instruction and data ROLE groups are observable** from the named top ports and corroborating source labels. Their native request/grant/response-valid shape (`req`, `gnt`, `rvalid`, returned data/error) is a native/custom interface. A **Wishbone-classic handshake is not supported** by this top-port evidence: no classic `cyc`/`stb`/`ack` group appears, and `gnt` plus later `rvalid` requires protocol-specific timing. The legacy `two_memory=true` setting and the saved `PIPELINED_WISHBONE` harness define do not change that classification. **Physical backing storage: UNKNOWN**, including whether the two role groups ultimately share memory.

Remaining uncertainties: cycle-level acceptance and response timing, outstanding-request limits, integrity and error handling, reset behavior at the boundary, parameter-specific changes, complete typed handling of non-bus/structured ports, any required native-to-Wishbone adapter, and physical memory organization. The current `core/verilator_port_evidence.py` requires caller-selected `wishbone-classic` and per-port roles and supports only scalar/packed logic or bit; feeding this top into that path would not by itself produce a complete truthful `InterfaceSpec`. `core/interface_topology.py` classifies assigned roles only and explicitly leaves physical storage unknown.

Minimal next step: author an explicit native ibex request/grant/response port-role and timing specification against the pinned source, then validate a candidate adapter/typed connection plan in isolated output with protocol-directed checks. This observation proves neither CFG-02 executable equality nor directed runtime, production migration, pinned wrapper correctness, or M2 closure.
