# P1-D standalone define-switch guard

The accepted strict caller policy checks `-DNAME` and `-DNAME=value` for four historical macro identifiers but previously allowed a standalone `-D` token. A separate following token was outside the one-token macro parser. Strict mode now rejects standalone `-D` from either `extra_flags` or `include_flags` before build-directory work or subprocess. This is a fail-closed caller policy; this check does not claim that any particular Verilator version accepts the split spelling.

The focused mocked test supplies `['-D', 'SYNTHESIS=1']` from each list and verifies `ValueError`, no build directory and no `_run_capture` call. It also verifies compatibility mode forwards both tokens in order. `python3 -m unittest discover -s tests -p test_hdl_process.py -q` passed 17 tests; `py_compile` and `git diff --check` passed. No simulator build was run.

Joined historical macro controls and exact response-file switches retain their accepted guards. Unrelated joined defines and caller warning waivers retain the recorded policy. Other argument sources, source-level macro effects, real-core assertions and P1-D/M1 closure remain open.
