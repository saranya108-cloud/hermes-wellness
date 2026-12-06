"""Phase 1 unit tests: local SQLite store permissions, zero built-in areas, and CRUD."""

from __future__ import annotations

import stat
import tempfile
import unittest
from pathlib import Path

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EntrySource,
    EpisodeStatus,
    EventType,
    FieldDefinition,
    FieldType,
    QuietHours,
    Relationship,
    RelationshipKind,
    ReminderKind,
    ReminderSchedule,
    ReminderState,
    ReminderStatus,
    Revision,
    TimePrecision,
    TrackingPattern,
    WellnessArea,
)
from hermes_wellness.storage.sqlite_store import CURRENT_SCHEMA_VERSION, SQLiteWellnessStore


class TestSQLiteWellnessStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "wellness-dir" / "wellness.db"
        self.store = SQLiteWellnessStore(self.db_path)
        self.store.initialize()

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_fresh_init_permissions_schema_version_and_zero_areas(self) -> None:
        dir_mode = stat.S_IMODE(self.db_path.parent.stat().st_mode)
        file_mode = stat.S_IMODE(self.db_path.stat().st_mode)
        self.assertEqual(dir_mode, 0o700)
        self.assertEqual(file_mode, 0o600)
        self.assertEqual(self.store.schema_version(), CURRENT_SCHEMA_VERSION)

        profile = self.store.get_or_create_default_profile()
        self.assertEqual(self.store.list_areas(profile.id), [])

    def test_profile_quiet_hours_round_trip(self) -> None:
        profile = self.store.get_or_create_default_profile()
        profile.display_name = "Synthetic User"
        profile.quiet_hours = QuietHours(
            enabled=True,
            start_time="22:00",
            end_time="07:00",
            timezone="America/Los_Angeles",
        )
        self.store.save_profile(profile)

        reloaded = self.store.get_or_create_default_profile()
        self.assertEqual(reloaded.id, profile.id)
        self.assertEqual(reloaded.display_name, "Synthetic User")
        self.assertTrue(reloaded.quiet_hours.enabled)
        self.assertEqual(reloaded.quiet_hours.start_time, "22:00")
        self.assertEqual(reloaded.quiet_hours.end_time, "07:00")
        self.assertEqual(reloaded.quiet_hours.timezone, "America/Los_Angeles")

    def test_round_trip_areas_entries_revisions_relationships_and_reminders(self) -> None:
        profile = self.store.get_or_create_default_profile()

        episode_area = self.store.create_area(
            WellnessArea(
                profile_id=profile.id,
                name="Headache Episode",
                pattern=TrackingPattern.EPISODE,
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
        )
        activity_area = self.store.create_area(
            WellnessArea(
                profile_id=profile.id,
                name="Walking",
                pattern=TrackingPattern.ACTIVITY_LOG,
            )
        )

        loaded_area = self.store.get_area(episode_area.id)
        self.assertIsNotNone(loaded_area)
        assert loaded_area is not None
        self.assertEqual(loaded_area.name, "Headache Episode")
        self.assertEqual(len(loaded_area.fields), 1)
        self.assertEqual(loaded_area.fields[0].max_value, 10)
        self.assertEqual(loaded_area.reminder_schedule.check_in_interval_minutes, 360)

        episode = self.store.create_entry(
            Entry(
                profile_id=profile.id,
                area_id=episode_area.id,
                event_type=EventType.EPISODE,
                started_at="2026-11-01T14:00:00+00:00",
                start_precision=TimePrecision.EXACT,
                logged_at="2026-11-01T14:10:00+00:00",
                episode_status=EpisodeStatus.ACTIVE,
                values={"pain_scale": 6},
                original_statement="Synthetic episode started at 2pm, pain 6.",
                source=EntrySource.HERMES_CHAT,
            )
        )
        med = self.store.create_entry(
            Entry(
                profile_id=profile.id,
                area_id=episode_area.id,
                event_type=EventType.MEDICATION,
                started_at="2026-11-01T14:15:00+00:00",
                logged_at="2026-11-01T14:16:00+00:00",
                episode_id=episode.id,
                values={"medication_name": "SampleMed"},
                original_statement="Took SampleMed at 2:15pm.",
                source=EntrySource.HERMES_CHAT,
            )
        )
        walk = self.store.create_entry(
            Entry(
                profile_id=profile.id,
                area_id=activity_area.id,
                event_type=EventType.ACTIVITY,
                started_at="2026-11-01T13:00:00+00:00",
                logged_at="2026-11-01T14:10:00+00:00",
                values={"duration_minutes": 30},
                original_statement="Walked 30 minutes at 1pm.",
                source=EntrySource.CLI,
            )
        )

        # Entries queryable by episode_id
        episode_children = self.store.list_entries(profile.id, episode_id=episode.id)
        self.assertEqual([e.id for e in episode_children], [med.id])

        # Revisions round-trip
        self.store.append_revision(
            Revision(
                entry_id=episode.id,
                revision_number=1,
                previous_values={"pain_scale": 6},
                new_values={"pain_scale": 7},
                source=EntrySource.CLI,
                reason="Synthetic correction",
            )
        )
        revisions = self.store.list_revisions(episode.id)
        self.assertEqual(len(revisions), 1)
        self.assertEqual(revisions[0].new_values["pain_scale"], 7)

        # Non-causal relationship round-trip
        rel = self.store.create_relationship(
            Relationship(
                source_entry_id=walk.id,
                target_entry_id=episode.id,
                kind=RelationshipKind.RELATED_TO,
                note="Logged in same statement",
            )
        )
        rels = self.store.list_relationships(episode.id)
        self.assertEqual([r.id for r in rels], [rel.id])
        self.assertEqual(rels[0].kind, RelationshipKind.RELATED_TO)

        # Reminder state round-trip
        rem = self.store.save_reminder(
            ReminderState(
                profile_id=profile.id,
                area_id=episode_area.id,
                kind=ReminderKind.EPISODE_CHECK_IN,
                due_at="2026-11-01T20:10:00+00:00",
                status=ReminderStatus.PENDING,
                episode_id=episode.id,
            )
        )
        rem.status = ReminderStatus.HELD_FOR_QUIET_HOURS
        self.store.save_reminder(rem)
        held = self.store.list_reminders(
            profile.id, statuses=(ReminderStatus.HELD_FOR_QUIET_HOURS,)
        )
        self.assertEqual([r.id for r in held], [rem.id])

        # Permanent delete works at storage layer
        self.assertTrue(self.store.delete_entry_permanently(walk.id))
        self.assertIsNone(self.store.get_entry(walk.id))


if __name__ == "__main__":
    unittest.main()
