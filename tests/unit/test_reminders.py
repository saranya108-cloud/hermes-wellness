"""Phase 4 unit tests: Core-owned reminders, quiet hours, deduplication, and skip behavior."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from hermes_wellness.core.models import (
    LogItem,
    QuietHours,
    ReminderKind,
    ReminderSchedule,
    ReminderStatus,
    TrackingPattern,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.storage.sqlite_store import SQLiteWellnessStore


class TestRemindersAndQuietHours(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.store = SQLiteWellnessStore(Path(self._tmpdir.name) / "wellness.db")
        self.store.initialize()
        self.service = WellnessService(self.store)

        # Overnight quiet hours: 22:00 to 07:00 UTC
        self.service.set_quiet_hours(
            QuietHours(
                enabled=True,
                start_time="22:00",
                end_time="07:00",
                timezone="UTC",
            )
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_six_hour_post_log_episode_checkin_held_overnight_and_deduplicated(self) -> None:
        self.service.create_area(
            "Migraine",
            TrackingPattern.EPISODE,
            reminder_schedule=ReminderSchedule(
                enabled=True, check_in_interval_minutes=360
            ),
        )

        # Migraine started at 14:00, but was LOGGED at 18:00 -> first check-in due at 00:00 (inside quiet hours!)
        res = self.service.log_statement(
            "Migraine started at 2pm, logging now at 6pm.",
            [LogItem(area="Migraine", started_at="2026-11-10T14:00:00+00:00")],
            now_utc=datetime(2026, 11, 10, 18, 0, tzinfo=timezone.utc),
        )
        ep = res.entries[0]

        # At 21:00 (3h after log, 7h after start): NOT due yet (anchored to logged_at!)
        self.assertEqual(
            self.service.evaluate_reminders(
                now_utc=datetime(2026, 11, 10, 21, 0, tzinfo=timezone.utc)
            ),
            [],
        )

        # At 00:30 (during quiet hours 22:00-07:00): held, zero alerts delivered
        self.assertEqual(
            self.service.evaluate_reminders(
                now_utc=datetime(2026, 11, 11, 0, 30, tzinfo=timezone.utc)
            ),
            [],
        )
        profile = self.service.get_profile()
        held = self.store.list_reminders(
            profile.id, statuses=(ReminderStatus.HELD_FOR_QUIET_HOURS,)
        )
        self.assertEqual(len(held), 1)

        # At 07:00 (quiet hours end): delivered ONCE, identifying recorded start time
        alerts = self.service.evaluate_reminders(
            now_utc=datetime(2026, 11, 11, 7, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].kind, ReminderKind.EPISODE_CHECK_IN)
        self.assertEqual(alerts[0].episode_id, ep.id)
        self.assertIn("2026-11-10T14:00:00+00:00", alerts[0].message)

        # Silence does NOT close the episode, and next check-in is queued for +6h (13:00)
        self.assertEqual(len(self.service.list_active_episodes()), 1)
        pending = self.store.list_reminders(
            profile.id, statuses=(ReminderStatus.PENDING,)
        )
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].due_at, "2026-11-11T13:00:00+00:00")

    def test_scheduled_measurement_skipped_in_quiet_hours_and_never_nags(self) -> None:
        # Measurement scheduled at 06:30 (inside 22:00-07:00 quiet hours) and 18:00
        bp = self.service.create_area(
            "Blood Pressure",
            TrackingPattern.MEASUREMENT,
            default_unit="mmHg",
            reminder_schedule=ReminderSchedule(
                enabled=True, scheduled_times=["06:30", "18:00"]
            ),
            now_utc=datetime(2026, 11, 10, 21, 0, tzinfo=timezone.utc),
        )

        # At 06:35 (inside quiet hours): skipped silently, zero alerts, zero "missed" entries
        self.assertEqual(
            self.service.evaluate_reminders(
                now_utc=datetime(2026, 11, 11, 6, 35, tzinfo=timezone.utc)
            ),
            [],
        )
        # At 07:05 (after quiet hours end): stale 06:30 measurement is NOT sent late
        self.assertEqual(
            self.service.evaluate_reminders(
                now_utc=datetime(2026, 11, 11, 7, 5, tzinfo=timezone.utc)
            ),
            [],
        )
        profile = self.service.get_profile()
        self.assertEqual(self.store.list_entries(profile.id, area_id=bp.id), [])
        skipped = self.store.list_reminders(
            profile.id, statuses=(ReminderStatus.SKIPPED,), area_id=bp.id
        )
        self.assertEqual(len(skipped), 1)

        # At 18:00 (outside quiet hours): sent ONCE
        alerts = self.service.evaluate_reminders(
            now_utc=datetime(2026, 11, 11, 18, 0, tzinfo=timezone.utc)
        )
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].kind, ReminderKind.SCHEDULED_MEASUREMENT)

        # At 18:30 (ignored): no second nag!
        self.assertEqual(
            self.service.evaluate_reminders(
                now_utc=datetime(2026, 11, 11, 18, 30, tzinfo=timezone.utc)
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
