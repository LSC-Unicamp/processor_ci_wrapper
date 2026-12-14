# Strict named P2-B public generation receipt

Foundation: accepted Wrapper `d5565c2`. This focused pure public-API
generation uses `build_wrapper(..., require_selected_p2b_binding=True)` on
one fixed SV AXI4-Lite Single fixture with authored
`decoupled_write_opt_in=true` and
`axi4lite_capability_profile=lite32-serial-okay-cancel-v1`. The fixture's
Processor source, config and final candidate SHA-256 values are:

| Artifact | SHA-256 |
| --- | --- |
| `source/core.sv` | `91b93fdb5018f2a8f49e4f115bce17e554ff4b62d5620e941f1be66959434368` |
| `config/fixture.json` | `3663436322a9ffdaa2748f8f52f326506ba874c2fcecb678957ed03fec7d3f2f` |
| `output/fixture.sv` | `7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c` |

The selected source observer is mocked to return admitted, and the source
preprocessor is mocked to return the exact pinned fixture bytes. The real
generated Processor renderer, named SV scalar receipt, and named AXI4-Lite
adapter receipt run. The test observes one call to each receipt and checks
that the adapter receipt's `wrapper_sha256` equals the candidate's actual
digest above. The simulator validator is mocked and called once. Thus this
is a generation/binding receipt, not a new HDL tool observation or protocol
execution.

The paired public-API control uses the same AXI4-Lite Single selection with
`decoupled_write_opt_in=true` but no capability name. With the strict flag
it raises the named-profile error before input staging or source processing;
no output directory is created. The existing default-off compatibility path
is unchanged. Exact focused command and final result:

```text
python -m pytest -q --tb=short --basetemp=/tmp/p2b-strict-named-receipt-20261214 'tests/test_p2b_public_strict_selection.py::test_strict_named_selection_keeps_source_and_generated_receipts[lite]' 'tests/test_p2b_public_strict_selection.py::test_strict_rejects_compatibility_before_staging[interface0]'
2 passed in 0.10s
```

The test file's existing named-path case now pins the three digests and
captures the actual adapter receipt; no production source or frozen
checklist/ledger changed. This fixture alone neither certifies other named
topologies/languages nor closes global P2-B. No model or HDL compiler or
simulator ran.
