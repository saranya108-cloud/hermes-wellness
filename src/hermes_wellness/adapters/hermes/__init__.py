"""Hermes Agent plugin entrypoint for Hermes Wellness (Phase 6)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Support loading directly from the repository tree (e.g., `hermes plugins doctor`)
# even before the package is installed into Hermes's virtualenv.
_SRC_ROOT = Path(__file__).resolve().parents[3]
if (_SRC_ROOT / "hermes_wellness").is_dir() and str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from hermes_wellness.adapters.hermes import schemas, tools  # noqa: E402

TOOLSET_NAME = "hermes_wellness"


def register(ctx: Any) -> None:
    """Register Hermes Wellness tools and bundled privacy/guardrail skill."""
    db_path = None
    if hasattr(ctx, "get_config"):
        configured = ctx.get_config("db_path", default="")
        if isinstance(configured, str) and configured.strip():
            db_path = configured.strip()

    factory = tools.make_default_service_factory(db_path=db_path)
    handlers = tools.build_handlers(factory)

    for schema in schemas.ALL_SCHEMAS:
        name = schema["name"]
        ctx.register_tool(
            name=name,
            toolset=TOOLSET_NAME,
            schema=schema,
            handler=handlers[name],
        )

    skill_path = Path(__file__).parent / "skills" / "wellness-tracker" / "SKILL.md"
    if skill_path.exists() and hasattr(ctx, "register_skill"):
        ctx.register_skill("wellness-tracker", skill_path)
