# Selected AHB Single rendered binding receipt

At Wrapper foundation `010a90c`, the true-only
`ahb32-nonseq-single-okay-v1` public route already admits a fresh 13-port
tool-observed top and an exact core source/mapping shape. That admission did
not inspect the generated adapter instance: a width-compatible swap between
its `HADDR` and `HWDATA` nets would leave the core mapping valid.

The selected SV/VHDL path now reads the generated candidate before staged
validation or promotion and requires exact associations for all 13 Processor
ports, all 22 adapter ports, and the four selected adapter width/hold/valid
parameters. The checks include one-bit clock and active-low reset edges, the
three slave feedback edges (`HRDATA`, `HREADY`, `HRESP`), all eight Wishbone
edges, `HLOCK` to `HMASTLOCK`, and the existing `HREADY`/`HREADYOUT` shared
net. Duplicate, missing, extra, malformed, or changed associations reject.
The receipt records the candidate SHA-256 and both edge lists. Omitted/false
selection does not enter the receipt hook and retains its legacy render path.

Risk was medium because this tightens one selected render path. The initial
pure test run failed in its adversarial harness: a whole-file substitution
matched both Processor and adapter associations. The harness was narrowed to
the adapter instance. The final focused run passed four parameterized pure
cases: exact SV/VHDL candidates pass; same-width HADDR/HWDATA adapter swaps
reject before the mocked validator; omitted SV/VHDL selections bypass the
hook. HDL observation is mocked only in these pure controls. No simulator,
HDL compiler, model, or broad suite was run for this source-only change.

This receipt checks generated text for the finite selected AHB Single shape.
It does not prove AHB timing, electrical behavior, burst support, arbitrary
source expressions, or other adapter profiles. Frozen P2-B and parent M2
remain Open; no frozen checklist or ledger criterion changed.
