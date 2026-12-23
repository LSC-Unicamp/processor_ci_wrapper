"""A fixture verdict cannot qualify a newly selected Wrapper candidate."""

from core.workflow.validation import _qualification_coverage


def test_validation_coverage_fails_closed_even_after_fixture_oracle_passes():
    coverage = _qualification_coverage(oracle_passed=True, oracle_id="pinned-oracle")

    assert coverage["qualification_status"] == "incomplete"
    assert coverage["fixture_oracle"] == {
        "status": "pass", "oracle_id": "pinned-oracle",
        "scope": "exact_pinned_fixture_only",
    }
    assert set(coverage["completed_suite"]) == {
        "selected_source_and_binding_integrity", "generated_candidate_compilation",
    }
    assert set(coverage["missing_suite"]) == {
        "candidate_route_protocol_behavior", "selected_core_execution_behavior",
    }
    assert set(coverage["required_suite"]) == set(coverage["completed_suite"] +
                                                   coverage["missing_suite"])
