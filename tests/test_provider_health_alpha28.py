from nexus.providers.health import FailureCategory, ProviderHealthRegistry, ProviderState, classify_failure


def test_failure_classification_and_cooldown():
    assert classify_failure("You've hit your usage limit") is FailureCategory.QUOTA
    registry = ProviderHealthRegistry()
    row = registry.failure("codex", "usage limit")
    assert row.state is ProviderState.QUOTA_LIMITED
    assert row.available() is False
    restored = registry.restore("codex")
    assert restored.available() is True


def test_success_resets_failure_state():
    registry = ProviderHealthRegistry()
    registry.failure("openai", "connection refused")
    record = registry.success("openai", capabilities={"tools": True})
    assert record.state is ProviderState.ACTIVE
    assert record.consecutive_failures == 0
    assert record.capabilities["tools"] is True
