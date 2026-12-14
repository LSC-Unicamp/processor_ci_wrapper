# Named selected SV parameter evidence

Foundation: `df87b44`. The six inspected source SHA-256 pins, in order
`core/verilator_port_evidence.py`, `core/ahb_selected_observation.py`,
`core/axi4lite_selected_observation.py`,
`core/axi4lite_dual_selected_observation.py`,
`core/simple_axi4_selected_observation.py`, and
`core/simple_axi4_dual_selected_observation.py`, were:

```text
f3fbef6f9c5ef913232246d2349f294c2795f1d8d58515f29f48052d2e0cd738
f180d5880f5f56f11cb297ccd4fe949205c70b1e5f9233e825be9e7eac0bf064
13c355680b4f0182426ce5436d7ac691a0aadb176ca944400be974adf368525a
c6b54300fd9cde9e73722471f795fbd9230b22d32f01cb252a199d2b464905a3
03c0c7a8a778705bafddd43db0279fde6a230c795c69b7c107caedf15d2fd5bb
a179750040d529161280b4ce5dec006a8d076c566e877f0e98274d6d86538d4c
```

One tiny installed Verilator 5.054 JSON schema probe used a parameterized
top (`int W=8`, `bit EN=1`) and a parameter-free top, with separate JSON-only
invocations and no simulation. Their JSON SHA-256 values were
`d21d418e76c49a9790db63eb4b0732a3dbf0f3b86fac376c349ce1c2039a2c3a`
and `2da093e645077ec22a75707779bab4d753a41fe91b411fe3e3d204949a5f8e2b`.
The selected parameterized `MODULE.stmtsp` contained `GPARAM` `VAR` records
with `isParam`, `isConst` and singleton `valuep` `CONST` literals `32'sh8`
and `1'h1`; the parameter-free selected module had no parameter records.
The final parser replayed both saved JSON files without rerunning Verilator:
`[('W', 8), ('EN', 1)]` and `[]`.

The five named selected SV observation paths now request this strict record.
For integral numeric parameters the observer retains name, type, exact
Verilator literal and resolved integer. Empty tuple records explicit absence.
Unknown bits, unsupported value shapes, duplicates and missing constants
reject before selected admission. These paths already reject authored
`generic_map` and `parameter_overrides`; this change observes their selected
defaults. The generic port observer and omitted/false compatibility paths do
not request parameter evidence and keep their former behavior.

Focused validation: `python -m pytest -q tests/test_p2a_sv_parameter_evidence.py
tests/test_p1a_ahb_public_profile.py::test_selected_ahb_profile_forwards_both_guards[False]`
passed 7 cases. `py_compile` and `git diff --check` passed. No HDL build or
simulation ran beyond the tiny JSON-only schema probe and the existing
selected public AHB test's port observation. The result is limited to the
installed Verilator JSON numeric parameter subset; other parameter forms
fail closed on these named selected SV paths. This does not close P2-A or
claim general parameter admission, physical memory topology, or protocol
timing.
