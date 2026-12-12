# NEORV32 selected-job live pin follow-up

Foundation `0260462`. The accepted public SV dual `--validate` work at
`0b0ea4e` changed current `main.py` and `core/hdl_process.py` after the
NEORV32 selected GHDL run was recorded. The focused NEORV32 test's **live
preflight** pins now match current bytes:

| Source | Current SHA-256 |
| --- | --- |
| `main.py` | `baa7133595622f21855c3aa59b5f43801fac74bf134dc11099a8e19529f10c32` |
| `core/hdl_process.py` | `3d2dbf3afd80c8138a073df88eff12d7939e4fe4a3cdeec556e2f93acdbed23e` |

The test labels any future opt-in run with the actual Git HEAD returned at
preflight. A new pure assertion confirms the saved
`p4c-neorv32-selected-effective-job-2026-12-12.json` still says foundation
`6cf791f` and retains its original `main.py` SHA
`8851b66e2fb9ce1a1723a41c63e297e88a513e61f7b4c5fafe4f3d903077a295`
and `core/hdl_process.py` SHA
`b37da2fa596a805e09b78e6ff63b4a0d366c5ba2bd3df11f01c7fbf2be0925c8`.
The saved receipt and wrapper bytes were not changed.

`python -m pytest -q tests/test_p4c_neorv32_selected_effective_job.py`
passed **2** pure tests with its opt-in HDL case skipped. `py_compile`
and diff checks passed. No GHDL or model run occurred; this is source-pin
requalification only. The earlier smoke-only result and P4-C/CFG-02 Open
status remain as recorded.
