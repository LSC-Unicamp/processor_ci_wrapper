# Selected simple AXI4 Single top observation

Foundation: Wrapper `afa9a55`. This adds a finite pre-render admission only
when the authored public interface selects AXI Single with
`accepted_handshake_opt_in=true` and the existing exact
`axi4_capability_profile=simple32-id4-onebeat-okay-v1`. The omitted/false and
Dual routes keep their prior behavior. No frozen checklist or ledger changes.

The selected source must be one regular, unprepared SV or VHDL file with no
extra compile flags, include directories, parameter or generic overrides.
The SV route rejects a source `` `include`` directive. The public route asks
Verilator or GHDL for an unclassified selected top before rendering. The new
finite detector independently checks its current source hash and tool command,
then requires exactly 23 ports: the complete 21 `AXI_*` core-master pins with
32-bit address/data and four-bit IDs, plus one-bit input `clk_i` and `rst_ni`.
Names, directions, widths and extra ports must match exactly. It reports
`simple-axi4/simple32-id4-onebeat-okay-v1`, separate from the AXI4-Lite
detector, and records one unified CPU bus role with `physical_storage='unknown'`.
VHDL names are case insensitive. `two_memory=true` conflicts with this Single
role and is rejected. This observation does not prove backing RAM count or
runtime handshakes.

## Bounded evidence

Two pure controls passed: prepared source rejects before any tool call, and
a stale source pin rejects an otherwise exact synthetic port record. The
only selected public observations were serial, each in a separate temporary
root, with one focused pytest node and no simulator run:

| Selected pytest node suffix | Result | Outer elapsed | Peak RSS | Root bytes |
| --- | --- | ---: | ---: | ---: |
| `test_public_selected_single_observes_before_render[False]` | 1 passed in 0.15 s | 0.40 s | 47,788 KiB | 11,418 |
| `test_public_selected_single_observes_before_render[True]` | 1 passed in 0.25 s | 0.44 s | 64,664 KiB | 12,794 |

Both nodes reside in `tests/test_p2a_simple_axi4_selected_observation.py` and
were invoked as `python -m pytest -q <node>` under GNU Time with format
`elapsed_s=%e peak_rss_kib=%M`, redirected stdout/stderr/time files, and
distinct `PYTEST_ADDOPTS=--basetemp=<root>/pytest` plus `TMPDIR=<root>`.
The roots were `/tmp/p2a-simple-axi4-sv-afa9a55` and
`/tmp/p2a-simple-axi4-vhdl-afa9a55`. Before the SV run, MemAvailable was
15,275,800 KiB and `/tmp` free space was 9,847,250,944 bytes; before VHDL,
15,331,484 KiB and 9,847,205,888 bytes. Both exceed the required 12 GiB
and 4 GiB gates.

The SV selected core and emitted wrapper SHA-256 values were
`ae48c166816274609bcc39998fe4d4aa104738be68b27b938840c28ed68abee6`
and `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`.
The VHDL selected core and emitted wrapper hashes were
`938a96609df94e613c66ceacabbfc34285ee47cb90057059f45d33b0b8d44016`
and `21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83`.
The public tests mock HDL processing and the later generated-wrapper
validator, while actual Verilator/GHDL selected-top port observation runs.
The matching VHDL wrapper hash preserves its earlier selected fixture bytes.

This is source-pinned selected-interface evidence for one named public Single
profile. It is not a general AXI4 capability claim or a behavioral simulation.
P2-A and parent Phase 2 remain Open under the unchanged frozen criteria.
