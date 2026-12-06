"""Phase 2 unit tests: user-defined wellness areas & opt-in configuration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EventType,
    FieldDefinition,
    FieldType,
    ReminderSchedule,
    TrackingPattern,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.core.validation import ValidationError
from hermes_wellness.storage.sqlite_store import SQLiteWellnessStore


class TestWellnessAreas(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.store = SQLiteWellnessStore(Path(self._tmpdir.name) / "wellness.db")
        self.store.initialize()
        self.service = WellnessService(self.store)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_diverse_user_defined_categories_with_opt_in_fields(self) -> None:
        # 1. Episode tracker with opt-in 1-10 pain scale and 6h check-in
        migraine = self.service.create_area(
            "Migraine",
            TrackingPattern.EPISODE,
            fields=[
                FieldDefinition(
                    name="pain_scale",
                    field_type=FieldType.SCALE,
                    label="Pain (1-10)",
                    min_value=1,
                    max_value=10,
                    opt_in=True,
                )
            ],
            reminder_schedule=ReminderSchedule(
                enabled=True, check_in_interval_minutes=360
            ),
        )
        # 2. Blood pressure measurement tracker with scheduled reminders
        bp = self.service.create_area(
            "Blood Pressure",
            TrackingPattern.MEASUREMENT,
            default_unit="mmHg",
            reminder_schedule=ReminderSchedule(
                enabled=True, scheduled_times=["08:00", "20:00"]
            ),
        )
        # 3. Weight measurement tracker (minimal, no reminders, no extra fields)
        weight = self.service.create_area(
            "Weight",
            TrackingPattern.MEASUREMENT,
            default_unit="lb",
        )
        # 4. Blood glucose measurement tracker
        glucose = self.service.create_area(
            "Blood Glucose",
            TrackingPattern.MEASUREMENT,
            default_unit="mg/dL",
        )
        # 5. Simple activity log with zero optional fields
        exercise = self.service.create_area(
            "Exercise",
            TrackingPattern.ACTIVITY_LOG,
        )

        active = self.service.list_areas()
        self.assertEqual(
            [a.name for a in active],
            ["Migraine", "Blood Pressure", "Weight", "Blood Glucose", "Exercise"],
        )
        self.assertEqual(migraine.fields[0].opt_in, True)
        self.assertEqual(bp.reminder_schedule.scheduled_times, ["08:00", "20:00"])
        self.assertEqual(weight.fields, [])
        self.assertEqual(glucose.default_unit, "mg/dL")
        self.assertEqual(exercise.fields, [])

    def test_validation_rejects_invalid_configs_deterministically(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self.service.create_area("   ", TrackingPattern.ACTIVITY_LOG)
        self.assertEqual(ctx.exception.code, "empty_area_name")

        self.service.create_area("Sleep", TrackingPattern.ACTIVITY_LOG)
        with self.assertRaises(ValidationError) as ctx:
            self.service.create_area("sleep", TrackingPattern.MEASUREMENT)
        self.assertEqual(ctx.exception.code, "duplicate_area_name")

        with self.assertRaises(ValidationError) as ctx:
            self.service.create_area(
                "Bad Scale",
                TrackingPattern.EPISODE,
                fields=[
                    FieldDefinition(
                        name="severity",
                        field_type=FieldType.SCALE,
                        min_value=10,
                        max_value=1,
                    )
                ],
            )
        self.assertEqual(ctx.exception.code, "invalid_scale_bounds")

        with self.assertRaises(ValidationError) as ctx:
            self.service.create_area(
                "Bad Episode Reminder",
                TrackingPattern.EPISODE,
                reminder_schedule=ReminderSchedule(enabled=True),
            )
        self.assertEqual(ctx.exception.code, "missing_check_in_interval")

        with self.assertRaises(ValidationError) as ctx:
            self.service.create_area(
                "Bad BP Reminder",
                TrackingPattern.MEASUREMENT,
                reminder_schedule=ReminderSchedule(enabled=True, scheduled_times=["25:99"]),
            )
        self.assertEqual(ctx.exception.code, "invalid_time_format")

    def test_pause_archive_and_history_preservation(self) -> None:
        profile = self.service.get_profile()
        area = self.service.create_area("Neck pain", TrackingPattern.ACTIVITY_LOG)

        # Record a synthetic historical entry directly in store
        entry = self.store.create_entry(
            Entry(
                profile_id=profile.id,
                area_id=area.id,
                event_type=EventType.OBSERVATION,
                started_at="2026-11-05T09:00:00+00:00",
                original_statement="Synthetic neck stiffness entry.",
            )
        )

        # Pause hides from default active list
        paused = self.service.pause_area(area.id)
        self.assertEqual(paused.status, AreaStatus.PAUSED)
        self.assertEqual(self.service.list_areas(), [])
        self.assertEqual(
            [a.id for a in self.service.list_areas(include_paused=True)], [area.id]
        )

        # Archive hides from active + paused, preserves historical entry
        archived = self.service.archive_area(area.id)
        self.assertEqual(archived.status, AreaStatus.ARCHIVED)
        self.assertEqual(self.service.list_areas(include_paused=True), [])
        self.assertEqual(
            [a.id for a in self.service.list_areas(include_archived=True)], [area.id]
        )
        self.assertIsNotNone(self.store.get_entry(entry.id))

        # Archived name can be reused cleanly for a fresh tracker
        recreated = self.service.create_area("Neck pain", TrackingPattern.EPISODE)
        self.assertNotEqual(recreated.id, area.id)
        self.assertEqual(recreated.pattern, TrackingPattern.EPISODE)


if __name__ == "__main__":
    unittest.main()
