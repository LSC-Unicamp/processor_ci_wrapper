# P2-C discovered dependency promotion boundary — pure public-route check, 2026-12-12

## Question and fixture

Does the public legacy `main.build_wrapper` route detect post-selection byte drift in a discovered HDL dependency absent from authored `files` and `sim_files`? The new focused test uses a temporary flat config selecting only `chip.sv` as top, plus a separate `helper.sv` that the mocked HDL processing boundary reports as discovered. The config has deterministic interface metadata and connections, so no model call is needed. The test mocks only `process_verilog` and `simulate_to_check`; it executes the real `selected_input_hashes`, `_build_wrapper` discovery-list merge, SV ordering, instance and wrapper generation, candidate checks, and `os.replace` promotion. No HDL tool, model, or simulator runs.

Before each run, the destination contains `known-good wrapper\n`. The test directly confirms that `selected_input_hashes` covers the flat config and selected top but omits `helper.sv`. Both runs reach validation with the selected top and discovered dependency in the file list, and the validation callback sees the original dependency bytes. The unchanged control leaves all inputs intact and promotes the generated candidate. Its candidate bytes equal those in the drift run.

## Observed result

In the adversarial run, the validation callback changes **only** `helper.sv` and returns success. `build_wrapper` then returns normally and replaces the known-good destination with the staged candidate. The config and selected top bytes remain unchanged, while the discovered dependency SHA-256 differs from its pre-validation value. The candidate and destination bytes match, and staging is cleaned up. Thus the current public legacy promotion boundary **accepts discovered-dependency byte drift after discovery when validation reports success**. The passing test is a negative finding, not evidence that the dependency closure is pinned.

This is a public-route reproduction of the promotion check, with synthetic discovery and simulated validation success. It does not prove that a real simulator would pass on the mutated file, that generated wrapper bytes depend on this dependency, or that the discovery heuristic finds every dependency. It also does not assess the typed VHDL route or general P2-C closure. The prior [promotion-boundary source review](p2c-public-candidate-promotion-boundary-2026-12-12.md) maps the broader route; P2-C remains Open.

## Finite recommendation

After HDL discovery and merge, record SHA-256 for every resolved, regular validation source in the resulting ordered list, including discovered paths. Carry that snapshot from `_build_wrapper` to `build_wrapper`, then compare the same paths immediately before `os.replace`; reject drift and preserve the destination. This single post-discovery guard covers the demonstrated window without treating dependency discovery as a universal parser or changing the existing selected-input checks. A separate regression should make the current accepted-drift case reject after such a guard is implemented.
