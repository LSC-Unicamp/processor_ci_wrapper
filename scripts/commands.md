# Runnable Wrapper evidence commands

`python main.py` and `run-all.sh` are the public production and batch
commands. This catalog covers the 69 pinned evidence runners at their
original paths. Use the invocation and environment in each saved receipt;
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

- [`cv32e40s_arch_differential.py`](cv32e40s_arch_differential.py)
- [`cv32e40s_fence_candidate.py`](cv32e40s_fence_candidate.py)
- [`cv32e40s_fence_control.py`](cv32e40s_fence_control.py)
- [`cv32e40s_historical_capture.py`](cv32e40s_historical_capture.py)
- [`cv32e40s_passive_rvfi.py`](cv32e40s_passive_rvfi.py)
- [`cv32e40s_public_overlay_generate.py`](cv32e40s_public_overlay_generate.py)
- [`cv32e40s_public_overlay_rvfi.py`](cv32e40s_public_overlay_rvfi.py)
- [`cv32e40s_response_control.py`](cv32e40s_response_control.py)
- [`cv32e40s_response_trace.py`](cv32e40s_response_trace.py)
- [`cv32e40s_wb_differential.py`](cv32e40s_wb_differential.py)
- [`ahb_noelv_failure_receipt.py`](ahb_noelv_failure_receipt.py)
- [`ahb_synthetic_receipt.py`](ahb_synthetic_receipt.py)
- [`classic_wb_receipt.py`](classic_wb_receipt.py)
- [`classify_cv32e40s_failures.py`](classify_cv32e40s_failures.py)
- [`executable_corpus.py`](executable_corpus.py)
- [`executable_profile_matrix.py`](executable_profile_matrix.py)
- [`f03x_model_free_validate.py`](f03x_model_free_validate.py)
- [`ibex_validate_cli.py`](ibex_validate_cli.py)
- [`real_compile_failure_preservation.py`](real_compile_failure_preservation.py)
- [`repeat_existing_validation.py`](repeat_existing_validation.py)
- [`vexriscv_isolated_check.py`](vexriscv_isolated_check.py)
- [`vexriscv_validate_repeat.py`](vexriscv_validate_repeat.py)

## Directed behavioral qualification

- [`act_execution_oracle_audit.py`](act_execution_oracle_audit.py)
- [`act_isw_case_oracle.py`](act_isw_case_oracle.py)
- [`act_qualify_case.py`](act_qualify_case.py)
- [`act_saved_failure_replay.py`](act_saved_failure_replay.py)
- [`act_wait_qualify.py`](act_wait_qualify.py)
- [`cv32e40s_act_breadth.py`](cv32e40s_act_breadth.py)
- [`cv32e40s_high_region_lane.py`](cv32e40s_high_region_lane.py)
- [`cv32e40s_high_region_smoke.py`](cv32e40s_high_region_smoke.py)
- [`cv32e40s_read_lane_diagnostic.py`](cv32e40s_read_lane_diagnostic.py)
- [`cv32e40s_response_edges.py`](cv32e40s_response_edges.py)
- [`cv32e40s_t01_replay.py`](cv32e40s_t01_replay.py)
- [`cv32e40s_t01_reset.py`](cv32e40s_t01_reset.py)
- [`cv32e40s_write_high_byte.py`](cv32e40s_write_high_byte.py)
- [`pico_alu_raw_qualify.py`](pico_alu_raw_qualify.py)
- [`pico_control_small.py`](pico_control_small.py)
- [`pico_fetch_candidate.py`](pico_fetch_candidate.py)
- [`pico_subword_small_qualify.py`](pico_subword_small_qualify.py)
- [`selected_candidate_matrix.py`](selected_candidate_matrix.py)
- [`t01_fresh_candidate.py`](t01_fresh_candidate.py)
- [`t06_sail_body_oracle.py`](t06_sail_body_oracle.py)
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

Private helper modules live under `qualification/oracles/` and
`qualification/support/`; they have no flat aliases. Historical receipts
retain their original command, source hash, and outcome. Reproduce a pinned
old command from its recorded checkout, then use the phase-free names here
for current work.

## Current directed capture and local qualification

- [`neorv32_directed_capture.py`](neorv32_directed_capture.py)
- [`pico_wiring_matrix.py`](pico_wiring_matrix.py)
- [`neorv32_wiring_matrix.py`](neorv32_wiring_matrix.py)
- [`qualification_tiers.py`](qualification_tiers.py)
