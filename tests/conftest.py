from __future__ import annotations

import os
from pathlib import Path


def pytest_configure() -> None:
    root = Path(__file__).resolve().parents[1]
    existing = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = str(root) if not existing else f"{root}{os.pathsep}{existing}"
