import sys

from nexus import entrypoint


def test_no_args_launches_interface_without_shell_setup_gate(monkeypatch):
    called = []
    monkeypatch.setattr(sys, "argv", ["nexus"])
    monkeypatch.setattr(entrypoint, "_candidate_ui_binaries", lambda: [])
    import nexus.tui
    monkeypatch.setattr(nexus.tui, "run_tui", lambda: called.append("ui"))
    entrypoint.main()
    assert called == ["ui"]


def test_first_run_is_not_accepted_by_entrypoint(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["nexus"])
    monkeypatch.setattr(entrypoint, "_candidate_ui_binaries", lambda: [])
    import nexus.tui
    monkeypatch.setattr(nexus.tui, "run_tui", lambda: None)
    entrypoint.main()
    assert not hasattr(entrypoint, "run_setup")
