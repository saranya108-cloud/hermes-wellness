"""Phase 5 unit tests: factual summaries and Markdown/CSV/JSON downloads."""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from hermes_wellness.core.downloads import PRIVACY_DOWNLOAD_NOTICE
from hermes_wellness.core.models import (
    EntrySource,
    EventType,
    FieldDefinition,
    FieldType,
    LogItem,
    TimePrecision,
    TrackingPattern,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.storage.sqlite_store import SQLiteWellnessStore


class TestReportingAndExports(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.store = SQLiteWellnessStore(self.tmp / "wellness.db")
        self.store.initialize()
        self.service = WellnessService(self.store)

        # Synthetic 30-day dataset across Episode, Measurement, and Activity patterns
        self.migraine = self.service.create_area(
            "Migraine",
            TrackingPattern.EPISODE,
            fields=[
                FieldDefinition(
                    name="pain_scale",
                    field_type=FieldType.SCALE,
                    min_value=1,
                    max_value=10,
                    opt_in=True,
                )
            ],
        )
        self.bp = self.service.create_area(
            "Blood Pressure",
            TrackingPattern.MEASUREMENT,
            default_unit="mmHg",
        )
        self.exercise = self.service.create_area(
            "Exercise",
            TrackingPattern.ACTIVITY_LOG,
        )
        self.back = self.service.create_area(
            "Lower-back pain",
            TrackingPattern.ACTIVITY_LOG,
            fields=[
                FieldDefinition(
                    name="pain_scale",
                    field_type=FieldType.SCALE,
                    min_value=1,
                    max_value=10,
                    opt_in=True,
                )
            ],
        )

        # Migraine #1: closed with exact end time, attached med, opt-in pain scale
        m1 = self.service.log_statement(
            "Synthetic migraine #1 started at 9am, pain 7, took MedAlpha at 9:15am.",
            [
                LogItem(
                    area="Migraine",
                    started_at="2026-11-02T09:00:00+00:00",
                    values={"pain_scale": 7},
                    notes="User wondered about bright screen glare.",
                ),
                LogItem(
                    area="Migraine",
                    event_type=EventType.MEDICATION,
                    medication_name="MedAlpha",
                    taken_at="2026-11-02T09:15:00+00:00",
                ),
            ],
            source=EntrySource.HERMES_CHAT,
            now_utc=datetime(2026, 11, 2, 9, 20, tzinfo=timezone.utc),
        ).entries[0]
        self.service.close_episode(
            m1.id,
            ended_at="2026-11-02T13:30:00+00:00",
            end_precision=TimePrecision.EXACT,
        )
        # Apply a revision so JSON export includes revision history
        self.service.correct_entry(
            m1.id,
            updates={"values": {"pain_scale": 8}},
            reason="Adjusted synthetic pain score",
        )

        # Migraine #2: closed with explicit unknown end time (tests completeness note)
        m2 = self.service.log_statement(
            "Synthetic migraine #2 started on Nov 18.",
            [LogItem(area="Migraine", started_at="2026-11-18T15:00:00+00:00")],
            now_utc=datetime(2026, 11, 18, 15, 5, tzinfo=timezone.utc),
        ).entries[0]
        self.service.close_episode(m2.id, end_precision=TimePrecision.UNKNOWN)

        # BP measurement
        self.service.log_statement(
            "Synthetic BP 118/76 at 8am.",
            [
                LogItem(
                    area="Blood Pressure",
                    started_at="2026-11-10T08:00:00+00:00",
                    values={"reading": "118/76"},
                )
            ],
        )

        # Multi-category linked statement (Exercise + Lower-back pain)
        self.service.log_statement(
            "Synthetic 25-minute walk, lower back was a 4 afterward.",
            [
                LogItem(
                    area="Exercise",
                    started_at="2026-11-20T17:00:00+00:00",
                    values={"duration_minutes": 25},
                ),
                LogItem(
                    area="Lower-back pain",
                    started_at="2026-11-20T17:30:00+00:00",
                    values={"pain_scale": 4},
                ),
            ],
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_monthly_summary_facts_completeness_and_non_causal_links(self) -> None:
        summary = self.service.build_summary(
            start_iso="2026-11-01T00:00:00+00:00",
            end_iso="2026-11-30T23:59:59+00:00",
        )
        by_name = {a.area_name: a for a in summary.areas}
        mig = by_name["Migraine"]

        self.assertEqual(mig.episode_count, 2)
        self.assertEqual(mig.monthly_counts, {"2026-11": 2})
        self.assertEqual(mig.unknown_end_count, 1)
        self.assertEqual(mig.episodes[0].duration_minutes, 270)  # 4h 30m
        self.assertEqual(mig.episodes[0].medications[0]["medication_name"], "MedAlpha")
        self.assertIsNone(mig.episodes[1].duration_minutes)

        # Completeness note calls out unknown end time
        self.assertTrue(
            any("unknown end time" in note for note in summary.completeness_notes)
        )
        # Non-causal co-occurrence captured cleanly
        self.assertEqual(len(summary.linked_co_occurrences), 1)
        self.assertEqual(summary.linked_co_occurrences[0]["kind"], "related_to")

        md = self.service.render_summary_markdown(
            start_iso="2026-11-01T00:00:00+00:00",
            end_iso="2026-11-30T23:59:59+00:00",
        )
        self.assertIn("2026-11: 2", md)
        self.assertIn("MedAlpha", md)
        self.assertIn("4h 30m", md)
        self.assertIn("associations only, not proven causes", md)
        self.assertIn("not a medical diagnosis", md.lower())

    def test_markdown_csv_and_lossless_json_downloads(self) -> None:
        md_res = self.service.download_data(fmt="md", output_path=self.tmp / "out.md")
        self.assertEqual(md_res.notice, PRIVACY_DOWNLOAD_NOTICE)
        self.assertTrue(md_res.output_path.exists())
        self.assertIn("# Personal Wellness Summary", md_res.output_path.read_text())

        csv_res = self.service.download_data(fmt="csv", output_path=self.tmp / "out.csv")
        self.assertEqual(csv_res.entry_count, 6)
        rows = list(csv.DictReader(io.StringIO(csv_res.output_path.read_text())))
        self.assertEqual(len(rows), 6)
        self.assertIn("original_statement", rows[0])
        self.assertTrue(any(r["area_name"] == "Blood Pressure" and r["unit"] == "mmHg" for r in rows))

        json_res = self.service.download_data(fmt="json", output_path=self.tmp / "out.json")
        data = json.loads(json_res.output_path.read_text())
        self.assertEqual(data["export_version"], 1)
        self.assertEqual(data["privacy_notice"], PRIVACY_DOWNLOAD_NOTICE)
        self.assertEqual(len(data["wellness_areas"]), 4)
        self.assertEqual(len(data["entries"]), 6)
        self.assertEqual(len(data["relationships"]), 1)
        # Revisions include episode close + pain scale correction + unknown close
        self.assertGreaterEqual(len(data["revisions"]), 3)

    def test_duplicate_co_occurrence_links_collapsed_in_summary(self) -> None:
        from hermes_wellness.core.models import Relationship, RelationshipKind

        profile = self.service.get_profile()
        entries = self.store.list_entries(profile.id)
        ex_entry = next(e for e in entries if e.area_id == self.exercise.id)
        back_entry = next(e for e in entries if e.area_id == self.back.id)

        # Add a duplicate reverse relationship for the exact same pair
        self.store.create_relationship(
            Relationship(
                source_entry_id=back_entry.id,
                target_entry_id=ex_entry.id,
                kind=RelationshipKind.RELATED_TO,
                note="Duplicate reverse link",
            )
        )
        summary = self.service.build_summary(
            start_iso="2026-11-01T00:00:00+00:00",
            end_iso="2026-11-30T23:59:59+00:00",
        )
        self.assertEqual(len(summary.linked_co_occurrences), 1)


if __name__ == "__main__":
    unittest.main()
