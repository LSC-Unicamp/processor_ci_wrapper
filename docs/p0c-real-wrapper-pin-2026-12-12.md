# P0-C existing-wrapper digest: real model-free checkpoint

At Wrapper foundation `9b5c5bd`, the selected synthetic `known_good` SV
wrapper had SHA-256 `93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13`.
The focused test pins that file, `main.py`, validator and SV scaffold sources,
default image, three adapters, and `/usr/bin/verilator` before either CLI call.
The [receipt](p0c-real-wrapper-pin-2026-12-12.json) records the exact argv,
source hashes, structured result, elapsed time, RSS, and sampled scratch peak.

The wrong-digest CLI case supplied 64 zeroes against the same wrapper. It
returned one structured `status=error`, `stage=validate` record before the
validator or Verilator launched: its command was empty, the intercepting
Verilator marker was absent, and no private build directory was made. The
wrapper bytes stayed unchanged.

The matching-digest case used one private temporary build root and exactly
one real model-free Verilator compile/run. It passed on the first attempt in
5.01 seconds with 347,252 KiB outer peak RSS and 999,809 sampled peak scratch
bytes. The public result was `status=pass`, `stage=runtime`,
`signature_found=true`, `smoke_only=true`, with the directed validation state
still `unknown`; the wrapper bytes were unchanged. No retry was made.

The check establishes that this exact public `--validate` route accepts a
pinned existing wrapper and rejects a wrong wrapper digest before HDL work.
It is a synthetic signature smoke. It does not qualify a real core wrapper,
establish protocol correctness, pin inputs that the CLI does not itself pin,
or eliminate same-UID file-change races between digest checks and validator
reads. It does not close P0-C across its supported case set.
