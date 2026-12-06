"""Root Hermes Agent plugin shim delegating to hermes_wellness.adapters.hermes."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_SRC_DIR = Path(__file__).resolve().parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from hermes_wellness.adapters.hermes import register as _register  # noqa: E402


def register(ctx: Any) -> None:
    """Delegate plugin registration to the Hermes adapter package."""
    _register(ctx)
