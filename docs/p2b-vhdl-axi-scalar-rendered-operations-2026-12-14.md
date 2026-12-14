# Selected VHDL AXI clock and reset rendered operations

Foundation: accepted Wrapper `4a9d8b2`. The four named VHDL AXI4-Lite and
simple AXI4 Single/Dual routes already observe exact one-bit `clk_i` and
`rst_ni` source inputs and check their complete endpoint sets. Their
post-render typed plans cover the bus associations; the two scalar expressions
still came from renderer name heuristics. This change checks the actual emitted
`u_processor` port map before public candidate validation or promotion.

The VHDL-only `typed-operation-plan/v1` receipt requires `clk_i => clk_core`
as a one-bit identity and `rst_ni => not rst_core` as a one-bit inversion.
Case-insensitive VHDL names are accepted. A same-width wrong net/expression,
missing or duplicate association, or changed port-map boundary fails closed.
The hook runs only after a named AXI4-Lite or simple AXI4 Single/Dual selection
has passed its existing preflight; unprofiled true and omitted/false
compatibility routes do not enter it. The receipt does not describe adapter
state, memory behavior or clock/reset timing.

The one focused pure test module renders all four selected fixtures and
mutates each scalar expression. A selected public AXI4-Lite Single test
replaces only the rendered reset expression after the existing selected-top
observation; the new receipt rejects it before simulation validation and
preserves the known-good output. Another control checks unprofiled true,
omitted and false routes, including omitted/false byte equality.

```text
python -m pytest -q --tb=short tests/test_p2b_vhdl_axi_scalar_operations.py
7 passed
```

The first test invocation had one test fixture assertion that expected
unformatted VHDL spacing. The assertion was corrected to match the actual
emitted association, and the focused module then passed. No HDL compiler,
simulator or model ran. P2-B remains Open; SV clock/reset receipt and the
separate stateful adapters are outside this VHDL change. The frozen checklist
and ledger criteria are unchanged.

## Follow-up: emitted adapter scalar bindings

At accepted Wrapper `c305d39`, the Processor receipt above did not inspect
the adapter instances emitted by `generate_wrapper`. The named VHDL public
route now checks the completed candidate before validation. It requires one
expected core adapter in Single and exactly the expected core/data pair in
Dual; a stray or duplicated known AXI adapter fails. For AXI4-Lite, the core
adapter must bind `ACLK => clk_core` and `ARESETN => not rst_core`. The Dual
data adapter must bind `ACLK => DATA_ACLK` and
`ARESETN => DATA_ARESETN`, with exactly one concurrent driver from
`clk_core` and `not rst_core` respectively. For simple AXI4, each selected
adapter must bind `clk => clk_core` and `rst_n => not rst_core`. These are
exact scalar association and driver checks; the Processor's separate
`typed-operation-plan/v1` receipt remains intact.

The directly related pure module rendered all four selected profiles and
rejected same-width reset changes, missing and duplicated scalar edges, a
data adapter in Single, and a changed AXI4-Lite Dual data reset driver. A
public named Single mutation after wrapper generation rejected before
simulation validation and preserved the known-good destination. The existing
unprofiled true and omitted/false bypass control remained in the same module.

```text
python -m pytest -q --tb=short tests/test_p2b_vhdl_axi_scalar_operations.py
12 passed
```

No HDL compiler, simulator or model ran. This receipt is limited to the
four selected named VHDL profiles and their emitted scalar edges. Adapter
state and protocol timing remain separate; P2-B stays Open.
