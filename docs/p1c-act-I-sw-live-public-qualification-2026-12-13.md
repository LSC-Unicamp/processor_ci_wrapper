# Public live I-sw per-case qualification

The opt-in `scripts/p1c_act_qualify_case.py --live` route captures one new
`I-sw-00` ACT receipt, then qualifies that same receipt. The historical saved
route still requires its exact receipt SHA-256. Live mode substitutes only the
newly emitted receipt hash after checking the selected source, image, private
harness and normalized effective compile/run argv against the immutable accepted
seeded/parity/drain I-sw profile. The assembly/Sail anchors, complete Sail body,
accepted response replay, RVFI stores, and final RAM/tohost checks are unchanged.

The one resource-gated command was:

```text
python scripts/p1c_act_qualify_case.py --live --case I-sw-00 --bench-root /tmp/rv-bench-p1c-act-breadth --receipt /tmp/p1c-live-isw-1213.json.gz --output /tmp/p1c-live-isw-1213-qualification.json
```

Preflight selected manifest SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`.
The source/command profile reference is the accepted
`p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.gz` at SHA-256
`dbd38778d81c20facf48c627795bcd2addd7fca25f1240db2fbdacecb17516bd`.
The new raw receipt pins the selected core revision, wrapper SHA-256,
Verilator executable/version, package/image, private top/C++/wrapper hashes,
and full compiler and run argv. Its SHA-256 is
`18c19559d8983b953ff106b8d53e3e75e15a319fe007991ee0c4d1527a36a8d4`.
The raw receipt, raw stdout, and public qualification report are committed
beside this note.

At launch MemAvailable was 17,677,000 KiB and `/tmp` free space was
12,779,782,144 bytes. The one Verilator compile exited 0 in 15.763 s with
347,016 KiB peak child RSS; the short run exited 0 in 0.084 s. Scratch bytes
before cleanup were 183,324,236. The raw validator passed with
`captured_completion`. The independent receipt has 2,030 CORE responses,
530 DATA responses, 163 retired memory writes and 110 final written RAM words.
The full independent I-sw body matched 1,087 instructions and 97 stores;
the public result is `directed` with no first mismatch, while the original
signature-only status remains `smoke_only`.

This one selected live profile is not general ACT qualification. Other saved
cases remain exact-hash only; T07/T08 delayed-profile admission requires an
explicit profile manifest. The frozen P1-C checklist is unchanged.
