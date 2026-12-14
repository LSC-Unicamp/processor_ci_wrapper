# P4-C new prepared SV/VHDL final jobs and VHDL response pair

Foundation `7209868`. This is one new selected AHB-Lite Single public
`main.build_wrapper(..., selected_adapter_validate=True)` job per language,
followed during the **same VHDL staged candidate's** public generation by an
independent response pair. The versioned [executed receipt and two final-job
manifests](p4c-ahb-prepared-final-jobs-2026-12-14.json), SHA-256
`0a4de35e83b592935c8e6a27870a35daceed361b2b3f786dbb23568a71f7b619`,
save exact normalized argv/cwd, return codes, ordered compile inputs and
libraries, tool versions/binary hashes, config/source/adapter/wrapper/bench
digests, selected connections and adapter generics. No memory image is used:
the declared Single port is driven by the pinned independent sink. The
new selected AHB fixture is absent from the frozen five-case API capture;
that capture executed no prepared final job. Historical final-job equality
is explicitly unavailable.

The public builds used the exact `ahb32-nonseq-single-okay-v1` profile,
one source each, 11 checked identity bus connections, and the generated
`HOLD_SINGLE_REQUEST`, `REQUIRE_VALID_HTRANS` and
`SINGLE_ONLY_RUNTIME_GUARD` adapter generics set to true. The saved
promoted wrapper copies are [SV](../tests/fixtures/p4c_ahb_prepared_wrapper.sv)
SHA `97659c10…` and [VHDL](../tests/fixtures/p4c_ahb_prepared_wrapper.vhd)
SHA `7463735b…`. The VHDL wrapper's `u_processor` associations visibly
bind `HRDATA`, `HREADY` and `HRESP` to the selected adapter response signals.
The SV public Verilator build/runtime returned `[0, 0]`; the VHDL public
GHDL analysis/elaboration/runtime returned `[0, 0, 0]`. Their fixed family
validators reported `AHB_PUBLIC_SV_SINGLE_PASS samples=3 ack=1 completed=1`
and `AHB_PUBLIC_VHDL_SINGLE_PASS samples=3 ack=1`, respectively. These
are bounded synthetic core responses, not ISA tests.

While the public VHDL candidate was staged and before promotion, the script
compiled the *same candidate bytes*, selected source and adapter with the
new [independent response bench](../tests/fixtures/p4c_ahb_selected_response_tb.vhd)
once, then ran that one GHDL work library twice. The only runtime argv
difference was `-gCORRUPT=false` versus `-gCORRUPT=true`. All four compile
input SHA-256 values were equal before and after both runs; canonical
source/config/adapter hashes were equal before and after public generation,
and the promoted wrapper digest equaled the staged candidate digest. Both
variants sampled one held read request at address `0x1040` over three
falling edges (20, 30 and 40 ns), with no write and stable address/control.
The bench's `P4C_ACCEPT` text labels these **samples**, not three distinct
accepted transactions. It offered one ACK with one response at 40 ns.

| Runtime | Offered response | Independent event oracle | Core and process result |
| --- | --- | --- | --- |
| `CORRUPT=false` | `A5C31D72` | One expected read response, same three held-request samples | Core completion report at 55 ns; bench positive marker; return 0 |
| `CORRUPT=true` | `A5C31D73` | First mismatch: response event 0, `value`, expected `A5C31D72`, observed `A5C31D73` | Core assertion `AHB read response mismatch` at 55 ns; return 1 |

The pair checks the selected response path and a controlled bad data value
with one identical compiled final harness. Its verdict is independent of the
production family validator's fixed positive marker. The public validator
itself was not changed to issue a directed negative report. A nonzero-burst
source warning in GHDL (`to_unsigned(16, 3)` truncation) is outside this
NONSEQ SINGLE schedule; it does not affect this observed read result or
qualify burst behavior.

## Frozen comparison and gate boundary

The frozen API baseline's Ibex SV and F03x/T02x/NEORV32 VHDL inputs have
different core tops, configs, source sets, wrapper selection and HDL flag
profiles from this new synthetic AHB Single job. There is no same-config
frozen AHB row to compare token by token. The earlier [F03x effective-job
manifest](p4c-f03x-effective-job-manifest-2026-12-14.json) preserves its
own exact captured-argv comparison; this new job does not turn that
captured history into an executed result. The new AHB pair demonstrates
VHDL selected library, adapter generics and checked response connections
with one positive/negative final-harness schedule. It does not qualify
F03x's pinned overlay, NEORV32's record/library/generic drift, T02x's
timeout, or a general VHDL memory-response range. P4-C remains **Open**
across the unchanged frozen clauses; CFG-02 equality/publication remains
separate.

The next finite gate question is whether the declared support decision
accepts this AHB pair as its representative VHDL response profile. If it
does, criterion 2 gains an exact selected supported route, but criterion 1
still needs a same-core/config frozen comparison where possible and
classified unavailable cases elsewhere; criterion 3 needs a complete
effective-input/tool-read identity across the accepted final-job set.
If the named legacy F03x/T02x/NEORV32 jobs remain in the P4-C supported
set, their prepared final response comparisons remain missing and the
gate cannot close on this AHB fixture alone.

Reproduce the bounded HDL job only in an isolated root with the shared
Wrapper HDL slot free:

```sh
python scripts/p4c_ahb_prepared_final_jobs.py \
  --scratch-root /tmp/p4c-ahb-prepared-final-new \
  --output /tmp/p4c-ahb-prepared-final-new.json
```

The script requires 12 GiB `MemAvailable`, 4 GiB free `/tmp`, pinned source
digests, separate SV/VHDL roots and Verilator `-j 1`. Source-only receipt
replay is `python -m pytest -q tests/test_p4c_ahb_prepared_final_jobs.py`.
