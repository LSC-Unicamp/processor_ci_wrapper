# P2-B explicit endpoint policy checkpoint

Risk: high because optional-port choices change generated bindings. The budget
was one focused checked-renderer test (including one Verilator lint), the
direct-plan tests, syntax and diff checks. No simulator build or run occurred.

`endpoint-policy/v1` is a separate opt-in input to the existing direct plan.
Each input tie-off names an observed core port and supplies its exact width
and a nonnegative integer that fits that width. Each unused output names an
observed core port and its exact width. Both actions require an explicit
`other` role; clock, reset and bus signals cannot be made optional through
this policy. Actions must be disjoint from direct bindings and from each
other, and every observed core port must be handled. The checked renderer
compares the name, direction and width with Verilator evidence before making
a derived optional validation view. The returned evidence remains unchanged.
The policy path emits a width-qualified input literal or an explicit open
output association; it does not let the legacy generator infer a tie-off.

The focused synthetic example uses `pcpi_wr` (one-bit input) and `pcpi_valid`
(one-bit output), whose names and directions occur in the pinned real
PicoRV32 Wishbone source SHA-256
`0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`.
The synthetic example is a syntax and policy check, not a claim that those
real ports are safe to discard under every parameter setting. Its generated
wrapper lints with `.pcpi_wr (1'd0)` and `.pcpi_valid ()` explicitly open.
Wrong width/value, missing output policy and direction substitution reject;
the no-policy v1 behavior still rejects the unbound input.

Validation on this commit:

```text
python -m unittest discover -s tests -p test_checked_sv_instance.py -q
6 tests passed, including one Verilator lint
python -m unittest discover -s tests -p test_interface_plan.py -q
6 tests passed
python -m py_compile core/interface_plan.py core/checked_sv_instance.py tests/test_checked_sv_instance.py
passed
git diff --check
passed
```

This is an API and checked-renderer capability only. The public
`build_wrapper(typed_sv_direct=...)` route does not yet accept the policy;
the pinned PicoRV32 parameterized header remains unsupported, as do general
defaults, electrical safety of optional features and other adapters. P2-B
remains Open under the frozen criteria.
