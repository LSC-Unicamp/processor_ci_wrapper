# P2-C frozen-clause decision — 2026-12-13

**Decision: Open.** The [original Phase 2 roadmap](../processorci_wrapper_roadmap.md)
requires isolated generation with preserved source order and build profile;
M2 requires unchanged canonical config/source and reproducible known-good
generation and validation. The fixed [P2-C ledger row](active-phase0-1-2-4-freeze-ledger.md)
asks for (1) separate ordered authored selection and discovered closure with
unchanged inputs, (2) input/candidate digests before promotion, and (3) pinned
known-good wrappers that regenerate and validate reproducibly. Its P2-A/B
dependencies remain open. This review changes none of those words.

| Clause | Accepted evidence | Limit for closing P2-C |
| --- | --- | --- |
| 1. Selection, closure, unchanged inputs | The opt-in private-tree route pins every regular in-tree source and privately copies literal includes. Its [positive run](p2c-selected-source-tree-regeneration-2026-12-13.md) selected the nested header over a duplicate name and left four source pins and the config pin unchanged. | The legacy, typed direct, VHDL, and overlay routes do not share that complete private-tree contract. Nonliteral, generated, and external includes remain unsupported by it. |
| 2. Input/candidate integrity | The positive route matched its expected candidate SHA before promotion. Earlier mutation, source-path, processed-unit, and sealed-candidate controls preserve known-good output at their selected boundaries. | The final check-to-replace and validation-read timing gaps cannot support a blanket atomicity claim. Typed direct currently pins only its one SV source, and its public selection explicitly conflicts with `source_tree_integrity` (`main.py:778-899`). |
| 3. Pinned regeneration and validation | The [Ibex repeat](p2c-ibex-public-repeat-2026-12-12.md) passed two serial real Verilator jobs with equal promoted overlay bytes and normalized validator argv. The [F03x typed repeat](p2c-f03x-typed-repeat-2026-12-10.json) reproduced its overlay digest and GHDL signature smoke, with one literal worktree path difference in the compared argv. The new private-tree fixture matched a prior pure template render and passed one public model-free signature-smoke validator run. | Ibex and F03x copy selected overlays; the private-tree fixture supplies its connection instance through a mock. They do not demonstrate one current deterministic typed generation route with complete inputs, exact candidate promotion, and repeat real validation. None establishes protocol or ISA behavior. |

The smallest executable next profile is the public one-file
`typed_sv_direct` Wishbone Single route. Fail closed on any include directive
in its selected source, so that its one-file SHA pin is a complete supported
RTL input boundary; retain its existing exact config and candidate checks.
Then run two independent model-free generated-wrapper validator jobs from the
same pinned source/config/plan, compare wrapper digests and effective argv
after only private-path normalization, and record unchanged canonical input
hashes. A focused include rejection and unchanged control should preserve
known-good output. Bus runtime qualification still belongs to P2-B and P4-A.
This bounded profile can be reviewed for P2-C closure only after those results;
it does not imply support for the broader legacy and include-bearing routes.

Review pins: Wrapper `651201f`; roadmap SHA-256
`e5b4f376e6ba32086b25c4f541aaa1b3226b3fde0dc2fdaf1f29ce3aef6e17d5`;
ledger `69d5a44dafbc77629e6fd872b5d4ac8fac036312c8add893f1b5c7edc725ee1a`;
Ibex checkpoint `7fceeae0eac9b0d21d6426823a4b0d410118f70291d7feb639706580ac57f694`;
F03x checkpoint `e95594b07d3b701f2755c57b0676e44a97a76bc3950dcc6c5f4709e8f08e423a`;
private-tree positive record `6c35c89c6b6e1244294dd89ee069de6547cd316effcab1fd400566add871e0aa`.
