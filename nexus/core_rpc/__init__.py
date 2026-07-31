"""Versioned stdio JSON-RPC server for the NEXUS FORGE user interface."""

from nexus.core_rpc.protocol import PROTOCOL_VERSION
from nexus.core_rpc.server import NexusCoreServer, serve

__all__ = ["PROTOCOL_VERSION", "NexusCoreServer", "serve"]
