# Live CV32E40S overlay pin after OBI parity correction

RV-Bench commit `c378f4125b5c54e5757df6d41026742fa2e86590`
changed only the selected CV32E40S wrapper's four OBI parity feedback
connections. Its live `overlay/cv32e40s/wrappers/cv32e40s.sv` SHA-256 is
`a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`.
The Wrapper public SV allowlist and source-profile guard now select those
exact current bytes. The flat config, selected core revision/source set,
omitted legacy route and all other overlay entries remain unchanged.

The historical C bytes remain addressable by the immutable RV-Bench Git
object `52973ca6e1576bae9c31dc1601a1cd7b9f1a4bc9` at
`overlay/cv32e40s/wrappers/cv32e40s.sv`, SHA-256
`e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2`.
Saved historical C/A/B receipts and their scripts keep that older identity;
they are historical runs and do not describe current public selection.
Current production `main.py` SHA is
`0161052aa1796d7fdebaff2215e405cec23ac34d0f34684a4fc93b94f5b1e4da`.

Five directly implicated pure selected-overlay tests passed, including
explicit selection, omitted-mode preservation, destination preservation on
drift and config/source negatives. Syntax and diff checks passed. No HDL or
ISA run was performed by this pin change; the private delayed ACT receipts
remain separately scoped and P1-C remains Open.
