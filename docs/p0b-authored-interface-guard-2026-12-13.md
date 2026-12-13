# P0-B authored interface field guard

Foundation `eb21f48`. This increment changes the legacy flat generation
boundary in `main._build_wrapper`. A selected authored `interface_sv` (SV) or
`interface` (SV fallback and VHDL) must now be an object with nonempty string
`bus_type` and `memory_interface` fields. A present null, wrong type, or
missing/empty field raises a field-specific `ValueError` before the interface
model loop. A missing selected key still uses the existing model inference.

This preserves the historical `Custom`/`Dual` values, including the pinned
NEORV32, F03x and T02x configuration shape. It does not add a protocol enum,
infer electrical meaning, or equate `Dual` bus roles with two physical backing
memories. The strict prompt guard remains separate; this field guard also
applies when strict mode is off. Source preparation may already have occurred
before `_build_wrapper` reaches this boundary, so the change does not claim
early rejection before staging or all input processing.

Three directly implicated mocked route tests passed: an explicit null SV
override cannot fall back to a valid `interface`, a partial VHDL authored
interface cannot call the model, and a valid `Custom`/`Dual` authored selection
still reaches the generator with `second_memory=True`. Command:

```bash
python -m pytest -q tests/test_strict_bus_generation_route.py -k default_route_
```

Result: 3 passed, 30 deselected. Python syntax and staged diff checks passed.
No HDL tool, simulator, or model ran. The unversioned flat contract still
needs explicit electrical semantics and shared consumer approval; P0-B is
Open.
