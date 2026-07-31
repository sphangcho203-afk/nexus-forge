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


def test_unexpected_native_exit_opens_recovery_surface(tmp_path, monkeypatch):
    from types import SimpleNamespace

    binary = tmp_path / "nexus-ui"
    binary.write_text("stub", encoding="utf-8")
    binary.chmod(0o755)
    monkeypatch.setattr(entrypoint, "_candidate_ui_binaries", lambda: [binary])
    monkeypatch.setattr(
        entrypoint,
        "component_report",
        lambda _candidates: SimpleNamespace(
            active_native=str(binary),
            status="verified",
            core_version="0.5.0-alpha.32",
            native_candidates=[],
        ),
    )
    monkeypatch.setattr(entrypoint.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=9))
    status, detail = entrypoint._launch_forge_ui()
    assert status == "fallback"
    assert "recovery surface" in detail.lower()
    assert entrypoint.os.environ["NEXUS_NATIVE_FALLBACK"] == "1"
