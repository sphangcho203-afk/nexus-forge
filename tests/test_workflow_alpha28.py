import pytest

from nexus.runtime.workflow import DurableWorkflow, NodeStatus, WorkflowConflict, WorkflowNode


def test_workflow_dependencies_retry_and_completion():
    flow = DurableWorkflow.from_plan({"workstreams": [
        {"id": "W01", "title": "Inspect", "objective": "Map code", "owner": "explorer"},
        {"id": "W02", "title": "Change", "objective": "Implement", "owner": "coding", "dependencies": ["W01"], "write_scopes": ["src"]},
        {"id": "W03", "title": "Verify", "objective": "Test", "owner": "test-engineer", "dependencies": ["W02"]},
    ]}, concurrency=2)
    assert [node.id for node in flow.ready()] == ["W01"]
    flow.start("W01")
    flow.complete("W01", evidence_ids=["E01"], verified=True)
    assert [node.id for node in flow.ready()] == ["W02"]
    flow.start("W02")
    flow.fail("W02", "temporary", retryable=True)
    assert flow.get("W02").status is NodeStatus.READY
    flow.start("W02")
    flow.complete("W02", evidence_ids=["E02"])
    flow.start("W03")
    flow.complete("W03", evidence_ids=["E03"], verified=True)
    assert flow.snapshot.completed is True


def test_write_scope_lock_prevents_conflicting_parallel_nodes():
    flow = DurableWorkflow.from_plan({"workstreams": [
        {"id": "W01", "objective": "A", "write_scopes": ["src"]},
        {"id": "W02", "objective": "B", "write_scopes": ["src"]},
    ]}, concurrency=2)
    flow.start("W01")
    with pytest.raises(WorkflowConflict):
        flow.start("W02")


def test_missing_dependency_rejected():
    with pytest.raises(WorkflowConflict):
        DurableWorkflow.from_plan({"workstreams": [{"id": "W01", "objective": "A", "dependencies": ["NOPE"]}]})


def test_workflow_snapshot_round_trip_preserves_resume_state():
    flow = DurableWorkflow(
        [
            WorkflowNode("W01", "Inspect", "Inspect", write_scopes=("src",)),
            WorkflowNode("W02", "Verify", "Verify", dependencies=("W01",)),
        ],
        concurrency=2,
    )
    flow.start("W01", agent="explorer")
    payload = flow.snapshot.to_dict()
    restored = DurableWorkflow.from_snapshot(payload, concurrency=2)
    assert restored.get("W01").status is NodeStatus.RUNNING
    assert restored.snapshot.active_agents == {"explorer": "W01"}
    assert restored.snapshot.write_locks == {"src": "W01"}
    restored.complete("W01", evidence_ids=["E1"], verified=True)
    assert [node.id for node in restored.ready()] == ["W02"]
