# P0-C pinned Ibex failure preservation

At Wrapper foundation `afe73be`, this finite public generation check used
the accepted Ibex flat config, exact core revision, selected SV overlay and
the 65 ordered compile sources from the saved real job. The focused test
rechecked the config, overlay, selected 58 source hashes, all 65 ordered
source bytes, source HEAD and Verilator binary before launch. One actual
Verilator `-E` preprocessing/discovery invocation reached the selected
overlay render. The [receipt](p0c-ibex-failed-generation-2026-12-12.json)
records its 80 argv tokens, the resolved 65-file validation list, candidate
hash and before/after input hashes.

The private destination began with the reviewed overlay bytes plus a
distinguishing inert comment, so an unintended promotion would change its
digest. At the final validator boundary the private staged candidate had the
pinned overlay SHA-256 `795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021`.
The test injected one controlled validator exception at that point. The
public `build_wrapper` call propagated that failure, discarded staging, and
left the seeded destination SHA-256
`c830c7ded76825c45b628c13052685026d6b96fa58c1e7b3c011cf4e9b49bc9e`
unchanged. Canonical config, overlay and all 65 source hashes were unchanged.
The one resource-gated focused pytest run passed on its first attempt in
10.89 seconds under a 120-second outer cap. No Verilator compile/runtime,
model inference or second preprocessing pass ran.

This fills one real selected-profile failed-generation preservation case.
The final validation failure was injected, so it is no evidence that the
candidate passes or fails a real HDL validator. The prior destination's
commented bytes were not independently revalidated here. Other supported
profiles, authored preparation failures and model-free validation
repeatability remain separate evidence boundaries; P0-C stays Open.
