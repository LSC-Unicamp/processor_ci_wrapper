# Wrapper-local v1 report on model-free validation

The closure plan's first P0-B/P1-D implementation slice exposes the existing
Wrapper-local `validation-report/v1` projection on the model-free public
`--validate` route. A caller opts in with `--report-contract-v1` and receives
one versioned JSON line. The default emits the previous legacy JSON line with
the same exit status. Generation rejects the report flag before build work.

The projection preserves the validator's original status and evidence. A
consistent signature-only pass is `smoke`, a directed pass is `directed`, an
ordinary validator failure is `failed`, and contradictory or malformed
evidence is `unknown`. An opt-in `unknown` report exits nonzero even if the
legacy surface status says `pass`. An unexpected validator exception still
emits one `unknown` record and exits nonzero. The flag does not change the
selected wrapper, source preparation, simulator command or test policy.

Validation budget was the existing mocked model-free CLI route with one new
focused test: consistent smoke, ordinary failure, contradictory pass,
unexpected exception and generation-route rejection; the unchanged default
pass-through case was rerun. The focused command was
`python -m pytest -q tests/test_validate_existing_cli.py -k
'opt_in_local_report_contract or validate_route_never_generates'` and passed
two tests and three subtests. `py_compile` and `git diff --check` passed. No
HDL compiler, simulator or broad suite ran for this output selection change.
The directly implicated existing codec/projection suites also passed sixteen
tests and eight subtests in one pure invocation.

This is a Wrapper-local consumer-evidence increment, not shared schema
approval, real-core behavioral qualification, P0-B/P1-D closure or a change
to the frozen checklist.
