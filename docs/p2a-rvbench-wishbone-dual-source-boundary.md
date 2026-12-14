# RV-Bench Wishbone/Dual candidates for P2-A

Source-only review from Wrapper `489b4f4`. No HDL tool, simulator, or public generation was run. The frozen P2-A criteria and checklist are unchanged.

## Pinned selected inputs

| Config | Config SHA-256 | Local checkout HEAD | Selected top and source SHA-256 |
| --- | --- | --- | --- |
| `RV-Bench/config/cores/Rudi-RV32I.json` | `55165f86767486a735668e12676b1635939bbec0a41a8f223d0f523b70b18dd2` | `f3d8bedecdb28088d5455285d8c296c55826deed` | `riscv_cpu`, `src/cpu/riscv_cpu.vhd` `8faea86798158711394720fdac472b76960148ce00633c5ec2ba27ddeb544694` |
| `RV-Bench/config/cores/VexRiscv.json` | `0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6` | `2130484fe93c04edc0f17a4991108fdef9db89b3` | `VexRiscv`, `VexRiscv.v` `465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f` |

Rudi selects eleven ordered VHDL files and patch `8929bce5e3137d3ff2d923efe1810bd4445b7d71fc2cbc304c024e9bc806fa36`, which changes the program-counter reset vector. VexRiscv selects one generated Verilog file; its Scala `source_files` and `pre_script` are generator provenance, not selected HDL inputs for this review.

## CPU request origins and widths

**Rudi-RV32I:** `riscv_cpu.vhd:38-57` exposes `pc_next[31:0]` and `instr_reg[31:0]` as the instruction path, separate from one data `bus_addr[31:0]`, `bus_dout[31:0]`, `bus_din[31:0]`, `bus_write`, `bus_enable`, `bus_busy` interface. At lines 231-252 the data bus write/enable/width come from the decoder, and the address comes from the ALU or register plus load/store offset. The config maps only this data bus to legacy `core_*` Wishbone-like names; it maps no instruction Wishbone endpoint and no `data_mem_*` endpoint, despite `two_memory: true` and `Wishbone/Dual`. The instruction side requires its own fetch memory interface. This is a declared topology conflict, not proof of two Wishbone masters. `interface_sv` is `Custom/Dual`, another reason to reject a Wishbone SV inference.

**VexRiscv:** `VexRiscv.v:6-33` exposes distinct iBusWishbone and dBusWishbone groups. Each has 32-bit read/write data and four select bits, but its address is a **30-bit word address**. Both have ACK, ERR, CTI and BTE in addition to CYC/STB/WE. Source lines 3070-3081 tie `iBus_cmd_valid` and address to `IBusCachedPlugin_cache_io_mem_cmd_*`; lines 1531-1558 associate that cache with CPU fetch inputs. Lines 3188-3190 tie data-cache CPU memory valid to the memory-stage enable, and lines 3155-3162 tie dBus commands to data-memory command payloads. The final Wishbone assignments at 4371-4410 include `iBusWishbone_WE=0`, iBus request control from instruction-cache commands, and dBus write/address/data/select from data-cache commands. Thus the **request origins are source-distinct instruction and data paths**; physical RAM count remains unknown. The generated iBus may issue bursts (`CTI=010/111`), and dBus CTI also varies. The iBus write data is unknown bits because writes are disabled.

## Admission decision

VexRiscv is the more actionable Dual candidate than Aquila's 256-bit cache-line bridge: the selected CPU already emits two 32-bit-data Wishbone request groups, so it does not require a new AXI line-assembly datapath. It is **not currently admitted** by Wrapper. `main.py:802-870` admits only an unprepared, one-file, exact `Wishbone/Single` config through `typed_sv_direct`; `core/observed_protocol.py` recognizes only finite eight-port 32-bit-address Wishbone Single signatures. The normal VexRiscv config has `two_memory: true`, no authored connections, and a wider Wishbone control set. Existing 32-bit byte-address wrapper ports cannot be connected to its 30-bit word addresses by same-name wiring.

The smallest honest next implementation is a **new finite VexRiscv Dual profile**: pin this generated source and checkout, observe the complete selected top, prove both source-origin roles, map each 30-bit word address to an explicitly checked 32-bit byte address, and specify/reject CTI/BTE/ERR and cache burst cases before any adapter request. Check the generated instance and feedback wiring independently. Do not silently drop ERR, treat CTI as Classic, use read-only direction as role proof, or infer physical storage from `two_memory`. Rudi would need a separate instruction-fetch adapter and corrected topology metadata first, so it does not reduce the P2-A implementation work.
