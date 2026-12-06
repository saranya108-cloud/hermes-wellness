"""Domain models for Hermes Wellness Core.

These models are intentionally assistant-independent and contain zero built-in
health conditions or medical schemas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


def new_id() -> str:
    """Return a new opaque, URL-safe unique identifier."""
    return uuid4().hex


def utc_now_iso() -> str:
    """Return the current UTC timestamp as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


class TrackingPattern(str, Enum):
    """Internal behavior mode selected behind conversational setup."""

    EPISODE = "episode"
    MEASUREMENT = "measurement"
    ACTIVITY_LOG = "activity_log"


class AreaStatus(str, Enum):
    """Lifecycle status of a user-defined wellness area."""

    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class FieldType(str, Enum):
    """Supported opt-in field types for user-defined wellness areas."""

    NUMBER = "number"
    SCALE = "scale"
    TEXT = "text"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    DURATION = "duration"
    MEASUREMENT = "measurement"
    DATETIME = "datetime"
    TAGS = "tags"


class EventType(str, Enum):
    """Small generic vocabulary for recorded wellness entries."""

    EPISODE = "episode"
    MEASUREMENT = "measurement"
    ACTIVITY = "activity"
    MEDICATION = "medication"
    OBSERVATION = "observation"
    NOTE = "note"


class TimePrecision(str, Enum):
    """Precision of a user-supplied start or end time."""

    EXACT = "exact"
    APPROXIMATE = "approximate"
    UNKNOWN = "unknown"


class EpisodeStatus(str, Enum):
    """Lifecycle status of an episode entry."""

    ACTIVE = "active"
    ENDED = "ended"


class EntrySource(str, Enum):
    """Origin of an entry or revision."""

    HERMES_CHAT = "hermes_chat"
    CLI = "cli"


class ReminderKind(str, Enum):
    """Kind of Core-owned reminder."""

    EPISODE_CHECK_IN = "episode_check_in"
    SCHEDULED_MEASUREMENT = "scheduled_measurement"


class ReminderStatus(str, Enum):
    """State-machine status for a Core-owned reminder."""

    PENDING = "pending"
    HELD_FOR_QUIET_HOURS = "held_for_quiet_hours"
    DELIVERED = "delivered"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RelationshipKind(str, Enum):
    """Non-causal relationship between entries."""

    RELATED_TO = "related_to"


class WriteStatus(str, Enum):
    """Outcome of a Core conversational or CLI write operation."""

    SAVED = "saved"
    NEEDS_CLARIFICATION = "needs_clarification"


@dataclass
class QuietHours:
    """User-configured quiet-hours window owned by Core."""

    enabled: bool = False
    start_time: str | None = None  # HH:MM (24-hour local time)
    end_time: str | None = None  # HH:MM (24-hour local time)
    timezone: str = "UTC"

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "timezone": self.timezone,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> QuietHours:
        if not data:
            return cls()
        return cls(
            enabled=bool(data.get("enabled", False)),
            start_time=data.get("start_time"),
            end_time=data.get("end_time"),
            timezone=str(data.get("timezone", "UTC")),
        )


@dataclass
class Profile:
    """Represents one local user and their preferences."""

    id: str = field(default_factory=new_id)
    display_name: str | None = None
    quiet_hours: QuietHours = field(default_factory=QuietHours)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class FieldDefinition:
    """An opt-in field configured for a user-defined wellness area."""

    name: str
    field_type: FieldType
    label: str | None = None
    unit: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    choices: list[str] = field(default_factory=list)
    opt_in: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "field_type": self.field_type.value,
            "label": self.label,
            "unit": self.unit,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "choices": list(self.choices),
            "opt_in": self.opt_in,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FieldDefinition:
        return cls(
            name=str(data["name"]),
            field_type=FieldType(data["field_type"]),
            label=data.get("label"),
            unit=data.get("unit"),
            min_value=data.get("min_value"),
            max_value=data.get("max_value"),
            choices=list(data.get("choices", [])),
            opt_in=bool(data.get("opt_in", True)),
        )


