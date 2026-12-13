# ACT signature preload and execution-sensitive evidence

The pinned ACT build's final self-checking ELF includes Sail's expected
signature in the initial loaded image. The source-only audit compared every
initial signature word against its separately generated `.sig` file for all
seven selected ACT packages: all words already matched before any DUT
execution. Whole-region Sail equality in the accepted receipts is factual,
but by itself cannot establish execution or final state. The fixed2 I-sw
noncompletion demonstrates this: zero DATA ACKs and zero signature writes
still leave all 15,220 preloaded I-sw signature words equal to Sail.

The accepted I-sw, I-sb and I-sh receipts provide an execution-sensitive
subset: their ACKed bus writes touch 97, 103 and 99 distinct signature words,
respectively. The selected lanes cover 388, 103 and 198 bytes, respectively,
and every actual written byte equals the independent Sail expected byte.
A changed write-data mutation makes this comparison fail. I-lw, I-beq, I-jal
and I-jalr write no signature word; their recorded full-region equality adds
no execution evidence. Their useful evidence is accepted read responses,
normalized RVFI stores, control-flow PC transitions where applicable, final
bus/RAM replay and the ACT self-checking program reaching tohost one. None
of those cases should be described as independently proven by full Sail
memory equality alone.

The machine-readable audit includes the exact report hashes, per-case
initial-match counts, selected signature-write counts and the failed fixed2
control. This correction changes interpretation of existing receipts. It
does not alter any raw evidence, frozen checklist, supported profile or gate
status. T03–T08 and P1-C still require their original closure review.
