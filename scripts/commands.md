# Runnable Wrapper evidence commands

`python main.py` and `run-all.sh` are the public production and batch
commands. This catalog covers the 42 current runnable qualification and capture
files. Use the invocation and environment in each saved receipt;
`PYTHONPATH=.:scripts python scripts/<name>.py ...` supplies both root and
sibling imports when invoking from this repository root. A runner records a bounded
comparison or qualification result; listing it here does not promote
that result into a production support claim.

## Final-job and legacy capture

- [`actual_job_probe.py`](actual_job_probe.py)
- [`ahb_main_job_probe.py`](ahb_main_job_probe.py)
- [`ahb_overlay_job_probe.py`](ahb_overlay_job_probe.py)
- [`ibex_main_job_probe.py`](ibex_main_job_probe.py)
- [`klessydra_main_job_probe.py`](klessydra_main_job_probe.py)
- [`neorv32_final_drift.py`](neorv32_final_drift.py)
- [`wrapper_final_capture.py`](wrapper_final_capture.py)
- [`legacy_wrapper_capture.py`](legacy_wrapper_capture.py)

## Executable baseline and failure classification

- [`ahb_noelv_failure_receipt.py`](ahb_noelv_failure_receipt.py)
- [`ahb_synthetic_receipt.py`](ahb_synthetic_receipt.py)
- [`classic_wb_receipt.py`](classic_wb_receipt.py)
- [`executable_corpus.py`](executable_corpus.py)
- [`f03x_model_free_validate.py`](f03x_model_free_validate.py)
- [`ibex_validate_cli.py`](ibex_validate_cli.py)
- [`real_compile_failure_preservation.py`](real_compile_failure_preservation.py)
- [`repeat_existing_validation.py`](repeat_existing_validation.py)
- [`vexriscv_isolated_check.py`](vexriscv_isolated_check.py)
- [`vexriscv_validate_repeat.py`](vexriscv_validate_repeat.py)

## Directed behavioral qualification

- [`pico_alu_raw_qualify.py`](pico_alu_raw_qualify.py)
- [`pico_control_small.py`](pico_control_small.py)
- [`pico_fetch_candidate.py`](pico_fetch_candidate.py)
- [`pico_subword_small_qualify.py`](pico_subword_small_qualify.py)
- [`selected_candidate_matrix.py`](selected_candidate_matrix.py)
- [`t09_fresh_candidate.py`](t09_fresh_candidate.py)
- [`cross_backend_directed.py`](cross_backend_directed.py)
- [`strict_cross_backend_directed.py`](strict_cross_backend_directed.py)

## Interface and mapping probes

- [`f03x_ghdl_ports.py`](f03x_ghdl_ports.py)
- [`neorv32_selected_generic_probe.py`](neorv32_selected_generic_probe.py)
- [`neorv32_xml_ports.py`](neorv32_xml_ports.py)
- [`neorv32_xml_type_followup.py`](neorv32_xml_type_followup.py)
- [`t02x_ghdl_ports.py`](t02x_ghdl_ports.py)
- [`f03x_typed_repeat.py`](f03x_typed_repeat.py)

## Selected response probes

- [`f03x_ack_response_probe.py`](f03x_ack_response_probe.py)
- [`f03x_data_response_probe.py`](f03x_data_response_probe.py)

## Integration final-job replay

- [`ahb_prepared_final_jobs.py`](ahb_prepared_final_jobs.py)
- [`ahb_stateful_final_jobs.py`](ahb_stateful_final_jobs.py)
- [`f03x_effective_job_manifest.py`](f03x_effective_job_manifest.py)
- [`f03x_typed_route_compare.py`](f03x_typed_route_compare.py)

Historical receipts retain their original command, source hash, and outcome.
The former architectural-test runners were retired from the current tree;
reproduce a historical result from its recorded checkout. Current directed
checks use the explicit local programs and bus oracles below.

## Current directed capture and local qualification

- [`neorv32_directed_capture.py`](neorv32_directed_capture.py)
- [`pico_wiring_matrix.py`](pico_wiring_matrix.py)
- [`neorv32_wiring_matrix.py`](neorv32_wiring_matrix.py)
- [`qualification_tiers.py`](qualification_tiers.py)
