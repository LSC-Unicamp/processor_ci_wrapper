# Independent Sail body check for public saved T04 cases

The public saved T04 route now checks all five selected ACT load cases:
I-lw, I-lb, I-lbu, I-lh and I-lhu. It verifies the exact
`p1c_act_t04_sail_body_plans.json` bytes and independently pinned Sail trace,
ELF, objdump, Sail executable, and configuration. The route rederives each
body load and store plan from the raw trace, then compares ordered accepted
DATA reads, RVFI PCs, encodings, addresses, masks and load results with that
plan. It also checks the independent Sail store/trap context and reconciles
the last retired register writes with both terminal GPR records. Existing
response, masked RAM replay, raw stdout and exact saved receipt checks remain.

Five saved cases return `directed` with no Sail body or terminal GPR mismatch.
The independent body plans contain 249 I-lw loads, 267 I-lb loads, 267 I-lbu
loads, 255 I-lh loads and 255 I-lhu loads. The historical I-lb raw report
remains `captured_nonpass`; its corrected source-only replay stays a separate
public result. A wrong load whose accepted response and RVFI result are
changed together passes the local response/result relation but fails the
independent Sail body expectation in a focused mutation control.

The focused public qualification module passes 8 tests. This is saved,
source-pinned evidence for the selected five fixtures. It does not select
a general live T04 capture path or change the frozen P1-C checklist.
