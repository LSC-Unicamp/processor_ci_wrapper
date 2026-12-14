# Runnable Wrapper evidence commands

`python main.py` and `run-all.sh` are the public production and batch
commands. This catalog covers the 65 pinned evidence runners at their
original paths. Use the invocation and environment in each saved receipt;
`PYTHONPATH=.:scripts python scripts/<name>.py ...` supplies both root and
sibling imports when invoking from this repository root. A runner records a bounded
comparison or qualification result; listing it here does not promote
that result into a production support claim.

## Final-job and legacy capture

- [`cfg02_actual_job_probe.py`](cfg02_actual_job_probe.py)
- [`cfg02_ahb_main_job_probe.py`](cfg02_ahb_main_job_probe.py)
- [`cfg02_ahb_overlay_job_probe.py`](cfg02_ahb_overlay_job_probe.py)
- [`cfg02_ibex_main_job_probe.py`](cfg02_ibex_main_job_probe.py)
- [`cfg02_klessydra_main_job_probe.py`](cfg02_klessydra_main_job_probe.py)
- [`cfg02_neorv32_final_drift.py`](cfg02_neorv32_final_drift.py)
- [`cfg02_wrapper_final_capture.py`](cfg02_wrapper_final_capture.py)
- [`legacy_wrapper_capture.py`](legacy_wrapper_capture.py)

## Executable baseline and failure classification

- [`p0_cv32e40s_arch_differential.py`](p0_cv32e40s_arch_differential.py)
- [`p0_cv32e40s_fence_candidate.py`](p0_cv32e40s_fence_candidate.py)
- [`p0_cv32e40s_fence_control.py`](p0_cv32e40s_fence_control.py)
- [`p0_cv32e40s_historical_capture.py`](p0_cv32e40s_historical_capture.py)
- [`p0_cv32e40s_passive_rvfi.py`](p0_cv32e40s_passive_rvfi.py)
- [`p0_cv32e40s_public_overlay_generate.py`](p0_cv32e40s_public_overlay_generate.py)
- [`p0_cv32e40s_public_overlay_rvfi.py`](p0_cv32e40s_public_overlay_rvfi.py)
- [`p0_cv32e40s_response_control.py`](p0_cv32e40s_response_control.py)
- [`p0_cv32e40s_response_trace.py`](p0_cv32e40s_response_trace.py)
- [`p0_cv32e40s_wb_differential.py`](p0_cv32e40s_wb_differential.py)
- [`p0a_ahb_noelv_failure_receipt.py`](p0a_ahb_noelv_failure_receipt.py)
- [`p0a_ahb_synthetic_receipt.py`](p0a_ahb_synthetic_receipt.py)
- [`p0a_classic_wb_receipt.py`](p0a_classic_wb_receipt.py)
- [`p0a_classify_cv32e40s_failures.py`](p0a_classify_cv32e40s_failures.py)
- [`p0a_executable_corpus.py`](p0a_executable_corpus.py)
- [`p0a_executable_profile_matrix.py`](p0a_executable_profile_matrix.py)
- [`p0c_f03x_model_free_validate.py`](p0c_f03x_model_free_validate.py)
- [`p0c_ibex_validate_cli.py`](p0c_ibex_validate_cli.py)
- [`p0c_real_compile_failure_preservation_2026_12_13.py`](p0c_real_compile_failure_preservation_2026_12_13.py)
- [`p0c_repeat_existing_validation_2026_12_13.py`](p0c_repeat_existing_validation_2026_12_13.py)
- [`p0c_vexriscv_isolated_check.py`](p0c_vexriscv_isolated_check.py)
- [`p0c_vexriscv_validate_repeat.py`](p0c_vexriscv_validate_repeat.py)

## Directed behavioral qualification

- [`p1c_act_execution_oracle_audit.py`](p1c_act_execution_oracle_audit.py)
- [`p1c_act_isw_case_oracle.py`](p1c_act_isw_case_oracle.py)
- [`p1c_act_qualify_case.py`](p1c_act_qualify_case.py)
- [`p1c_act_saved_failure_replay.py`](p1c_act_saved_failure_replay.py)
- [`p1c_act_wait_qualify.py`](p1c_act_wait_qualify.py)
- [`p1c_cv32e40s_act_breadth.py`](p1c_cv32e40s_act_breadth.py)
- [`p1c_cv32e40s_high_region_lane.py`](p1c_cv32e40s_high_region_lane.py)
- [`p1c_cv32e40s_high_region_smoke.py`](p1c_cv32e40s_high_region_smoke.py)
- [`p1c_cv32e40s_read_lane_diagnostic.py`](p1c_cv32e40s_read_lane_diagnostic.py)
- [`p1c_cv32e40s_response_edges.py`](p1c_cv32e40s_response_edges.py)
- [`p1c_cv32e40s_t01_replay.py`](p1c_cv32e40s_t01_replay.py)
- [`p1c_cv32e40s_t01_reset.py`](p1c_cv32e40s_t01_reset.py)
- [`p1c_cv32e40s_write_high_byte.py`](p1c_cv32e40s_write_high_byte.py)
- [`p1c_pico_alu_raw_qualify.py`](p1c_pico_alu_raw_qualify.py)
- [`p1c_pico_control_small.py`](p1c_pico_control_small.py)
- [`p1c_pico_fetch_candidate.py`](p1c_pico_fetch_candidate.py)
- [`p1c_pico_subword_small_qualify.py`](p1c_pico_subword_small_qualify.py)
- [`p1c_selected_candidate_matrix.py`](p1c_selected_candidate_matrix.py)
- [`p1c_t01_fresh_candidate.py`](p1c_t01_fresh_candidate.py)
- [`p1c_t06_sail_body_oracle.py`](p1c_t06_sail_body_oracle.py)
- [`p1c_t09_fresh_candidate.py`](p1c_t09_fresh_candidate.py)
- [`p1d_cross_backend_directed.py`](p1d_cross_backend_directed.py)
- [`p1d_strict_cross_backend_directed.py`](p1d_strict_cross_backend_directed.py)

## Interface and mapping probes

- [`p2a_f03x_ghdl_ports.py`](p2a_f03x_ghdl_ports.py)
- [`p2a_neorv32_selected_generic_probe.py`](p2a_neorv32_selected_generic_probe.py)
- [`p2a_neorv32_xml_ports.py`](p2a_neorv32_xml_ports.py)
- [`p2a_neorv32_xml_type_followup.py`](p2a_neorv32_xml_type_followup.py)
- [`p2a_t02x_ghdl_ports.py`](p2a_t02x_ghdl_ports.py)
- [`p2c_f03x_typed_repeat.py`](p2c_f03x_typed_repeat.py)

## Selected response probes

- [`f03x_ack_response_probe.py`](f03x_ack_response_probe.py)
- [`f03x_data_response_probe.py`](f03x_data_response_probe.py)

## Integration final-job replay

- [`p4c_ahb_prepared_final_jobs.py`](p4c_ahb_prepared_final_jobs.py)
- [`p4c_ahb_stateful_final_jobs.py`](p4c_ahb_stateful_final_jobs.py)
- [`p4c_f03x_effective_job_manifest.py`](p4c_f03x_effective_job_manifest.py)
- [`p4c_f03x_typed_route_compare.py`](p4c_f03x_typed_route_compare.py)

Private helper modules live under `qualification/oracles/` and
`qualification/support/`; their original flat paths are compatibility
symlinks for source-pinned imports. Historical receipts retain their
original command, source hash, and outcome.
