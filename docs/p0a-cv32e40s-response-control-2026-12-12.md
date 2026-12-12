# CV32E40S store-response control E

This is a bounded passive-RVFI control for the frozen P0-A/P1-C CV32E40S ACT I-addi signature case. The complete machine-readable evidence is `p0a-cv32e40s-response-control-checkpoint.json.gz` (SHA-256 `9fc258c907c136f9e2b7aceb5ce752f760e73cd3ebea24b4f9e9498f2d55caef`). The new script reconstructs historical wrapper A, changes only line 199 from `data_mem_cyc && !data_mem_we && _data_mem_ack` to `data_mem_cyc && _data_mem_ack`, and independently proves that the resulting E bytes exactly equal historical wrapper B (SHA-256 `a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82`). No production wrapper or pinned overlay was edited.

The run reused the pinned selected core files and includes, passive RVFI top (`2ea44632c79cfa7125478369332aedc22834c2fd22be66b3e061d7b70746e051`), post-write C++ monitor (`1b3a1afb82456fb33540429d5212b5b75ba094206eaf28b15ad8aec1c7cfece2`), and ACT image (`fad50ce401746303b90b24753f66530ad67d75e0417ae1911ddfee97eaa474fa`). The script pins the accepted A/B/C and D evidence hashes and saved source pins. One serial Verilator compile and one runtime completed with 120-second caps, in 16.239 and 0.836 seconds. The resource gate saw 24,209,072 KiB available memory and 15,992,213,504 bytes free in `/tmp`; cumulative child peak RSS was 346,712 KiB and scratch size was 183,020,862 bytes. Exact argv and output hashes are in the report. The two pure evidence tests passed; syntax and diff checks passed.

| Variant | Ordered RVFI retirements | Accepted bus events | Terminal-bound tohost word | Completed architectural final state |
| --- | ---: | ---: | --- | --- |
| A | 28 | 1 | `00000000` | No |
| B | 2,545 | 765 | `00000000` | No |
| E | 2,545 | 765 | `00000000` | No |
| D | 2,982 | 879 | `00000001` | Yes |
| C, post-write | 2,982 | 879 | `00000001` | Yes |

E's ordered RVFI events, retired memory writes, accepted bus events, register effects, and terminal-bound GPR/tohost snapshot exactly match B's saved run. A's 28 retirements and one accepted bus event form an exact E prefix. A first lacks reference retirement order 29 at PC `0x00041104`, a store; E reaches it after the one-line store-response correction. E and B first lack C/D retirement order 2546 at PC `0x000034fc`, `fence.i`. The saved D control, which changed only B's fence ACK line, has the same captured retirement, bus, register, and completed tohost state as C.

E is byte-identical to B, so its new execution checks reproducibility and the common post-write monitor; it does not provide an independent second implementation or prove broader causality. A/B/E stopped at the finite runtime bound without a completed architectural final state. Their zero tohost words are terminal-bound snapshots, not completed wrong signatures. The first blocked retirements localize the two defects in this pinned source/image/harness profile; they do not qualify other workloads, all architectural state, or general wrapper correctness. P0-A and P1-C remain Open.
