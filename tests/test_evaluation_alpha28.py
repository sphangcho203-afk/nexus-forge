from nexus.runtime.evaluation import EVALUATION_PROTOCOL, run_evaluation


def test_deterministic_control_evaluation_passes():
    report = run_evaluation()
    payload = report.to_dict()
    assert payload["protocol"] == EVALUATION_PROTOCOL
    assert payload["failed"] == 0
    assert payload["passed"] == payload["total"] >= 8
    assert payload["score"] == 1.0
    assert "external model" in payload["boundary"]
