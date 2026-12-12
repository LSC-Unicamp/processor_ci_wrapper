# Strict bus prompt text boundary

Source-only P2-B check of `core/prompts.py`, SHA-256 `daea5d6478c529297fcfe2b0bb8368da64a531a877764136188abd59f977be1e`. The current strict bus route checks the selected family before sending a prompt, but it sends the same text as the legacy route.

| Selected family | Source observation | Result |
| --- | --- | --- |
| AHB, Verilog | The opening instruction says Wishbone while the later mapping and adapter declaration say AHB (`core/prompts.py:187`, `:205`, `:251`). | Contradictory instructions reach the model. |
| AXI, Verilog | The opening instruction says Wishbone, the inputs call the specification AHB, and the comment example says AHB (`core/prompts.py:309`, `:313`, `:324`). The later mapping says AXI (`:327`). | Contradictory instructions reach the model. |
| AXI, Verilog and VHDL | The mapping lists burst and LAST fields (`core/prompts.py:332-334`, `:662-664`), while the declared adapter is AXI4-Lite and has no corresponding burst/LAST ports (`core/prompts.py:359-411`, `:681-728`). | The mapping names fields that the selected adapter cannot bind. |

The existing strict guard in `core/interface_resolve.py` proves only that `Wishbone`, `AHB`, and `AXI` select their respective prompt families. It does not validate these instructions or qualify any protocol. This audit changes neither prompt bytes nor legacy behavior.

A finite correction should select an explicitly reviewed AXI4-Lite or AHB adapter contract, then check prompt fields against that exact adapter port inventory. That correction must preserve the omitted strict flag's compatibility contract or record an intentional behavior change. P2-B and P4-A remain open; this finding is not a new gate.
