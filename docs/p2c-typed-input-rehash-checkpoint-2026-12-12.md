# P2-C typed input rehash checkpoint — 2026-12-12

The opt-in public typed VHDL route now records SHA-256 for the resolved neutral
config, typed binding manifest, and selected overlay after its typed preflight.
After `_build_wrapper` returns and before `os.replace`, it applies the existing
`assert_input_hashes` check to those three paths. A changed or missing file
rejects promotion, so a prior wrapper at the destination keeps its bytes.
The default legacy route and successful typed render arguments are unchanged.

`tests/test_p2c_typed_input_rehash.py` uses a temporary neutral config and
copies of the manifest and overlay. Mocked staging changes or removes each
input in turn while writing the original, valid candidate overlay bytes;
promotion is rejected in all six cases. An unchanged control promotes those
exact overlay bytes. Appending a newline to the manifest is intentional: it
remains valid JSON, isolating post-preflight byte drift from parsing failure.
No HDL, model, or simulator ran in these tests.

This check covers only these three typed inputs at the promotion boundary.
It does not establish discovered-source closure, a general legacy candidate
digest proof, or broader known-good reproducibility. P2-C remains open.
