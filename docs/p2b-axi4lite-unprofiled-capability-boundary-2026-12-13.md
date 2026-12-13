# AXI4-Lite true-selection capability boundary

The public generated AXI4-Lite route accepts the legacy `decoupled_write_opt_in=true` selection without a named `axi4lite_capability_profile`. Previously it rejected an authored unsupported capability only when the optional profile name was also present. Thus an unprofiled true selection could claim `beats`, `uncanceled_late_ack` or another known unsupported capability and still reach generation.

The selected-interface preflight now applies the existing incompatible-capability list to every true selection, whether or not the named profile is present. It rejects the contradiction before staging or source preparation. A valid legacy true selection remains selectable; omitted and explicit-false selections retain their bytes. The named `lite32-serial-okay-cancel-v1` profile still requires its exact name and true opt-in. The change does not infer support from arbitrary metadata or widen the adapter's one-beat, 32-bit selected behavior.

Risk: low, confined to authored metadata admission. The focused commands were `python -m pytest -q tests/test_p1a_axi4lite_capability_profile.py` (26 passed) and `python -m pytest -q tests/test_p4a_axi4lite_public_sv_core_optin.py::test_omitted_and_false_match_foundation_bytes` (1 passed). The new test covers two unsupported behaviors and a case-insensitive width claim, including one public-route pre-staging rejection. No HDL build or simulation ran. Python syntax and diff checks passed.

This is one fail-closed selected-profile correction. Unlisted capability vocabulary, adapter protocol qualification, T02x behavior, other selected bindings and general P2-B closure remain outside this change. The frozen checklist and ledger were not edited.
