"""Local SQLite persistence backend for Hermes Wellness (v1).

Stores all structured wellness data in a single local SQLite file
(default: ~/.hermes-wellness/wellness.db) with strict OS permissions
(0700 directory, 0600 database file), foreign keys enabled, WAL mode,
and zero built-in health conditions.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
import sqlite3
from pathlib import Path
from typing import Iterator, Sequence

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EntrySource,
    EpisodeStatus,
    EventType,
    FieldDefinition,
    Profile,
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

CURRENT_SCHEMA_VERSION = 1
DEFAULT_DB_PATH = Path.home() / ".hermes-wellness" / "wellness.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    display_name TEXT,
    quiet_hours_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wellness_areas (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    pattern TEXT NOT NULL,
    status TEXT NOT NULL,
    description TEXT,
    purpose TEXT,
    fields_json TEXT NOT NULL,
    default_unit TEXT,
    reminder_schedule_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_wellness_areas_profile_status
    ON wellness_areas(profile_id, status);

CREATE TABLE IF NOT EXISTS entries (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    area_id TEXT NOT NULL REFERENCES wellness_areas(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    started_at TEXT,
    start_precision TEXT NOT NULL,
    ended_at TEXT,
    end_precision TEXT,
    episode_id TEXT REFERENCES entries(id) ON DELETE SET NULL,
    episode_status TEXT,
    values_json TEXT NOT NULL,
    original_statement TEXT NOT NULL,
    source TEXT NOT NULL,
    interpretation_status TEXT NOT NULL,
    uncertainty_notes TEXT,
    notes TEXT,
    tags_json TEXT NOT NULL,
    deleted_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_entries_profile_area_started
    ON entries(profile_id, area_id, started_at);

CREATE INDEX IF NOT EXISTS idx_entries_episode
    ON entries(episode_id);

CREATE TABLE IF NOT EXISTS revisions (
    id TEXT PRIMARY KEY,
    entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    revision_number INTEGER NOT NULL,
    previous_values_json TEXT NOT NULL,
    new_values_json TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    reason TEXT,
    UNIQUE(entry_id, revision_number)
);

CREATE TABLE IF NOT EXISTS relationships (
    id TEXT PRIMARY KEY,
    source_entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    target_entry_id TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_relationships_source
    ON relationships(source_entry_id);

CREATE INDEX IF NOT EXISTS idx_relationships_target
    ON relationships(target_entry_id);

CREATE TABLE IF NOT EXISTS reminders (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    area_id TEXT NOT NULL REFERENCES wellness_areas(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL,
    episode_id TEXT REFERENCES entries(id) ON DELETE CASCADE,
    delivered_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reminders_profile_status_due
    ON reminders(profile_id, status, due_at);
"""


