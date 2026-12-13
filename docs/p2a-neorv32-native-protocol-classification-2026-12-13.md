# P2-A pinned NEORV32 native protocol classification

`detect_admitted_neorv32_protocol` accepts only a `SavedRecordAdmission`
whose selected GHDL artifact and 20 current NEORV32 source hashes still pass
`admit_saved_neorv32_records`. The receipt must retain the exact four ordered
instruction/data request and response records, the explicit Dual selection,
and `physical_storage="unknown"`. It returns `native/custom` for this one
saved-artifact profile. Missing, changed, stale or unadmitted evidence returns
no protocol; it cannot fall through to the scalar Wishbone detector.

The classification describes the selected external record interface. The
legacy `two_memory=false` disagreement remains recorded by admission; it does
not determine the number or arrangement of physical memories. This replay is
not a fresh GHDL observation, a general VHDL protocol classifier, a public
wrapper selection, or proof of transaction behavior.

Risk: medium cross-tool metadata. The focused saved-record test passed with
the admitted profile and rejection controls (2 tests total), as did Python
syntax and `git diff --check`. No GHDL or simulator ran. P2-A remains Open
under the frozen criteria, and the ledger and checklist were not changed.
