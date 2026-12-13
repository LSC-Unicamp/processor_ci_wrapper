# ACT T06 branch and jump preflight

This is source-only preparation. No T06 HDL workload has run in this checkpoint,
and the frozen P1-C/T06 status stays Open.

The selected RV32I ACT sources are pinned in the upstream checkout used by the
seven-case breadth manifest. The manifest also pins each built package, image,
independent Sail signature and range. `I-beq-00.S` has SHA-256
`da3eacd6c5095827ffdcca3bddbc88513f971a9f45598b6a6a34c08599149191`;
its 559 BEQ sites include 269 numeric forward and 290 numeric backward label
references. `I-jal-00.S` has SHA-256
`ae6578406ffcfacdd57c209bfb57cff4cb418aacebdb3c315ba61e8d8c6fc4f5`;
its 80 JAL sites include named forward and backward immediate-edge cases.
`I-jalr-00.S` has SHA-256
`b02048de021b61a56f5b3a2f690e4415051f7711b403714e66272d0654059985`;
its 119 JALR sites include 62 negative, 53 positive and four zero immediate
operands. These are static source counts, not executed coverage.

The breadth runner now independently decodes retired BEQ and JAL immediates
from the recorded RVFI instruction and PC. It compares each following retired
PC with the legal sequential or target PC, distinguishes taken forward,
taken backward and not-taken BEQ outcomes, and checks JAL's target. For JALR,
the recorded destination-register link value can be checked, but its exact
target cannot: the current passive RVFI receipt has neither the source-register
value nor `pc_wdata`. The runner reports this limit explicitly. A pure fixed
instruction-word control and destination/link mutations passed. This check is
separate from the independent full Sail signature, bus ACK/read-response,
RVFI store and final RAM replay conditions.

Next, run the three manifest cases serially in isolated scratch roots within
the agreed single Wrapper simulator slot. Preserve each first mismatch and raw
receipt. A named package is not a T06 pass until its actual accepted responses,
control flow, completion and final state have been reviewed; exact JALR target
evidence requires a later source-pinned RVFI extension.
