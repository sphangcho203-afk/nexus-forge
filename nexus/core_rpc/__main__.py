from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from nexus.core_rpc.server import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="NEXUS core JSON-RPC server")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    args = parser.parse_args()
    asyncio.run(serve(args.workspace))


if __name__ == "__main__":
    main()
