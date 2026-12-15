# Regression fixtures

The source directories here are small synthetic processors and memory probes used by the current validator tests. They exercise compilation, directed bus responses, signature handling, and failure classification; they do not establish real-core behavior. Each test uses a separate temporary build directory.

`archived_evidence_pins.json` only guards retained tests that replay exact historical inputs. When a pin drifts, the retained test skips rather than claiming a new qualification. New route behavior belongs in current source and runtime tests.
