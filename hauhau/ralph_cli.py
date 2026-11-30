"""The `ralph` command: same runtime as hauhau, Ralph as the agent name."""

from __future__ import annotations

import os


def main(argv: list[str] | None = None) -> int:
    os.environ["HAUHAU_PERSONA"] = "ralph"
    from .cli import main as cli_main

    return cli_main(argv)
