# Current-source AHB Single runtime requalification

Risk: high because the selected public AHB Single mapping changed after the earlier runtime receipts. This checkpoint requalifies only the existing two-case SV/VHDL read fixture against accepted Wrapper `9ae7d1a`. The old receipts in `docs/p1a-ahb-public-{sv,vhdl}-receipt-2026-12-13.json` remain unchanged.

Independent SHA-256 review found only three stale active test pins: `main.py` is now `dbe713b7d1ee424eeac1b39f4226bc89bb06ac040dbf6f587bc489a656c4ea3d`, `core/make_wrapper.py` is `c6ad1370a7c6e1dee70b42555f42c010d1647158ed1a002d6b7760b79c8758dd`, and `tests/test_p1a_ahb_public_profile.py` is `0fbdb821ceef23c57dd5207645eb79eb7441fa14abb6760bd2efaae092b56746`. All five adapter/template/bus-definition pins still matched. The directly changed production source adds the selected 13-port pre-render binding guard; the current runtime test and adapter bytes were unchanged.

The two commands ran serially in separate test roots, after `MemAvailable` exceeded 12 GiB, `/tmp` free space exceeded 4 GiB, and no Verilator/GHDL process was active:

```text
P1A_AHB_PUBLIC_SV_RECEIPT=/tmp/ahb-current-sv-receipt.json python -m pytest -q -s 'tests/test_p1a_ahb_public_profile_runtime.py::test_public_ahb_single_read[False]' --basetemp=/tmp/ahb-current-sv
P1A_AHB_PUBLIC_VHDL_RECEIPT=/tmp/ahb-current-vhdl-receipt.json python -m pytest -q -s 'tests/test_p1a_ahb_public_profile_runtime.py::test_public_ahb_single_read[True]' --basetemp=/tmp/ahb-current-vhdl
```

Both passed once, with no runtime mismatch. The SV test used one Verilator 5.054 `--binary --timing -j 1` compile and one short run. It reported `AHB_PUBLIC_SV_SINGLE_PASS samples=3 ack=1 completed=1` at 154 ns. Compile measured 4.98 s and 399,652 KiB peak process RSS; run measured under 0.01 s and 4,312 KiB. Retained scratch reached 854,982 bytes. The VHDL test used one GHDL analysis, elaboration and run, reporting core completion at 55 ns and `AHB_PUBLIC_VHDL_SINGLE_PASS samples=3 ack=1` at 162 ns. The three steps measured under 0.01/0.01/0.02 s, with peak RSS 7,412/9,436/12,136 KiB and final scratch 12,712 bytes.

Current core, bench and wrapper SHA-256 values match the old saved receipts field-for-field in both languages. The SV generated wrapper is `878c866806589e6657a141f86b1266c152d1855bc588f6cc3aab86143932f77d`; VHDL is `4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546`. Python syntax and staged diff checks passed.

This confirms that the selected AHB binding guard admits the already qualified public one-read profile without changing its emitted bytes or measured sink behavior. It does not qualify bursts, other AHB transfers, wider endpoints, other cores or general P2-B closure. The frozen checklist and ledger were not edited.
