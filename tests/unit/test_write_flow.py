"""Phase 3 unit tests: save-when-clear, clarification, episodes, meds, links, revisions, and deletion."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from hermes_wellness.core.models import (
    EntrySource,
    EpisodeStatus,
    EventType,
    FieldDefinition,
    FieldType,
    LogItem,
    RelationshipKind,
    ReminderSchedule,
    TimePrecision,
    TrackingPattern,
    WriteStatus,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.storage.sqlite_store import SQLiteWellnessStore


class TestWriteFlowAndRevisions(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.store = SQLiteWellnessStore(Path(self._tmpdir.name) / "wellness.db")
        self.store.initialize()
        self.service = WellnessService(self.store)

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
            reminder_schedule=ReminderSchedule(
                enabled=True, check_in_interval_minutes=360
            ),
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
        self.exercise = self.service.create_area(
            "Exercise",
            TrackingPattern.ACTIVITY_LOG,
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_save_when_clear_migraine_and_attached_medication(self) -> None:
        now = datetime(2026, 11, 10, 14, 30, tzinfo=timezone.utc)
        res = self.service.log_statement(
            "Migraine started at 2pm, took SampleMed at 2:15pm.",
            [
                LogItem(
                    area="Migraine",
                    started_at="2026-11-10T14:00:00+00:00",
                ),
                LogItem(
                    area="Migraine",
                    event_type=EventType.MEDICATION,
                    medication_name="SampleMed",
                    taken_at="2026-11-10T14:15:00+00:00",
                ),
            ],
            source=EntrySource.HERMES_CHAT,
            now_utc=now,
        )

        self.assertEqual(res.status, WriteStatus.SAVED)
        self.assertEqual(len(res.entries), 2)
        ep, med = res.entries
        self.assertEqual(ep.episode_status, EpisodeStatus.ACTIVE)
        self.assertEqual(ep.values, {})  # opt-in pain scale omitted cleanly
        self.assertEqual(med.episode_id, ep.id)
        self.assertIn("Saved:", res.receipt)

        # Factual medication elapsed-time query (no dosing advice)
        elapsed = self.service.medication_elapsed_time(
            "SampleMed",
            now_utc=datetime(2026, 11, 10, 17, 45, tzinfo=timezone.utc),
        )
        self.assertIsNotNone(elapsed)
        assert elapsed is not None
        self.assertEqual(elapsed["elapsed_minutes"], 210)
        self.assertEqual(elapsed["elapsed_human"], "3h 30m")
        self.assertEqual(elapsed["episode_id"], ep.id)
        self.assertNotIn("safe_to_take", elapsed)

        meds = self.service.list_episode_medications(ep.id)
        self.assertEqual([m.id for m in meds], [med.id])

    def test_deterministic_clarification_when_med_time_missing(self) -> None:
        res = self.service.log_statement(
            "I took SampleMed for my migraine.",
            [
                LogItem(
                    area="Migraine",
                    event_type=EventType.MEDICATION,
                    medication_name="SampleMed",
                    taken_at=None,
                )
            ],
            source=EntrySource.HERMES_CHAT,
        )
        self.assertEqual(res.status, WriteStatus.NEEDS_CLARIFICATION)
        self.assertEqual(res.missing_fields, ["taken_at"])
        self.assertIn("What time did you take SampleMed?", res.clarification_question or "")
        # Nothing written when clarification is needed
        profile = self.service.get_profile()
        self.assertEqual(self.store.list_entries(profile.id), [])

    def test_close_episode_requires_end_time_or_explicit_unknown(self) -> None:
        start_res = self.service.log_statement(
            "Migraine started at 10am.",
            [LogItem(area="Migraine", started_at="2026-11-10T10:00:00+00:00")],
            now_utc=datetime(2026, 11, 10, 10, 15, tzinfo=timezone.utc),
        )
        ep = start_res.entries[0]

        # Missing end time -> asks "What time did it end?"
        missing = self.service.close_episode(ep.id)
        self.assertEqual(missing.status, WriteStatus.NEEDS_CLARIFICATION)
        self.assertEqual(missing.missing_fields, ["ended_at"])
        self.assertEqual(missing.clarification_question, "What time did it end?")
        self.assertEqual(len(self.service.list_active_episodes(self.migraine.id)), 1)

        # Approximate end time succeeds and cancels active episode reminders
        closed = self.service.close_episode(
            ep.id,
            ended_at="2026-11-10T16:00:00+00:00",
            end_precision=TimePrecision.APPROXIMATE,
            source=EntrySource.HERMES_CHAT,
        )
        self.assertEqual(closed.status, WriteStatus.SAVED)
        self.assertEqual(closed.entries[0].episode_status, EpisodeStatus.ENDED)
        self.assertEqual(closed.entries[0].end_precision, TimePrecision.APPROXIMATE)
        self.assertEqual(self.service.list_active_episodes(self.migraine.id), [])

        # Explicit unknown end time is also representable
        ep2 = self.service.log_statement(
            "Another synthetic migraine.",
            [LogItem(area="Migraine", started_at="2026-11-12T08:00:00+00:00")],
        ).entries[0]
        unknown_close = self.service.close_episode(
            ep2.id, end_precision=TimePrecision.UNKNOWN
        )
        self.assertEqual(unknown_close.status, WriteStatus.SAVED)
        self.assertIsNone(unknown_close.entries[0].ended_at)
        self.assertEqual(unknown_close.entries[0].end_precision, TimePrecision.UNKNOWN)

    def test_linked_multi_category_entries_without_causality(self) -> None:
        stmt = "Walked 30 minutes at 1pm, lower back was a 5 afterward."
        res = self.service.log_statement(
            stmt,
            [
                LogItem(
                    area="Exercise",
                    started_at="2026-11-11T13:00:00+00:00",
                    values={"duration_minutes": 30},
                ),
                LogItem(
                    area="Lower-back pain",
                    started_at="2026-11-11T13:35:00+00:00",
                    values={"pain_scale": 5},
                ),
            ],
            source=EntrySource.HERMES_CHAT,
        )
        self.assertEqual(res.status, WriteStatus.SAVED)
        self.assertEqual(len(res.entries), 2)
        self.assertEqual(len(res.relationships), 1)
        self.assertEqual(res.relationships[0].kind, RelationshipKind.RELATED_TO)
        self.assertEqual(res.entries[0].original_statement, stmt)
        self.assertEqual(res.entries[1].original_statement, stmt)

    def test_correct_start_end_times_undo_soft_delete_and_hard_delete(self) -> None:
        ep = self.service.log_statement(
            "Migraine started at 2pm.",
            [LogItem(area="Migraine", started_at="2026-11-15T14:00:00+00:00")],
        ).entries[0]

        # Adjust mistaken start time in place -> attributable revision created
        updated, rev = self.service.correct_entry(
            ep.id,
            updates={"started_at": "2026-11-15T13:00:00+00:00"},
            source=EntrySource.HERMES_CHAT,
            reason="Actually started at 1pm",
        )
        self.assertEqual(updated.started_at, "2026-11-15T13:00:00+00:00")
        self.assertEqual(rev.revision_number, 1)
        self.assertEqual(rev.previous_values["started_at"], "2026-11-15T14:00:00+00:00")

        # Undo restores previous start time and appends revision #2
        reverted, undo_rev = self.service.undo_last_revision(ep.id)
        self.assertEqual(reverted.started_at, "2026-11-15T14:00:00+00:00")
        self.assertEqual(undo_rev.revision_number, 2)

        # Soft-delete by default informs user of hard-delete option
        del_res = self.service.delete_entry(ep.id, source=EntrySource.HERMES_CHAT)
        self.assertEqual(del_res.status, WriteStatus.SAVED)
        self.assertIn("hard-delete", del_res.receipt.lower())
        profile = self.service.get_profile()
        self.assertEqual(self.store.list_entries(profile.id), [])

        # Restore brings it back
        restored = self.service.restore_entry(ep.id)
        self.assertIsNone(restored.deleted_at)
        self.assertEqual(len(self.store.list_entries(profile.id)), 1)

        # Explicit permanent purge removes entry and revisions completely
        self.assertTrue(self.service.purge_entry_permanently(ep.id))
        self.assertIsNone(self.store.get_entry(ep.id))
        self.assertEqual(self.store.list_revisions(ep.id), [])


if __name__ == "__main__":
    unittest.main()
