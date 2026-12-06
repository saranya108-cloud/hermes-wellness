"""Storage port (interface) for Hermes Wellness.

Storage implementations handle persistence and retrieval only; they must not
own domain validation, conversational rules, or medical/interpretation logic.
"""

from __future__ import annotations

from typing import Protocol, Sequence

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EventType,
    Profile,
    Relationship,
    ReminderState,
    ReminderStatus,
    Revision,
    WellnessArea,
)


class WellnessRepository(Protocol):
    """Persistence contract implemented by local storage backends."""

    def initialize(self) -> None:
        """Create schema and verify local storage permissions."""
        ...

    def schema_version(self) -> int:
        """Return the current integer schema version."""
        ...

    # Profiles
    def get_or_create_default_profile(self) -> Profile: ...
    def save_profile(self, profile: Profile) -> Profile: ...

    # Wellness areas
    def create_area(self, area: WellnessArea) -> WellnessArea: ...
    def get_area(self, area_id: str) -> WellnessArea | None: ...
    def get_area_by_name(self, profile_id: str, name: str) -> WellnessArea | None: ...
    def list_areas(
        self,
        profile_id: str,
        *,
        statuses: Sequence[AreaStatus] | None = None,
    ) -> list[WellnessArea]: ...
    def update_area(self, area: WellnessArea) -> WellnessArea: ...

    # Entries
    def create_entry(self, entry: Entry) -> Entry: ...
    def get_entry(self, entry_id: str) -> Entry | None: ...
    def list_entries(
        self,
        profile_id: str,
        *,
        area_id: str | None = None,
        episode_id: str | None = None,
        event_type: EventType | None = None,
        include_deleted: bool = False,
    ) -> list[Entry]: ...
    def update_entry(self, entry: Entry) -> Entry: ...
    def delete_entry_permanently(self, entry_id: str) -> bool: ...

    # Revisions
    def append_revision(self, revision: Revision) -> Revision: ...
    def list_revisions(self, entry_id: str) -> list[Revision]: ...

    # Relationships
    def create_relationship(self, relationship: Relationship) -> Relationship: ...
    def list_relationships(self, entry_id: str) -> list[Relationship]: ...

    # Reminders
    def save_reminder(self, reminder: ReminderState) -> ReminderState: ...
    def get_reminder(self, reminder_id: str) -> ReminderState | None: ...
    def list_reminders(
        self,
        profile_id: str,
        *,
        statuses: Sequence[ReminderStatus] | None = None,
        area_id: str | None = None,
        episode_id: str | None = None,
    ) -> list[ReminderState]: ...
