# WRAP-02 neutral production validation checkpoint

The public `main.py --validate` command now accepts an opt-in neutral job for an **existing** wrapper:

```text
python main.py --validate --neutral-validation -p chip \
  --wrapper-path wrapper.sv --processor-path SOURCE_ROOT \
  --neutral-core-config chip.json \
  [--neutral-execution-defaults defaults.json]
```

The source root must be a Git checkout at the config's `source_revision`. The shared `core-config/v1` resolver selects the validation-stage RTL, simulation-stage source deltas, includes, VHDL source libraries, frontend flags/defines and reviewed execution policy. The neutral route requires `backend`, positive `timeout_seconds` and `program_image`; it accepts positive `simulation_cycles`, boolean `second_memory` with `data_program_image`, `simulation_mode`, `vhdl_standard` and `vhdl_work_library`. A program image can be a source-relative or absolute path, or a portable `{"root":"wrapper","path":"internal/memory.hex"}` record restricted to the Wrapper repository. Unsupported policy keys and conflicting flat command arguments fail before HDL work. Resolver defaults, reviewed core exceptions and selected-frontend settings retain shared precedence; overlapping common/frontend settings fail closed.

The existing model-free validator receives these resolved arguments. The opt-in JSON result adds `neutral_job` with the effective-job and source-list digests, checkout revision, source/config/defaults/wrapper/program/include and Wrapper implementation byte pins, frontend binary/version, and the exact executed subprocess argv, cwd, timeout, return code and HDL input bytes. The CLI rechecks those input bytes and checkout revision after validation. Legacy `--validate` and generation commands retain their prior argument and result shapes.

Focused validation at this checkpoint: one real synthetic Verilator signature job; one real synthetic GHDL signature job in `work`; one real synthetic GHDL source-library job importing a source into `neorv32` while the wrapper/harness remains in `work`; public-route mutation/conflict checks; and the directly affected neutral, typed VHDL and legacy digest tests. The focused command passed with 30 tests and 18 subtests. An unchanged legacy SV CLI signature run and the existing VHDL positive/negative CLI pair also passed. These are signature smoke and command-path checks, not processor or bus qualification.

The [pinned neutral NEORV32 config](../tests/fixtures/wrap02_neorv32_neutral/neorv32.json) (SHA-256 `24f06460eaf7af4569c30dc49aa0adfa5ac7c820eb1155276f179677f15169d6`) uses the same 20 ordered source paths at checkout `352535060d629fe2d268020e85b7959b83774581`, the accepted existing wrapper SHA `64493e39…`, and a portable reference to the bundled program image. One public neutral GHDL job passed as signature smoke. Its [raw result](wrap02-neorv32-neutral-executed-2026-12-14.json) (SHA-256 `e2daadd6b4c9c44353fd97b50541898515ff28a0f221faeca73163239db5c12b`) records four successful executed stages, 20 source-byte hashes, the wrapper and rendered harness inputs, library split and selected policy.

After normalizing only the private build root, copied Wrapper root and GHDL executable spelling, all four executed argv lists match the earlier [selected NEORV32 job](p4c-neorv32-selected-effective-job-2026-12-12.json). The 20 CPU source hashes, wrapper hash and verification testbench hash also match. Current `internal/memory.vhd` and rendered `verification_top.vhd` hashes differ from that older selected run; the memory source has since gained default-off strict address, latency and byte-mask options. The pure saved-receipt comparison pins this exact two-input drift. This is comparison to a **previous executed selected job**, not to the frozen five-case historical API capture, which executed no final job.

WRAP-02 and CFG-02 stay Open. This route validates an existing wrapper; production generation still consumes flat config. The real NEORV32 job is signature smoke and does not establish response-aware parity or historical frozen final-job equality. Ibex neutral final-job migration and the shared consumer switch remain unqualified. This checkpoint does not change the frozen checklist, gate IDs or approved eight-route P4 support set.
