# Selected NEORV32 generic value observation

This is one disposable GHDL observation of the selected public generated
NEORV32 VHDL profile. Original config SHA-256
`9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba`,
generated wrapper SHA-256
`64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c`,
GHDL SHA-256
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`,
and all 20 original source hashes matched the accepted profile. The core
checkout HEAD was `352535060d629fe2d268020e85b7959b83774581`.

The [one-shot probe](../scripts/p2a_neorv32_selected_generic_probe.py) copied
those sources to `/tmp/p2a-neorv32-selected-value-observation-20261214` and
inserted a concurrent report-only process into the copied CPU architecture.
Its [exact diff](../tests/fixtures/p2a_neorv32_selected_generic_observer.diff)
has SHA-256 `e1a944550ac384f0d117daa44946e377ce7212ec239e16725890d51202858909`;
the disposable CPU SHA-256 is
`c9f3972614633789625d9f8bb42a67f07bd1ed9864b4342f5d56c8691a4d138d`.
The process references each generic **inside** `neorv32_cpu_rtl`, emits its
VHDL `instance_name`, and adds no signal driver. The run stops at 0 ns.

The single source analysis, wrapper analysis, top elaboration, and 0 ns run
each exited 0. Before launch, `MemAvailable` was 16,392,612 KiB and `/tmp`
free space was 10,407,268,352 bytes, above the 12 GiB/4 GiB thresholds.
The run's peak process RSS was 23,300 KiB and final scratch size 575,415
bytes. Exact argv, timings, individual output hashes and resource records are
in the [saved receipt](../tests/fixtures/p2a_neorv32_selected_generic_receipt.json)
(SHA-256 `8916f38b47f47b85c8628976724a5d3a231b640f79986268023ab0b1803c852b`).
The [raw GHDL stdout](../tests/fixtures/p2a_neorv32_selected_generic_run.stdout)
has SHA-256 `43729be758d00f9e938cb33d5e4e814f81b37c6ddedcac861ad609d1390947d6`;
stderr was empty.

GHDL emitted exactly one path,
`:processorci_top(rtl):u_processor@neorv32_cpu(neorv32_cpu_rtl):`,
on 47 ordered reports. The 36 Boolean, seven natural and four 32-bit vector
values all matched the selected authored map after typed parsing. This is
tool output of the selected CPU instance's resolved generic references, not
merely source text or a successful elaboration exit. The copied architecture
adds observation reports, so this is a test-only value receipt; the production
wrapper and core were not edited. It does not prove transaction behavior,
physical RAM count, arbitrary source revisions, or P2-A global closure.

The one pure replay test passed and rejects a changed instance path or a
missing report. Python syntax and the scoped code/document/JSON staged diff
check passed. Full `git show 1e069b6 --check` reports trailing whitespace in
the immutable raw observer diff and GHDL stdout; those exact bytes and their
hashes were preserved. No second GHDL setup or simulation was run.
