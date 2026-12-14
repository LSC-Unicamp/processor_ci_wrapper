# Selected public AHB Single one-store requalification — 2026-12-14

Base: Wrapper `9760eca`. The two existing public route types remain SV and
VHDL AHB Single under the exact `ahb32-nonseq-single-okay-v1` profile. No
adapter, renderer, selection, omitted/default output, frozen checklist or
gate ID changed. This checkpoint replaces only the source-pinned staged
fixture program and its independent sink oracle.

## Oracle and identities

Each selected core issues a byte write at AHB `0x1041`, waits for its
response, then issues a read at the **same AHB address**. Both requests
must appear at WB address `0x1040` with lane mask `0x2`. The write holds
WB data `0x0000AA00` for three sink samples. The sink starts with exactly
one word, `0x11223344`, and updates only bits 15:8 from the write data
on the qualified write ACK. The read is delayed for two sink samples,
gets its data from that stored word, and must return `0x1122AA44` with
AHB OKAY. The sink rejects an early read, unstable held fields, extra
requests or ACKs, wrong address/mask/data, or a wrong final stored word.
The core checks its own write response and readback; the VHDL validator
also requires the core completion marker. Thus the sink's read response
cannot establish memory state independently of the committed write.

| Language | Selected core SHA-256 before → after | Bench SHA-256 before → after | Generated wrapper SHA-256 |
| --- | --- | --- | --- |
| SV | `ec6fb8957282c5b27a42a0827173398f6043ef32861833e2deb3467090b29d33` → `6fee3f159d8618f7dc0e1b8941ea5a7229a31c8f448f44ff5db18d33009f42f9` | `486a5f895dd35eeeb6b7cc11542b340b1f8d16690f71f6101da9268d8c7ad8a0` → `8a520176d7af11b461756b43dc571e27e440a70ab8b2fa997b4c708c41e0467e` | unchanged `97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb` |
| VHDL | `5e4ec8234edb1cd2eb46644ed509bbcaf209705847b30672766acc70e8a83c3f` → `51001520c3e394aeba2eb407f0ee8dd64c3a50ef139840aa30109462aea4d926` | `1b4f939caa993115fb572e56ce5f5ce1dfb5c071cfd191ba7e68bee82faba9c8` → `2bdabad262e0c8e9d981c15ffa4b9dd2bd260eaea0f726851066ac7ae5984b18` | unchanged `7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449` |

The unchanged adapter SHA-256 pins are SV
`a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561`
and VHDL
`7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba`.
Both serial public promotions per language yielded the wrapper hash in
the table. A later one-byte selected-source drift rejected before
validation, preserved the first known-good wrapper byte-for-byte, and
left no candidate staging directory. The public run exercised actual
selected-top observation and rendered binding; the test now checks the
exact source pin and resulting Processor/adapter edge receipt explicitly.
Its existing config and exact profile ID were unchanged.

## Focused execution

Preflight immediately before the feature pair measured 15,229,224 KiB
`MemAvailable` and 5,591,384,064 bytes free in `/tmp`; before the P2-C
repeat it measured 15,429,620 KiB and 5,590,028,288 bytes. Both exceed
the 12 GiB and 4 GiB thresholds. Isolated roots under
`/tmp/wrapper-p4a-ahb-store-readback-{feature,p2c}`, `MAKEFLAGS=-j1`,
Verilator `-j 1`, and 300-second outer timeouts were used. No full suite
ran.

| Check | Exact focused command after `TMPDIR`, `MAKEFLAGS=-j1`, `OMP_NUM_THREADS=1` | Outcome |
| --- | --- | --- |
| Public generated feature | `python -m pytest -q -s tests/test_p2c_ahb_single_validated.py::test_staged_selected_ahb_store_readback --basetemp=/tmp/wrapper-p4a-ahb-store-readback-feature/pytest` | 2 passed in 5.33 s; outer 5.62 s, 399,240 KiB peak RSS |
| Public two-promotion P2-C repeat | `python -m pytest -q -s tests/test_p2c_ahb_single_public_promotion.py --basetemp=/tmp/wrapper-p4a-ahb-store-readback-p2c/pytest` | 2 passed in 10.89 s; outer 11.17 s, 401,812 KiB peak RSS |
| Pure P2-A/B and source/bench pin controls | `PYTHONPATH=tests:. python -m pytest -q tests/test_p2a_public_ahb_observation.py tests/test_p2b_ahb_rendered_binding.py tests/test_p2c_ahb_single_validated.py::test_staged_ahb_rejects_replaced_memory_sink_before_launch tests/test_p2c_ahb_single_validated.py::test_staged_ahb_rejects_wrong_selected_source_without_launch --basetemp=/tmp/p4a-ahb-pure` | 9 passed in 0.17 s; the new sink replacement control fails before launch |

The SV feature used one Verilator compile (`5.00 s`, 399,240 KiB peak
process RSS) and one run (`<0.01 s`, 4,128 KiB); it emitted
`AHB_PUBLIC_SV_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1`
at 154 ns and retained 876,484 scratch bytes. The VHDL feature used one
GHDL analysis/elaboration/run (`<0.01/0.01/0.03 s`, peak
7,336/8,852/12,028 KiB); its core completion was observed at 95 ns,
the matching `AHB_PUBLIC_VHDL_SINGLE_PASS` at 162 ns, and scratch was
4,832 bytes. All commands returned zero. The existing adapter emits
the known `INCR16` width-truncation warning during GHDL; selected
nonzero burst requests are rejected by the runtime guard. Python
syntax and `git diff --check` passed.

## Scope and downstream receipt

This adds a finite masked write and causally linked same-address read to
the P2-certified AHB Single public program. Existing generated
size/alignment rejection and reset/held-request fixtures remain separate
companion evidence; their source inputs were untouched and their broader
schedule ranges are not established here. P4-A/B remain open beyond this
program, including other masks, addresses, waits and reset interleavings.

The P4-C Closed receipt was pinned to the **previous selected AHB source
and bench**. It must rerun its replacement AHB final job and refresh its
receipt before current-tip P4-C status can be retained. An unchanged
generated-wrapper digest does not make that old final-job receipt current.
