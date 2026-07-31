from __future__ import annotations

from nexus.runtime.conversation import conversation_payload, conversation_slice, provider_history
from nexus.sessions.models import Session, SessionEvent


def _session() -> Session:
    session = Session(task="conversation", provider="mock", model="nexus-mock")
    session.events.extend(
        [
            SessionEvent(type="user_message", data={"content": "first question"}),
            SessionEvent(type="tool_started", data={"name": "read_file", "arguments": {"path": "secret.py"}}),
            SessionEvent(type="assistant_message", data={"content": "first answer"}),
            SessionEvent(type="user_message", data={"content": "follow-up question"}),
        ]
    )
    return session


def test_conversation_slice_excludes_internal_events_and_current_user() -> None:
    sliced = conversation_slice(_session(), exclude_last_user=True)
    assert [(item.role, item.content) for item in sliced.messages] == [
        ("user", "first question"),
        ("assistant", "first answer"),
    ]


def test_provider_history_preserves_multi_turn_context_once() -> None:
    messages = provider_history(
        _session(),
        system_prompt="system",
        current_user="follow-up question",
        attached_context="attached context",
    )
    assert [(item.role, item.content) for item in messages] == [
        ("system", "system"),
        ("user", "first question"),
        ("assistant", "first answer"),
        ("system", "attached context"),
        ("user", "follow-up question"),
    ]


def test_conversation_history_is_bounded_and_reports_omissions() -> None:
    session = Session(task="bounded", provider="mock", model="nexus-mock")
    for index in range(12):
        session.events.append(SessionEvent(type="user_message", data={"content": f"question-{index}"}))
        session.events.append(SessionEvent(type="assistant_message", data={"content": f"answer-{index}"}))
    sliced = conversation_slice(session, max_messages=6, max_characters=10_000)
    assert len(sliced.messages) == 6
    assert sliced.omitted == 18
    assert sliced.messages[0].content == "question-9"
    assert sliced.messages[-1].content == "answer-11"


def test_resume_payload_returns_user_and_assistant_messages() -> None:
    payload = conversation_payload(_session(), exclude_last_user=False)
    assert payload[-1] == {"role": "user", "content": "follow-up question"}
    assert all(item["role"] in {"user", "assistant"} for item in payload)
