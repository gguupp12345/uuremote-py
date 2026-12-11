"""Entry point: ``python -m uuremote`` or the ``uu-api`` console script."""

from __future__ import annotations

import os

import uvicorn

from .api import create_app


def main() -> None:
    host = os.environ.get("UU_HOST", "127.0.0.1")
    port = int(os.environ.get("UU_PORT", "8848"))
    uvicorn.run(create_app(), host=host, port=port, log_level=os.environ.get("UU_LOG", "info"))


if __name__ == "__main__":
    main()