class SQLiteWellnessStore:
    """Local single-file SQLite repository implementation."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path).expanduser()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create directory/file with 0700/0600 permissions and apply schema."""
        parent = self.db_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        os.chmod(parent, 0o700)

        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            row = conn.execute(
                "SELECT MAX(version) AS version FROM schema_version"
            ).fetchone()
            if row is None or row["version"] is None:
                from hermes_wellness.core.models import utc_now_iso

                conn.execute(
                    "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (CURRENT_SCHEMA_VERSION, utc_now_iso()),
                )

        os.chmod(self.db_path, 0o600)

    def schema_version(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MAX(version) AS version FROM schema_version"
            ).fetchone()
            return int(row["version"]) if row and row["version"] is not None else 0

    # --- Profiles ---

    def get_or_create_default_profile(self) -> Profile:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM profiles ORDER BY created_at ASC LIMIT 1"
            ).fetchone()
            if row is not None:
                return self._row_to_profile(row)

            profile = Profile()
            conn.execute(
                """
                INSERT INTO profiles (id, display_name, quiet_hours_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    profile.id,
                    profile.display_name,
                    json.dumps(profile.quiet_hours.to_dict()),
                    profile.created_at,
                    profile.updated_at,
                ),
            )
            return profile

    def save_profile(self, profile: Profile) -> Profile:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO profiles (id, display_name, quiet_hours_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    display_name = excluded.display_name,
                    quiet_hours_json = excluded.quiet_hours_json,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.id,
                    profile.display_name,
                    json.dumps(profile.quiet_hours.to_dict()),
                    profile.created_at,
                    profile.updated_at,
                ),
            )
        return profile

    # --- Wellness Areas ---

    def create_area(self, area: WellnessArea) -> WellnessArea:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO wellness_areas (
                    id, profile_id, name, pattern, status, description, purpose,
                    fields_json, default_unit, reminder_schedule_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    area.id,
                    area.profile_id,
                    area.name,
                    area.pattern.value,
                    area.status.value,
                    area.description,
                    area.purpose,
                    json.dumps([f.to_dict() for f in area.fields]),
                    area.default_unit,
                    json.dumps(area.reminder_schedule.to_dict()),
                    area.created_at,
                    area.updated_at,
                ),
            )
        return area

    def get_area(self, area_id: str) -> WellnessArea | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM wellness_areas WHERE id = ?", (area_id,)
            ).fetchone()
            return self._row_to_area(row) if row is not None else None

    def get_area_by_name(self, profile_id: str, name: str) -> WellnessArea | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM wellness_areas
                WHERE profile_id = ? AND LOWER(name) = LOWER(?)
                ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END
                LIMIT 1
                """,
                (profile_id, name),
            ).fetchone()
            return self._row_to_area(row) if row is not None else None

    def list_areas(
        self,
        profile_id: str,
        *,
        statuses: Sequence[AreaStatus] | None = None,
    ) -> list[WellnessArea]:
        query = "SELECT * FROM wellness_areas WHERE profile_id = ?"
        params: list[object] = [profile_id]
        if statuses is not None:
            if not statuses:
                return []
            placeholders = ", ".join("?" for _ in statuses)
            query += f" AND status IN ({placeholders})"
            params.extend(s.value for s in statuses)
        query += " ORDER BY created_at ASC, name ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_area(r) for r in rows]

    def update_area(self, area: WellnessArea) -> WellnessArea:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE wellness_areas SET
                    name = ?,
                    pattern = ?,
                    status = ?,
                    description = ?,
                    purpose = ?,
                    fields_json = ?,
                    default_unit = ?,
                    reminder_schedule_json = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    area.name,
                    area.pattern.value,
                    area.status.value,
                    area.description,
                    area.purpose,
                    json.dumps([f.to_dict() for f in area.fields]),
                    area.default_unit,
                    json.dumps(area.reminder_schedule.to_dict()),
                    area.updated_at,
                    area.id,
                ),
            )
        return area

    # --- Entries ---

    def create_entry(self, entry: Entry) -> Entry:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO entries (
                    id, profile_id, area_id, event_type, logged_at, started_at,
                    start_precision, ended_at, end_precision, episode_id, episode_status,
                    values_json, original_statement, source, interpretation_status,
                    uncertainty_notes, notes, tags_json, deleted_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.id,
                    entry.profile_id,
                    entry.area_id,
                    entry.event_type.value,
                    entry.logged_at,
                    entry.started_at,
                    entry.start_precision.value,
                    entry.ended_at,
                    entry.end_precision.value if entry.end_precision else None,
                    entry.episode_id,
                    entry.episode_status.value if entry.episode_status else None,
                    json.dumps(entry.values),
                    entry.original_statement,
                    entry.source.value,
                    entry.interpretation_status,
                    entry.uncertainty_notes,
                    entry.notes,
                    json.dumps(entry.tags),
                    entry.deleted_at,
                    entry.created_at,
                    entry.updated_at,
                ),
            )
        return entry

    def get_entry(self, entry_id: str) -> Entry | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM entries WHERE id = ?", (entry_id,)
            ).fetchone()
            return self._row_to_entry(row) if row is not None else None

    def list_entries(
        self,
        profile_id: str,
        *,
        area_id: str | None = None,
        episode_id: str | None = None,
        event_type: EventType | None = None,
        include_deleted: bool = False,
    ) -> list[Entry]:
        query = "SELECT * FROM entries WHERE profile_id = ?"
        params: list[object] = [profile_id]
        if area_id is not None:
            query += " AND area_id = ?"
            params.append(area_id)
        if episode_id is not None:
            query += " AND episode_id = ?"
            params.append(episode_id)
        if event_type is not None:
            query += " AND event_type = ?"
            params.append(event_type.value)
        if not include_deleted:
            query += " AND deleted_at IS NULL"
        query += " ORDER BY COALESCE(started_at, logged_at) ASC, created_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_entry(r) for r in rows]

    def update_entry(self, entry: Entry) -> Entry:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE entries SET
                    area_id = ?,
                    event_type = ?,
                    logged_at = ?,
                    started_at = ?,
                    start_precision = ?,
                    ended_at = ?,
                    end_precision = ?,
                    episode_id = ?,
                    episode_status = ?,
                    values_json = ?,
                    original_statement = ?,
                    source = ?,
                    interpretation_status = ?,
                    uncertainty_notes = ?,
                    notes = ?,
                    tags_json = ?,
                    deleted_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    entry.area_id,
                    entry.event_type.value,
                    entry.logged_at,
                    entry.started_at,
                    entry.start_precision.value,
                    entry.ended_at,
                    entry.end_precision.value if entry.end_precision else None,
                    entry.episode_id,
                    entry.episode_status.value if entry.episode_status else None,
                    json.dumps(entry.values),
                    entry.original_statement,
                    entry.source.value,
                    entry.interpretation_status,
                    entry.uncertainty_notes,
                    entry.notes,
                    json.dumps(entry.tags),
                    entry.deleted_at,
                    entry.updated_at,
                    entry.id,
                ),
            )
        return entry

    def delete_entry_permanently(self, entry_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
            return cur.rowcount > 0

    # --- Revisions ---

    def append_revision(self, revision: Revision) -> Revision:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO revisions (
                    id, entry_id, revision_number, previous_values_json,
                    new_values_json, changed_at, source, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    revision.id,
                    revision.entry_id,
                    revision.revision_number,
                    json.dumps(revision.previous_values),
                    json.dumps(revision.new_values),
                    revision.changed_at,
                    revision.source.value,
                    revision.reason,
                ),
            )
        return revision

    def list_revisions(self, entry_id: str) -> list[Revision]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM revisions WHERE entry_id = ? ORDER BY revision_number ASC",
                (entry_id,),
            ).fetchall()
            return [self._row_to_revision(r) for r in rows]

    # --- Relationships ---

    def create_relationship(self, relationship: Relationship) -> Relationship:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO relationships (
                    id, source_entry_id, target_entry_id, kind, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    relationship.id,
                    relationship.source_entry_id,
                    relationship.target_entry_id,
                    relationship.kind.value,
                    relationship.note,
                    relationship.created_at,
                ),
            )
        return relationship

    def list_relationships(self, entry_id: str) -> list[Relationship]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM relationships
                WHERE source_entry_id = ? OR target_entry_id = ?
                ORDER BY created_at ASC
                """,
                (entry_id, entry_id),
            ).fetchall()
            return [self._row_to_relationship(r) for r in rows]

    # --- Reminders ---

    def save_reminder(self, reminder: ReminderState) -> ReminderState:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reminders (
                    id, profile_id, area_id, kind, due_at, status,
                    episode_id, delivered_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    due_at = excluded.due_at,
                    status = excluded.status,
                    episode_id = excluded.episode_id,
                    delivered_at = excluded.delivered_at,
                    updated_at = excluded.updated_at
                """,
                (
                    reminder.id,
                    reminder.profile_id,
                    reminder.area_id,
                    reminder.kind.value,
                    reminder.due_at,
                    reminder.status.value,
                    reminder.episode_id,
                    reminder.delivered_at,
                    reminder.created_at,
                    reminder.updated_at,
                ),
            )
        return reminder

    def get_reminder(self, reminder_id: str) -> ReminderState | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM reminders WHERE id = ?", (reminder_id,)
            ).fetchone()
            return self._row_to_reminder(row) if row is not None else None

    def list_reminders(
        self,
        profile_id: str,
        *,
        statuses: Sequence[ReminderStatus] | None = None,
        area_id: str | None = None,
        episode_id: str | None = None,
    ) -> list[ReminderState]:
        query = "SELECT * FROM reminders WHERE profile_id = ?"
        params: list[object] = [profile_id]
        if statuses is not None:
            if not statuses:
                return []
            placeholders = ", ".join("?" for _ in statuses)
            query += f" AND status IN ({placeholders})"
            params.extend(s.value for s in statuses)
        if area_id is not None:
            query += " AND area_id = ?"
            params.append(area_id)
        if episode_id is not None:
            query += " AND episode_id = ?"
            params.append(episode_id)
        query += " ORDER BY due_at ASC, created_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_reminder(r) for r in rows]

    # --- Row Mappers ---

    @staticmethod
    def _row_to_profile(row: sqlite3.Row) -> Profile:
        return Profile(
            id=row["id"],
            display_name=row["display_name"],
            quiet_hours=QuietHours.from_dict(json.loads(row["quiet_hours_json"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_area(row: sqlite3.Row) -> WellnessArea:
        return WellnessArea(
            id=row["id"],
            profile_id=row["profile_id"],
            name=row["name"],
            pattern=TrackingPattern(row["pattern"]),
            status=AreaStatus(row["status"]),
            description=row["description"],
            purpose=row["purpose"],
            fields=[FieldDefinition.from_dict(f) for f in json.loads(row["fields_json"])],
            default_unit=row["default_unit"],
            reminder_schedule=ReminderSchedule.from_dict(
                json.loads(row["reminder_schedule_json"])
            ),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> Entry:
        return Entry(
            id=row["id"],
            profile_id=row["profile_id"],
            area_id=row["area_id"],
            event_type=EventType(row["event_type"]),
            logged_at=row["logged_at"],
            started_at=row["started_at"],
            start_precision=TimePrecision(row["start_precision"]),
            ended_at=row["ended_at"],
            end_precision=TimePrecision(row["end_precision"])
            if row["end_precision"]
            else None,
            episode_id=row["episode_id"],
            episode_status=EpisodeStatus(row["episode_status"])
            if row["episode_status"]
            else None,
            values=json.loads(row["values_json"]),
            original_statement=row["original_statement"],
            source=EntrySource(row["source"]),
            interpretation_status=row["interpretation_status"],
            uncertainty_notes=row["uncertainty_notes"],
            notes=row["notes"],
            tags=list(json.loads(row["tags_json"])),
            deleted_at=row["deleted_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_revision(row: sqlite3.Row) -> Revision:
        return Revision(
            id=row["id"],
            entry_id=row["entry_id"],
            revision_number=int(row["revision_number"]),
            previous_values=json.loads(row["previous_values_json"]),
            new_values=json.loads(row["new_values_json"]),
            changed_at=row["changed_at"],
            source=EntrySource(row["source"]),
            reason=row["reason"],
        )

    @staticmethod
    def _row_to_relationship(row: sqlite3.Row) -> Relationship:
        return Relationship(
            id=row["id"],
            source_entry_id=row["source_entry_id"],
            target_entry_id=row["target_entry_id"],
            kind=RelationshipKind(row["kind"]),
            note=row["note"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_reminder(row: sqlite3.Row) -> ReminderState:
        return ReminderState(
            id=row["id"],
            profile_id=row["profile_id"],
            area_id=row["area_id"],
            kind=ReminderKind(row["kind"]),
            due_at=row["due_at"],
            status=ReminderStatus(row["status"]),
            episode_id=row["episode_id"],
            delivered_at=row["delivered_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
