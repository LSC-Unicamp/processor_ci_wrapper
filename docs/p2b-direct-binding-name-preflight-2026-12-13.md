# P2-B direct binding name preflight

Risk: medium, because the typed plan validator is a generation preflight. Validation budget: the existing `tests/test_interface_plan.py` module and Python syntax/diff checks; no HDL or full suite.

The direct `ConnectionPlan` API previously looked up binding operands before checking their types or identifier syntax. An unhashable operand raised `TypeError`, so the caller received no ordered `PlanIssue`. A malformed string was classified as an unknown declaration instead of an invalid binding name.

The validator now emits `invalid_wrapper_signal` or `invalid_core_port` at the affected binding field before lookup. The valid direct identity path and the existing optional-port rule are unchanged. The JSON contract loader already rejects malformed binding names separately.

This is one pre-render legality check for the bounded classic Wishbone direct plan. It does not add inferred mappings, transformations, adapter support, or general P2-B closure.

`python -m unittest discover -s tests -p test_interface_plan.py -q` passed 6 tests, including the new malformed-name control. `python -m py_compile core/interface_plan.py tests/test_interface_plan.py` and `git diff --check` passed. An initial `python -m unittest tests.test_interface_plan -q` command did not collect because this repository's `tests` directory is not an importable package; no test body ran before the corrected discovery command.
