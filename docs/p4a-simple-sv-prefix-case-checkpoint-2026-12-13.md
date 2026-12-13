# Selected simple SV AXI4 mixed-case prefix checkpoint

Foundation `1670a16`. The selected `accepted_handshake_opt_in=true` SV
Single/Dual source guard now recognizes `AXI_` and `DATA_AXI_` prefixes
case-insensitively when rejecting **extra** Processor ports. Expected
forward/feedback names, directions, widths and self-maps remain exact and
case-sensitive. Thus a misspelled port cannot evade the unsupported-source
check or substitute for an expected binding. Omitted/false rendering is
untouched.

Two pure public-route negatives add `axi_awlen` to Single and
`Data_AXI_WLAST` to Dual. Before the one-line correction, both selected
routes wrongly emitted a wrapper; the focused invocation failed 2 cases
with 54 deselected. After the correction, all **56** focused cases passed.
The existing six byte controls still match the prior Single omitted/false
SHA `85708ed65b2ea1e1b39942125d7d08f5501512f49b7bb3990ad0ce9790405d48`,
Single true SHA `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`,
Dual omitted/false SHA `4e2e57fd58693b146126ddb5897f4bb33834fb0297f6988b2cac759be86fc8b7`,
and Dual true SHA `a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`.
Python syntax compilation and `git diff --check` passed. No HDL or model
execution occurred.

Source SHA-256 pins at this checkpoint:

| File | SHA-256 |
| --- | --- |
| `core/make_wrapper.py` | `522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca` |
| `tests/test_p4a_simple_sv_forward_contract.py` | `3835f6b0dd7baaf20c0d5dda27687977c02dceab5f092d9e2a32bee2feb02b59` |

P4-A remains Open. The earlier simple SV AXI4 checkpoint pins are historical
source identities and need the coordinator's requalification sweep before
those modules run against the changed generator source.
