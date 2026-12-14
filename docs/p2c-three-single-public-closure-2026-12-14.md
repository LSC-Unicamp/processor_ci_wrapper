# P2-C validated public Single profiles — 2026-12-14

The later [declared-route review](p2-current-tip-route-closure-2026-12-14.md)
closes parent Phase 2 for the eight exact certified profiles. The open-parent
wording below records the status when this P2-C decision was made.

**Decision:** the unchanged P2-C acceptance clauses are met for the exact
source-pinned AHB-Lite Single, AXI4-Lite Single and simple AXI4 Single public
fixtures in both SV and VHDL. These six selections join the earlier PicoRV32
and VexRiscv finite P2-C profiles. This is a selected-profile decision, not
an arbitrary-core or global public-route guarantee. The frozen checklist,
criteria, gate IDs and denominator are unchanged.

| Family | Public selected profile and executable verdict | Two-job candidate SHA-256 |
| --- | --- | --- |
| AHB-Lite Single | Exact `ahb32-nonseq-single-okay-v1`, one source, real selected-top observation and normal preprocessing, generated binding receipts, delayed independent read ACK and checked response. [Direct validator](p2c-ahb-single-validated-2026-12-14.md); [public repeat](p2c-ahb-single-public-promotion-2026-12-14.md). | SV `878c866806589e6657a141f86b1266c152d1855bc588f6cc3aab86143932f77d`; VHDL `4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546`. |
| AXI4-Lite Single | Exact `lite32-serial-okay-cancel-v1`, strict selected binding, one source, real observation and preprocessing, delayed write then read with checked payload and held responses. [Direct validator](p2c-axi4lite-single-validated-2026-12-14.md); [public repeat](p2c-axi4lite-single-public-promotion-2026-12-14.md). | SV `7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c`; VHDL `68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193`. |
| Simple AXI4 Single | Exact `simple32-id4-onebeat-okay-v1`, strict selected binding, one source, real observation and preprocessing, two independent delayed write/read requests and ACKs with response checks. [Direct validator](p2c-simple-axi4-single-validated-2026-12-14.md); [public repeat](p2c-simple-axi4-single-public-promotion-2026-12-14.md). | SV `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`; VHDL `21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83`. |

## Unchanged P2-C clauses

1. **Ordered authored selection and discovered closure stay separate; source
   and config bytes stay unchanged.** Each public test uses one regular
   selected source file, explicit authored interface and connections, the
   repository's actual source observation/preprocessing and a private
   candidate root. Each production validator requires the source bytes to
   match its pinned fixture. Source and config hashes are checked by the
   public promotion path. The accepted fixtures have no consumed include
   closure beyond the selected file.
2. **Input digests and candidate output are verified before promotion.**
   Each validator pins the actual selected source, generated candidate,
   independent bench, adapter and tool inputs; executes the staged wrapper;
   and requires its bounded response-aware verdict before return. The public
   path hashes the candidate before and after validation and rechecks
   canonical inputs, resolved validation sources and candidate digest before
   `os.replace`. A one-byte selected-source mutation in each language
   rejected and left the previous wrapper byte-identical with no staging
   residue. The direct validator checkpoints retain exact argv and resource
   measurements; successful public staging logs are transient.
3. **Pinned known-good fixtures regenerate and validate reproducibly.** For
   each of the six selections, two serial public jobs ran in independent
   output roots with the same selected source/config, the same candidate
   SHA-256 in the table and a passing executable verdict. The focused public
   commands passed 2/2 language cases for AHB, 2/2 for AXI4-Lite and 2/2
   for simple AXI4. No model call or substituted validator was used in these
   public repeats.

The default generation and `--validate` commands retain their prior
behavior. `--selected-adapter-validate` is default-off and selects exactly
one admitted named Single profile; other selections reject before staging.
This finite result does not qualify arbitrary Processor implementations,
Dual AXI roles, complete AXI4 bursts/LAST, wider masks, error/reset
conditions or P4-A stateful behavior. Parent Wrapper Phase 2 remains open
until its full declared support set is reviewed against P2-A/B/C; the
accepted Single routes no longer have this P2-C gap.
