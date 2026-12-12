# P2-C typed candidate promotion checkpoint — 2026-12-12

This pure public-route check starts from Wrapper `b2a410a`. It pins the F03x
source top (`446834e8f051b617c59e2a857b21bfde5f02976d6bf735100f394c9265d7305e`),
flat config (`35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f`),
patch (`4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf`),
typed manifest (`16dbc960a184aacb48f19a59bbb3ea9af80997c18fb5a78425ae782aa36c63a4`),
and overlay (`a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575`).
The selected source checkout is `c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81`.

`tests/test_p2c_typed_candidate_drift.py` uses the real public typed preflight
and mocks only `_build_wrapper` to place a validly named candidate in staging.
An overlay with one extra newline is rejected by the post-render receipt SHA
check before `os.replace`; a pre-existing known-good wrapper, copied flat
config, canonical source top and overlay retain their bytes. The staging
directory is removed. The exact overlay bytes pass the same check and replace
the destination. `simulate_to_check` is guarded against execution, so these
tests do not claim an HDL run or behavioral qualification.

This covers one pinned typed VHDL candidate. It does not rehash the neutral
config, manifest, overlay or discovered source closure at promotion; it does
not supply a predeclared digest for legacy generated candidates. Broader
known-good reproducibility and P2-C remain open.
