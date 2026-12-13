# Public ACT new-candidate qualification

`scripts/p1c_act_qualify_case.py --candidate` now captures one selected ACT
case and qualifies that same newly emitted receipt. The route selects the
existing T03 I-sw oracle, the independent T04 Sail load oracle for LW/LB/LBU/
LH/LHU, the T05 Sail store/trap oracle for SB/SH, or the T06 Sail body oracle
for BEQ/JAL/JALR. Selected I-sw fixed1/fixed2/fixed5 and seeded/alternate
wait profiles additionally require their exact sampled schedule, accepted
grant/response counts, terminal drain, and final architectural/memory equality
with the pinned seeded baseline; seeded profiles also run the existing
same/alternate-seed comparator. The original saved commands retain their
exact receipt hashes.

Candidate mode rechecks the pinned ACT runner source hash, selected producer,
core, wrapper, package, image and tool preflight, then reconstructs private
top/C++/wrapper hashes and the normalized two-stage Verilator job shape. It
links the new receipt to its own raw stdout before waiving only the historical
receipt hash in the independent case oracle. The selected zero-base T02 check
then requires each CORE ACK to return its pinned image word and each nontrap
retirement to follow an image-backed CORE ACK. The `I-lb` and `I-sb` historical
comparator nonpass status is retained when the corrected independent replay
passes; no other nonzero capture status is admitted.

One fresh resource-gated representative T06 job ran:

```text
python scripts/p1c_act_qualify_case.py --candidate --case I-beq-00 --bench-root /tmp/rv-bench-p1c-act-breadth --receipt /tmp/p1c-candidate-I-beq-1213.json.gz --output /tmp/p1c-candidate-I-beq-1213-qualification.json
```

Preflight selected ACT manifest SHA-256
`cc2946c3dfe992c40f3da996e5c83b5e26046c7d348a81f8c57ac5ab84807e91`.
Launch MemAvailable was 17,434,524 KiB and `/tmp` free space was
12,451,311,616 bytes. The one compile and one short run exited zero in
15.934/0.047 seconds at 347,412 KiB peak child RSS; scratch was 183,204,052
bytes. Raw `captured_completion` and validator `pass` yielded public
`directed`, with 3,528 Sail-matching body retirements and no first mismatch.
The raw receipt SHA-256 is
`b71eed36ef93983d7a3b031a8f53001bb79cde1e5e796a4b66eda83222a10d22`;
the raw stdout archive SHA-256 is
`ac13a2cdbe370fba22d30fddd4733d9e3e95ef1e84af187e67a3de4959808d63`.
Both and the original qualification report are committed beside this note.

The same-run T02 source-only replay, added after that one run, checked 5,185
image-backed CORE ACKs and 4,272 nontrap retirements against those exact
archives, with no first mismatch. Its structured replay is committed
separately, so the earlier qualification report is not rewritten to imply
the new T02 check ran during capture. A pure mutation changes one CORE ACK
data word while keeping raw/receipt hashes mutually consistent; candidate
qualification rejects it at `candidate.t02_fetch_retire`.

The focused public/T02 modules passed 15 pure tests. One fresh I-beq job
exercises the new-candidate path; other selected cases and wait profiles have
saved or source-only replay evidence but have not each received a fresh
candidate run through this command. Alternate boot base remains unsupported
by the selected wrapper's hardwired zero binding. The frozen checklist is
unchanged.
