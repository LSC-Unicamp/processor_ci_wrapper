# Direct T02x authored patch resolution — 2026-12-12

Foundation `93df95a`. `main._resolve_patch_path` now searches an RV-Bench-root overlay as a final fallback only for a relative `overlay/_repos/...` patch when the config directory has the `config/cores` shape. Existing absolute paths and the previous three relative lookup positions retain their priority. Relative `..` components are rejected, and a root-overlay symlink escaping the RV-Bench overlay is rejected. Missing patches still fail before staging. Patch application and restoration were not changed.

The previous [migration checkpoint](p2b-t02x-selected-config-migration-2026-12-12.md) recorded the direct command's first failure at `Configured patch not found`. The focused regression now expects that authored path to resolve to the exact RV-Bench overlay patch. A synthetic bench-shaped public generation uses the selected config without rewriting its `patch`, emits the accepted wrapper SHA, and checks missing, traversal, and symlink escape negatives. The selected RV-Bench development config at isolated commit `9c951bd` has SHA-256 `e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843`; its authored patch has SHA-256 `f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad`.

One direct public command was run in this isolated Wrapper worktree after a preflight of 23,960,064 KiB MemAvailable and 15,560,996 KiB free `/tmp` space:

```text
python main.py -c /tmp/rvbench-t02x-selected-config/config/cores -p T02x -P /home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x -o /tmp/t02x-direct-selected-fix-001/output --ghdl-omit-verilator-latches --ghdl-pipelined-wishbone-generic --expected-wrapper-sha256 66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906
```

It exited zero. The private GHDL launcher recorded these exact forwarded argv, each successful:

```text
ghdl -i --std=08 --work=work --workdir=/tmp/wrapper-t02x-patch-resolution/build -P/tmp/wrapper-t02x-patch-resolution/build /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/PKG_RiscV_Klessydra_thread_parameters.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/PKG_RiscV_Klessydra.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/STR-Klessydra_top.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/RTL-Processing_Pipeline.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/RTL-Program_Counter_unit.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/RTL-CSR_Unit.vhd /var/tmp/wrapper-source-_37h5i5_/source/klessydra-t0-2th/RTL-Debug_Unit.vhd /tmp/t02x-direct-selected-fix-001/.wrapper-candidate-c_9se1jh/T02x.vhd /tmp/wrapper-t02x-patch-resolution/internal/memory.vhd /tmp/wrapper-t02x-patch-resolution/build/verification_top.vhd /tmp/wrapper-t02x-patch-resolution/build/verification_tb.vhd
ghdl -m --std=08 --work=work --workdir=/tmp/wrapper-t02x-patch-resolution/build -P/tmp/wrapper-t02x-patch-resolution/build verification_tb
ghdl -r --std=08 --work=work --workdir=/tmp/wrapper-t02x-patch-resolution/build -P/tmp/wrapper-t02x-patch-resolution/build verification_tb --vcd=/tmp/wrapper-t02x-patch-resolution/build/build/top.vcd
```

The generated wrapper SHA-256 was `66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906`. The VCD SHA-256 was `9fda872a7c47422aab3a713b402df84a41d97115862e19da1a04749777f91ee8`. Pure replay of the accepted first-edge oracle over this new trace returned `first_failure=None`: instruction ACK and `0x00500593` at 25 ns; data-write ACK, address `0x3c`, and data `5` at 155 ns. The original core pipeline SHA-256 remained `16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133` after the command, confirming patch restoration. Outer peak RSS was 44,008 KiB and wall time 0.42 s. Scratch under the private worktree build plus output/log root was 58,650 bytes. The selected edition remains a development config with an unrevised sealed RV-Bench identity; P2-B and broader T02x validation remain open.
