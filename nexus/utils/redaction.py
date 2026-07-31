from __future__ import annotations

import re

_SECRET_NAMES = r"api[_-]?key|access[_-]?token|refresh[_-]?token|token|authorization|password|secret"
_QUOTED_VALUE = re.compile(
    rf'''(?ix)
    (["']?(?:{_SECRET_NAMES})["']?\s*[:=]\s*)
    (["'])
    .*?
    \2
    '''
)
_UNQUOTED_VALUE = re.compile(
    rf'''(?ix)
    (\b(?:{_SECRET_NAMES})\b\s*[:=]\s*)
    ([^\r\n,;}}]+)
    '''
)
_TOKEN_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\b[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\b"),
)


def redact(value: str) -> str:
    out = _QUOTED_VALUE.sub(lambda match: f'{match.group(1)}{match.group(2)}[REDACTED]{match.group(2)}', value)
    out = _UNQUOTED_VALUE.sub(lambda match: f"{match.group(1)}[REDACTED]", out)
    for pattern in _TOKEN_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    return out
