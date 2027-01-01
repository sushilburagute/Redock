"""Writes the API description that the interface's types are generated from.

Run `uv run python -m redock.openapi` after changing a route.
"""

import json
from pathlib import Path

from redock.app import build_api

CONTRACT = Path(__file__).parents[2] / "contracts" / "openapi.json"


def describe() -> str:
    return json.dumps(build_api().openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(describe(), encoding="utf-8", newline="\n")
