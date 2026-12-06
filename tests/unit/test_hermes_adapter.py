"""Phase 6 unit tests: Hermes plugin adapter registration, tools, and privacy guardrails."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from hermes_wellness.adapters.hermes import register
from hermes_wellness.adapters.hermes.schemas import ALL_SCHEMAS


class _FakeHermesContext:
    def __init__(self, db_path: Path) -> None:
        self._config = {"db_path": str(db_path)}
        self.tools: dict[str, dict[str, Any]] = {}
        self.skills: dict[str, Path] = {}

    def get_config(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def register_tool(
        self, *, name: str, toolset: str, schema: dict[str, Any], handler: Any
    ) -> None:
        self.tools[name] = {
            "toolset": toolset,
            "schema": schema,
            "handler": handler,
        }

    def register_skill(self, name: str, path: Path) -> None:
        self.skills[name] = Path(path)


class TestHermesAdapter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.ctx = _FakeHermesContext(self.tmp / "hermes-plugin-test.db")
        register(self.ctx)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _call(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = self.ctx.tools[tool_name]["handler"]
        raw = handler(args, task_id="synthetic-session-1")
        self.assertIsInstance(raw, str)
        return json.loads(raw)

    def test_register_wires_all_tools_and_privacy_skill(self) -> None:
        expected_names = {s["name"] for s in ALL_SCHEMAS}
        self.assertEqual(set(self.ctx.tools.keys()), expected_names)

        self.assertIn("wellness-tracker", self.ctx.skills)
        skill_text = self.ctx.skills["wellness-tracker"].read_text(encoding="utf-8")
        self.assertIn("MEMORY.md", skill_text)
        self.assertIn("NEVER copy raw wellness entries", skill_text)
        self.assertIn("hard-delete", skill_text)
        self.assertIn("emergency", skill_text.lower())

        # Adapter tools must not bypass Core with direct sqlite3 imports
        tools_src = (
            Path(__file__).resolve().parents[2]
            / "src"
            / "hermes_wellness"
            / "adapters"
            / "hermes"
            / "tools.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("import sqlite3", tools_src)

    def test_synthetic_end_to_end_hermes_tool_flow(self) -> None:
        # 1. Create user-defined Migraine area with opt-in pain scale + 6h check-in
        created = self._call(
            "wellness_manage_area",
            {
                "action": "create",
                "name": "Migraine",
                "pattern": "episode",
                "opt_in_pain_scale": True,
                "check_in_interval_minutes": 360,
            },
        )
        self.assertTrue(created["ok"])

        # 2. Missing med time -> deterministic needs_clarification (nothing written)
        clar = self._call(
            "wellness_log",
            {
                "original_statement": "Took MedGamma for migraine.",
                "items": [
                    {
                        "area": "Migraine",
                        "event_type": "medication",
                        "medication_name": "MedGamma",
                    }
                ],
            },
        )
        self.assertFalse(clar["ok"])
        self.assertEqual(clar["status"], "needs_clarification")
        self.assertIn("What time did you take MedGamma?", clar["clarification_question"])

        # 3. Clear episode + med -> saved immediately with receipt
        logged = self._call(
            "wellness_log",
            {
                "original_statement": "Migraine started at 2pm, took MedGamma at 2:10pm.",
                "items": [
                    {"area": "Migraine", "started_at": "2026-11-10T14:00:00+00:00"},
                    {
                        "area": "Migraine",
                        "event_type": "medication",
                        "medication_name": "MedGamma",
                        "taken_at": "2026-11-10T14:10:00+00:00",
                    },
                ],
            },
        )
        self.assertTrue(logged["ok"])
        ep_id = logged["entry_ids"][0]

        # 4. Close episode without end time -> asks "What time did it end?"
        close_missing = self._call("wellness_close_episode", {"area": "Migraine"})
        self.assertFalse(close_missing["ok"])
        self.assertEqual(close_missing["clarification_question"], "What time did it end?")

        # 5. Close episode with explicit time -> saved
        closed = self._call(
            "wellness_close_episode",
            {
                "episode_id": ep_id,
                "ended_at": "2026-11-10T18:00:00+00:00",
                "end_precision": "exact",
            },
        )
        self.assertTrue(closed["ok"])

        # 6. Factual medication elapsed query
        med = self._call("wellness_med_elapsed", {"medication_name": "MedGamma"})
        self.assertTrue(med["ok"])
        self.assertTrue(med["found"])
        self.assertNotIn("safe_to_take", med)

        # 7. Scoped summary & local export
        summary = self._call("wellness_summary", {"area": "Migraine"})
        self.assertTrue(summary["ok"])
        self.assertIn("2026-11: 1", summary["summary_markdown"])

        exp_path = self.tmp / "hermes-export.json"
        exp = self._call(
            "wellness_export",
            {"format": "json", "output_path": str(exp_path)},
        )
        self.assertTrue(exp["ok"])
        self.assertTrue(exp_path.exists())
        self.assertIn("sensitive personal wellness", exp["privacy_notice"].lower())

        # 8. Quiet hours + reminders evaluation
        qh = self._call(
            "wellness_reminders",
            {
                "action": "set_quiet_hours",
                "enabled": True,
                "start_time": "22:00",
                "end_time": "07:00",
                "timezone": "UTC",
            },
        )
        self.assertTrue(qh["ok"])
        ev = self._call("wellness_reminders", {"action": "evaluate"})
        self.assertTrue(ev["ok"])
        self.assertEqual(ev["alerts"], [])

        # 9. Soft-delete informs user of hard-delete option; purge removes permanently
        soft_del = self._call(
            "wellness_delete_entry", {"action": "delete", "entry_id": ep_id}
        )
        self.assertTrue(soft_del["ok"])
        self.assertIn("hard-delete", soft_del["receipt"].lower())

        purged = self._call(
            "wellness_delete_entry", {"action": "purge", "entry_id": ep_id}
        )
        self.assertTrue(purged["ok"])

    def test_v011_area_update_per_item_clarification_and_structured_dose(self) -> None:
        # 1. Create an activity_log area with no reminders, then update it to add scheduled times
        self._call(
            "wellness_manage_area",
            {"action": "create", "name": "Exercise", "pattern": "activity_log"},
        )
        updated = self._call(
            "wellness_manage_area",
            {
                "action": "update",
                "name": "Exercise",
                "scheduled_times": ["09:00", "17:00"],
            },
        )
        self.assertTrue(updated["ok"])
        self.assertEqual(
            updated["area"]["reminder_schedule"]["scheduled_times"], ["09:00", "17:00"]
        )
        self.assertTrue(updated["area"]["reminder_schedule"]["enabled"])

        # 2. Multi-item batch where item 1 is valid and item 2 is missing area -> per-item clarification
        self._call(
            "wellness_manage_area",
            {"action": "create", "name": "Migraine", "pattern": "episode"},
        )
        batch_clar = self._call(
            "wellness_log",
            {
                "original_statement": "Walked 20 min and logged something else.",
                "items": [
                    {"area": "Exercise", "started_at": "2026-11-12T08:00:00+00:00"},
                    {"started_at": "2026-11-12T08:30:00+00:00"},
                ],
            },
        )
        self.assertFalse(batch_clar["ok"])
        self.assertEqual(batch_clar["status"], "needs_clarification")
        self.assertEqual(len(batch_clar["clarifications"]), 1)
        self.assertEqual(batch_clar["clarifications"][0]["item_index"], 2)
        self.assertIn("Item 2", batch_clar["clarification_question"])

        # 3. Structured factual dose_amount + dose_unit on medication entries (zero dosing advice)
        self._call(
            "wellness_log",
            {
                "original_statement": "Synthetic migraine + two doses of MedDelta.",
                "items": [
                    {"area": "Migraine", "started_at": "2026-11-12T10:00:00+00:00"},
                    {
                        "area": "Migraine",
                        "event_type": "medication",
                        "medication_name": "MedDelta",
                        "taken_at": "2026-11-12T10:15:00+00:00",
                        "dose_amount": 1,
                        "dose_unit": "tablet",
                    },
                    {
                        "area": "Migraine",
                        "event_type": "medication",
                        "medication_name": "MedDelta",
                        "taken_at": "2026-11-12T12:15:00+00:00",
                        "dose_amount": 1,
                        "dose_unit": "tablet",
                    },
                ],
            },
        )
        med_info = self._call("wellness_med_elapsed", {"medication_name": "MedDelta"})
        self.assertTrue(med_info["ok"])
        self.assertEqual(med_info["dose_amount"], 1)
        self.assertEqual(med_info["dose_unit"], "tablet")
        self.assertEqual(med_info["episode_dose_count"], 2)
        self.assertNotIn("max_dose", med_info)

        summary = self._call("wellness_summary", {"area": "Migraine"})
        self.assertIn("MedDelta (1 tablet) at 2026-11-12T10:15:00+00:00", summary["summary_markdown"])


if __name__ == "__main__":
    unittest.main()