@dataclass
class ReminderSchedule:
    """Optional reminder configuration attached to a wellness area."""

    enabled: bool = False
    check_in_interval_minutes: int | None = None
    scheduled_times: list[str] = field(default_factory=list)  # HH:MM values

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "check_in_interval_minutes": self.check_in_interval_minutes,
            "scheduled_times": list(self.scheduled_times),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ReminderSchedule:
        if not data:
            return cls()
        return cls(
            enabled=bool(data.get("enabled", False)),
            check_in_interval_minutes=data.get("check_in_interval_minutes"),
            scheduled_times=list(data.get("scheduled_times", [])),
        )


@dataclass
class WellnessArea:
    """A user-created tracking category (never hard-coded by the product)."""

    profile_id: str
    name: str
    pattern: TrackingPattern
    id: str = field(default_factory=new_id)
    status: AreaStatus = AreaStatus.ACTIVE
    description: str | None = None
    purpose: str | None = None
    fields: list[FieldDefinition] = field(default_factory=list)
    default_unit: str | None = None
    reminder_schedule: ReminderSchedule = field(default_factory=ReminderSchedule)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class Entry:
    """A recorded wellness event associated with a user-defined area."""

    profile_id: str
    area_id: str
    event_type: EventType
    id: str = field(default_factory=new_id)
    logged_at: str = field(default_factory=utc_now_iso)
    started_at: str | None = None
    start_precision: TimePrecision = TimePrecision.EXACT
    ended_at: str | None = None
    end_precision: TimePrecision | None = None
    episode_id: str | None = None
    episode_status: EpisodeStatus | None = None
    values: dict[str, Any] = field(default_factory=dict)
    original_statement: str = ""
    source: EntrySource = EntrySource.CLI
    interpretation_status: str = "recorded"
    uncertainty_notes: str | None = None
    notes: str | None = None
    tags: list[str] = field(default_factory=list)
    deleted_at: str | None = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class Revision:
    """Append-only attributable correction record for an Entry."""

    entry_id: str
    revision_number: int
    previous_values: dict[str, Any]
    new_values: dict[str, Any]
    source: EntrySource
    id: str = field(default_factory=new_id)
    changed_at: str = field(default_factory=utc_now_iso)
    reason: str | None = None


@dataclass
class Relationship:
    """Non-causal link between two entries (e.g., from one statement)."""

    source_entry_id: str
    target_entry_id: str
    kind: RelationshipKind = RelationshipKind.RELATED_TO
    note: str | None = None
    id: str = field(default_factory=new_id)
    created_at: str = field(default_factory=utc_now_iso)


@dataclass
class ReminderState:
    """Core-owned reminder queue record."""

    profile_id: str
    area_id: str
    kind: ReminderKind
    due_at: str
    status: ReminderStatus = ReminderStatus.PENDING
    episode_id: str | None = None
    delivered_at: str | None = None
    id: str = field(default_factory=new_id)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class LogItem:
    """Structured input for one entry extracted from a user statement."""

    area: str | None = None
    event_type: EventType | None = None
    started_at: str | None = None
    start_precision: TimePrecision = TimePrecision.EXACT
    ended_at: str | None = None
    end_precision: TimePrecision | None = None
    episode_id: str | None = None
    medication_name: str | None = None
    taken_at: str | None = None
    dose_amount: float | None = None
    dose_unit: str | None = None
    values: dict[str, Any] = field(default_factory=dict)
    notes: str | None = None
    tags: list[str] = field(default_factory=list)
    uncertainty_notes: str | None = None


@dataclass
class WriteResult:
    """Deterministic result returned by Core write and close operations."""

    status: WriteStatus
    entries: list[Entry] = field(default_factory=list)
    relationships: list[Relationship] = field(default_factory=list)
    receipt: str = ""
    clarification_question: str | None = None
    missing_fields: list[str] = field(default_factory=list)
    clarifications: list[dict[str, Any]] = field(default_factory=list)
