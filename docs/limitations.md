# Limitations and future development

- A selected source list, successful compile, or passing directed probe does not prove all processor behavior or full bus protocol compliance. Downstream ProcessorCI tests remain responsible for processor workloads.
- Several real-core and adapter profiles are tied to exact source observations in `core/data/`. Source, tool, or configuration drift needs fresh observation and review before reuse.
- Legacy and custom routes remain callable for compatibility but do not inherit the guarantees of a checked selected profile. An adapter option existing in HDL does not prove every generated topology selects or wires it correctly.
- The directed validation harness checks a bounded memory and response policy. Reset during traffic, error responses, bursts, arbitration, byte lanes, and separate physical memories need profile-specific evidence where relevant.
- Generation integrity checks cover inputs identified by the selected route. General consumed-include closure and file changes between the final check and output replacement need stronger provenance handling.
- The optional MCP repair workflow requires explicit validation and independent review for structural or state-machine changes. A compile pass is insufficient to approve a repair.
- Ollama assistance is explicit; deterministic binding and validation remain available without a model service.

Historical development reports, receipts and runner scripts are recoverable from Git history if a profile needs requalification. New run artifacts belong outside the documentation tree.
