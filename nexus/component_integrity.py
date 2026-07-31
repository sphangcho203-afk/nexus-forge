from __future__ import annotations

import hashlib
import json
from typing import Any

from nexus import __version__
from nexus.build_info import COMPONENT_CONTRACT, PROTOCOL_VERSION
from nexus.tui.commands import COMMAND_SPECS

# This schema fingerprint is derived from the canonical command contract.  The
# native client embeds the same value.  A mismatched client must not start,
# because otherwise commands can be advertised by the core without a matching
# handler in the interface.
def command_schema_payload() -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "takes_argument": spec.takes_argument,
            "argument_hint": spec.argument_hint,
            "aliases": list(spec.aliases),
            "category": spec.category,
        }
        for spec in COMMAND_SPECS
    ]


def command_schema_hash() -> str:
    raw = json.dumps(
        command_schema_payload(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


RELEASE_VERSION = __version__
COMMAND_SCHEMA = command_schema_hash()


def client_initialize_params(name: str = "nexus-ui", version: str = RELEASE_VERSION) -> dict[str, Any]:
    """Return the exact initialization contract used by native/test clients."""
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "client": {
            "name": name,
            "version": version,
            "commandSchema": COMMAND_SCHEMA,
            "componentContract": COMPONENT_CONTRACT,
        },
    }
