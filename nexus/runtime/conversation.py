from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from nexus.providers.base import Message
from nexus.sessions.models import Session, SessionEvent


@dataclass(frozen=True, slots=True)
class ConversationSlice:
    messages: tuple[Message, ...]
    omitted: int = 0
    characters: int = 0


def _event_message(event: SessionEvent) -> Message | None:
    content = str(event.data.get("content") or "").strip()
    if not content:
        return None
    if event.type == "user_message":
        return Message("user", content)
    if event.type in {"assistant_message", "final"}:
        return Message("assistant", content)
    return None


def conversation_slice(
    session: Session,
    *,
    max_messages: int = 16,
    max_characters: int = 24_000,
    exclude_last_user: bool = False,
) -> ConversationSlice:
    """Return a bounded, ordered provider-ready chat history.

    Internal tool and lifecycle events never enter model chat history. This keeps
    session continuity useful without feeding the provider a transcript of the
    agent implementation itself.
    """
    extracted = [message for event in session.events if (message := _event_message(event)) is not None]
    if exclude_last_user and extracted and extracted[-1].role == "user":
        extracted = extracted[:-1]

    kept: list[Message] = []
    characters = 0
    for message in reversed(extracted):
        size = len(message.content)
        if kept and (len(kept) >= max_messages or characters + size > max_characters):
            break
        if not kept and size > max_characters:
            content = message.content[-max_characters:]
            kept.append(Message(message.role, content))
            characters = len(content)
            break
        kept.append(message)
        characters += size
    kept.reverse()
    return ConversationSlice(tuple(kept), omitted=max(0, len(extracted) - len(kept)), characters=characters)


def provider_history(
    session: Session,
    *,
    system_prompt: str,
    current_user: str,
    max_messages: int = 16,
    max_characters: int = 24_000,
    attached_context: str = "",
) -> list[Message]:
    history = [Message("system", system_prompt)]
    sliced = conversation_slice(
        session,
        max_messages=max_messages,
        max_characters=max_characters,
        exclude_last_user=True,
    )
    if sliced.omitted:
        history.append(
            Message(
                "system",
                f"Earlier conversation was compacted locally; {sliced.omitted} older message(s) were omitted.",
            )
        )
    history.extend(sliced.messages)
    if attached_context:
        history.append(Message("system", attached_context))
    history.append(Message("user", current_user))
    return history


def conversation_payload(
    session: Session,
    *,
    exclude_last_user: bool = True,
    max_messages: int = 16,
    max_characters: int = 24_000,
) -> list[dict[str, str]]:
    sliced = conversation_slice(
        session,
        exclude_last_user=exclude_last_user,
        max_messages=max_messages,
        max_characters=max_characters,
    )
    return [{"role": message.role, "content": message.content} for message in sliced.messages]
