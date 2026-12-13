# P1-B public PicoRV32 Single masked-case requalification

The selected public generated Single case from
`p1b-picorv32-public-generated-single-2026-12-13.md` was rerun once against
its corrected source-defined read-select and byte-store oracle. The first
attempt in this checkpoint stopped at source preflight, before any HDL command:
`main.py` changed from SHA-256 `8b1c63a301ba7a4d85980141248cdc696d156e97e1b4878c0ac70ac736452024`
to `0161052aa1796d7fdebaff2215e405cec23ac34d0f34684a4fc93b94f5b1e4da`
because an unrelated selected CV32E40S overlay allowlist literal changed.
The live test pin alone was refreshed. The historical failed-oracle receipt in
`/tmp/p1b-pico-public-single-run-1213` remains unchanged.

The one subsequent resource-gated focused pytest returned **1 passed, 2
deselected in 5.66 s**. It executed one Verilator compile (5.419 s) and one
short run (0.005 s), each returning zero, with 1,820,932 bytes of scratch.
Exact argv, source/tool hashes and raw output are at
`/tmp/p1b-pico-public-requal-run-1213/checkpoint.json`; runtime stdout SHA-256
is `78e4e7faed913c0dda4b56f48ed7ae20c8ca7683aefa0b4311e83dceb656e471`.
The generated wrapper SHA-256 remains
`0425077c586313fa2a5e7060c3bf417074e673142169153dbeb6f4ce3b1b25ca`
and the selected preprocessed source SHA-256 remains
`d9f46959e2c8fe00960876092d92a45a771d74656eb1dcf3c6b9af4f12abf6eb`.
No second memory macro or DATA image was selected.

The independent full Wishbone monitor passed all 50 completions; the separate
accepted-event reconciliation passed 50/50. The seven exact DATA events
include one `0x104` byte write with raw data `0x05050505`, select `0x1`, and
later full-word `0xAABBCC05` readback, preserving the upper three image
bytes. The final `0xfc` store/readback also returns `0xAABBCC05`; signature
store data is 5. The generic validator still reports signature smoke only.

This resolves the previous test-oracle mismatch and qualifies this one
selected real generated 32-bit Single backing and masked operation. It does
not select that profile in the canonical Pico flat config, prove every mask
lane or width, or close P1-B on its own. The frozen criterion and checklist
remain unchanged.
