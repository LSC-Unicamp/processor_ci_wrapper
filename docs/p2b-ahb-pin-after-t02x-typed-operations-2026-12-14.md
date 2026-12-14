# AHB runtime pin after T02x typed operation hook

Accepted commit `b1d1405` added one call in `core/make_wrapper.py`, guarded by `t02x_readonly_instruction_opt_in`, after VHDL instance rendering. The selected AHB Single route leaves that flag false; the SV path does not execute this VHDL hook. The change does not modify AHB adapter declarations, generation parameters, or the existing AHB binding guard.

Only the active runtime test's `core/make_wrapper.py` SHA-256 pin was refreshed, from `c6ad1370a7c6e1dee70b42555f42c010d1647158ed1a002d6b7760b79c8758dd` to `c970970c6c0abbb8af6cf77b7fb8de513f0a3e8fa3881f533d1f3b2855c07117`. The other seven active pins remain unchanged. Earlier SV/VHDL runtime receipts and their generated-wrapper hashes are preserved.

Risk: low, pin metadata with an isolated T02x source hunk. `python -m pytest -q tests/test_p1a_ahb_public_profile.py` passed 10 pure tests. Python syntax and staged diff checks passed. No AHB HDL rerun was justified by this hunk. The frozen checklist and ledger were not edited.
