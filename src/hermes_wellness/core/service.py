"""Core application service for Hermes Wellness.

Phase 2 implements user-defined wellness area management across the three
lightweight tracking patterns (episode, measurement, activity_log) with
strictly opt-in extra fields and zero built-in health conditions.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from hermes_wellness.core.downloads import DownloadResult, write_download
from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EntrySource,
    EpisodeStatus,
    EventType,
    FieldDefinition,
    LogItem,
    Profile,
    QuietHours,
    Relationship,
    RelationshipKind,
    ReminderSchedule,
    TimePrecision,
    TrackingPattern,
    WellnessArea,
    WriteResult,
    WriteStatus,
    Revision,
    utc_now_iso,
)
from hermes_wellness.core.reminders import DueAlert, ReminderEngine, parse_utc
from hermes_wellness.reporting.summaries import (
    PeriodSummary,
    build_period_summary,
    render_summary_markdown,
)
from hermes_wellness.core.validation import (
    ValidationError,
    normalize_area_name,
    validate_entry_values,
    validate_field_definitions,
    validate_iso_timestamp,
    validate_quiet_hours,
    validate_reminder_schedule,
)
from hermes_wellness.storage.repository import WellnessRepository

_UNSET = object()


class WellnessService:
    """Assistant-independent application service over a WellnessRepository."""

    def __init__(self, repo: WellnessRepository) -> None:
        self.repo = repo
        self.reminders = ReminderEngine(repo)

    def get_profile(self) -> Profile:
        """Return the local user profile, creating a blank one if needed."""
        return self.repo.get_or_create_default_profile()

    def set_quiet_hours(self, quiet_hours: QuietHours) -> Profile:
        """Configure user quiet hours owned by Core."""
        profile = self.get_profile()
        profile.quiet_hours = validate_quiet_hours(quiet_hours)
        profile.updated_at = utc_now_iso()
        return self.repo.save_profile(profile)

    def evaluate_reminders(self, *, now_utc: datetime | None = None) -> list[DueAlert]:
        """Evaluate Core reminder queue at `now_utc` (default: current UTC)."""
        profile = self.get_profile()
        now = now_utc or datetime.now(timezone.utc)
        return self.reminders.evaluate_due_reminders(profile, now_utc=now)

    # --- Phase 2: User-defined wellness areas ---

    def create_area(
        self,
        name: str,
        pattern: TrackingPattern | str,
        *,
        description: str | None = None,
        purpose: str | None = None,
        fields: Sequence[FieldDefinition] | None = None,
        default_unit: str | None = None,
        reminder_schedule: ReminderSchedule | None = None,
        now_utc: datetime | None = None,
    ) -> WellnessArea:
        """Create a new user-defined wellness area with opt-in fields."""
        profile = self.get_profile()
        cleaned_name = normalize_area_name(name)
        resolved_pattern = (
            pattern if isinstance(pattern, TrackingPattern) else TrackingPattern(pattern)
        )

        # Prevent duplicate active or paused area names (archived names may be reused).
        existing = self.repo.list_areas(
            profile.id, statuses=(AreaStatus.ACTIVE, AreaStatus.PAUSED)
        )
        if any(a.name.lower() == cleaned_name.lower() for a in existing):
            raise ValidationError(
                "duplicate_area_name",
                f"A wellness area named '{cleaned_name}' already exists.",
            )

        validated_fields = validate_field_definitions(fields or ())
        validated_schedule = validate_reminder_schedule(
            resolved_pattern, reminder_schedule or ReminderSchedule()
        )

        now_dt = now_utc or datetime.now(timezone.utc)
        now = now_dt.isoformat()
        area = WellnessArea(
            profile_id=profile.id,
            name=cleaned_name,
            pattern=resolved_pattern,
            status=AreaStatus.ACTIVE,
            description=description.strip() if description else None,
            purpose=purpose.strip() if purpose else None,
            fields=validated_fields,
            default_unit=default_unit.strip() if default_unit else None,
            reminder_schedule=validated_schedule,
            created_at=now,
            updated_at=now,
        )
        created = self.repo.create_area(area)
        if (
            created.pattern in (TrackingPattern.MEASUREMENT, TrackingPattern.ACTIVITY_LOG)
            and created.reminder_schedule.enabled
        ):
            self.reminders.ensure_next_measurement_reminder(
                profile, created, now_utc=now_dt
            )
        return created

    def list_areas(
        self,
        *,
        include_paused: bool = False,
        include_archived: bool = False,
    ) -> list[WellnessArea]:
        """List user-defined wellness areas (active only by default)."""
        profile = self.get_profile()
        statuses = [AreaStatus.ACTIVE]
        if include_paused:
            statuses.append(AreaStatus.PAUSED)
        if include_archived:
            statuses.append(AreaStatus.ARCHIVED)
        return self.repo.list_areas(profile.id, statuses=statuses)

    def get_area(self, area_id_or_name: str) -> WellnessArea | None:
        """Look up a wellness area by ID or case-insensitive name."""
        by_id = self.repo.get_area(area_id_or_name)
        if by_id is not None:
            return by_id
        profile = self.get_profile()
        return self.repo.get_area_by_name(profile.id, area_id_or_name.strip())

    def update_area(
        self,
        area_id: str,
        *,
        name: str | object = _UNSET,
        description: str | None | object = _UNSET,
        purpose: str | None | object = _UNSET,
        fields: Sequence[FieldDefinition] | object = _UNSET,
        default_unit: str | None | object = _UNSET,
        reminder_schedule: ReminderSchedule | object = _UNSET,
        now_utc: datetime | None = None,
    ) -> WellnessArea:
        """Update configuration of an existing wellness area."""
        area = self._require_area(area_id)

        if name is not _UNSET:
            assert isinstance(name, str)
            cleaned_name = normalize_area_name(name)
            if cleaned_name.lower() != area.name.lower():
                existing = self.repo.list_areas(
                    area.profile_id, statuses=(AreaStatus.ACTIVE, AreaStatus.PAUSED)
                )
                if any(
                    a.id != area.id and a.name.lower() == cleaned_name.lower()
                    for a in existing
                ):
                    raise ValidationError(
                        "duplicate_area_name",
                        f"A wellness area named '{cleaned_name}' already exists.",
                    )
            area.name = cleaned_name

        if description is not _UNSET:
            area.description = description.strip() if isinstance(description, str) and description.strip() else None

        if purpose is not _UNSET:
            area.purpose = purpose.strip() if isinstance(purpose, str) and purpose.strip() else None

        if fields is not _UNSET:
            assert not isinstance(fields, str)
            area.fields = validate_field_definitions(fields)  # type: ignore[arg-type]

        if default_unit is not _UNSET:
            area.default_unit = default_unit.strip() if isinstance(default_unit, str) and default_unit.strip() else None

        if reminder_schedule is not _UNSET:
            assert isinstance(reminder_schedule, ReminderSchedule)
            area.reminder_schedule = validate_reminder_schedule(
                area.pattern, reminder_schedule
            )

        now_dt = now_utc or datetime.now(timezone.utc)
        area.updated_at = now_dt.isoformat()
        updated = self.repo.update_area(area)
        if reminder_schedule is not _UNSET and updated.pattern in (
            TrackingPattern.MEASUREMENT,
            TrackingPattern.ACTIVITY_LOG,
        ):
            profile = self.get_profile()
            self.reminders.reschedule_area_reminders(profile, updated, now_utc=now_dt)
        return updated

    def pause_area(self, area_id: str) -> WellnessArea:
        """Pause a wellness area without deleting historical entries."""
        area = self._require_area(area_id)
        area.status = AreaStatus.PAUSED
        area.updated_at = utc_now_iso()
        return self.repo.update_area(area)

    def resume_area(self, area_id: str) -> WellnessArea:
        """Resume a paused or archived wellness area."""
        area = self._require_area(area_id)
        area.status = AreaStatus.ACTIVE
        area.updated_at = utc_now_iso()
        return self.repo.update_area(area)

    def archive_area(self, area_id: str) -> WellnessArea:
        """Archive a wellness area, hiding it from default lists while keeping history."""
        area = self._require_area(area_id)
        area.status = AreaStatus.ARCHIVED
        area.updated_at = utc_now_iso()
        return self.repo.update_area(area)

    def _require_area(self, area_id: str) -> WellnessArea:
        area = self.repo.get_area(area_id)
        if area is None:
            raise ValidationError("area_not_found", f"Wellness area '{area_id}' not found.")
        return area

    # --- Phase 3: Write flow, episodes, medications, links & revisions ---

    def log_statement(
        self,
        original_statement: str,
        items: Sequence[LogItem],
        *,
        source: EntrySource = EntrySource.CLI,
        now_utc: datetime | None = None,
    ) -> WriteResult:
        """Validate and save one or more entries from a single user statement.

        Save-when-clear: writes immediately when all required facts are present.
        Returns NEEDS_CLARIFICATION (without writing) if any required fact is missing.
        """
        if not items:
            return WriteResult(
                status=WriteStatus.NEEDS_CLARIFICATION,
                clarification_question="What would you like to log?",
                missing_fields=["items"],
            )

        profile = self.get_profile()
        active_areas = self.repo.list_areas(profile.id, statuses=(AreaStatus.ACTIVE,))
        now_dt = now_utc or datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        prepared: list[tuple[WellnessArea, LogItem, EventType, dict[str, Any]]] = []
        clarifications: list[dict[str, Any]] = []

        # Validate every item before writing anything (all-or-nothing, with per-item details).
        for idx, item in enumerate(items, start=1):
            area = self._resolve_active_area(item.area, active_areas)
            if area is None:
                area_names = ", ".join(a.name for a in active_areas)
                hint = (
                    f" Your active areas are: {area_names}."
                    if area_names
                    else " You do not have any tracking areas yet—what category would you like to add?"
                )
                label = (
                    item.medication_name
                    or (item.event_type.value if item.event_type else None)
                    or f"item {idx}"
                )
                clarifications.append(
                    {
                        "item_index": idx,
                        "item_label": label,
                        "missing_field": "area",
                        "question": f"Which tracking area is this for?{hint}",
                    }
                )
                continue

            event_type = self._resolve_event_type(area, item)

            # Medication rule: medication_name + taken_at are strictly required.
            if event_type == EventType.MEDICATION:
                med_name = (
                    item.medication_name
                    or str(item.values.get("medication_name", "")).strip()
                )
                if not med_name:
                    clarifications.append(
                        {
                            "item_index": idx,
                            "item_label": f"{area.name} medication",
                            "missing_field": "medication_name",
                            "question": "Which medication did you take?",
                        }
                    )
                    continue
                taken_raw = item.taken_at or item.started_at
                if not taken_raw:
                    clarifications.append(
                        {
                            "item_index": idx,
                            "item_label": f"medication '{med_name}'",
                            "missing_field": "taken_at",
                            "question": f"What time did you take {med_name}?",
                        }
                    )
                    continue
                values = dict(item.values)
                values["medication_name"] = med_name
                if item.dose_amount is not None:
                    values["dose_amount"] = item.dose_amount
                if item.dose_unit is not None and item.dose_unit.strip():
                    values["dose_unit"] = item.dose_unit.strip()
                validated_values = validate_entry_values(area.fields, values)
                prepared.append((area, item, event_type, validated_values))
                continue

            validated_values = validate_entry_values(area.fields, item.values)
            prepared.append((area, item, event_type, validated_values))

        if clarifications:
            missing_fields = list(
                dict.fromkeys(c["missing_field"] for c in clarifications)
            )
            if len(items) == 1 and len(clarifications) == 1:
                combined_q = clarifications[0]["question"]
            else:
                parts = [
                    f"Item {c['item_index']} ({c['item_label']}): {c['question']}"
                    for c in clarifications
                ]
                combined_q = " ".join(parts)
            return WriteResult(
                status=WriteStatus.NEEDS_CLARIFICATION,
                clarification_question=combined_q,
                missing_fields=missing_fields,
                clarifications=clarifications,
            )

        # All items clear -> save immediately.
        saved_entries: list[Entry] = []
        created_episodes_by_area: dict[str, str] = {}
        receipt_parts: list[str] = []

        for area, item, event_type, validated_values in prepared:
            started_raw = (
                (item.taken_at or item.started_at)
                if event_type == EventType.MEDICATION
                else item.started_at
            )
            started_iso = (
                validate_iso_timestamp(started_raw, field_label="started_at")
                if started_raw
                else now_iso
            )
            ended_iso = (
                validate_iso_timestamp(item.ended_at, field_label="ended_at")
                if item.ended_at
                else None
            )

            episode_status: EpisodeStatus | None = None
            episode_id = item.episode_id

            if event_type == EventType.EPISODE:
                if ended_iso is not None or item.end_precision == TimePrecision.UNKNOWN:
                    episode_status = EpisodeStatus.ENDED
                else:
                    episode_status = EpisodeStatus.ACTIVE
            elif event_type == EventType.MEDICATION and episode_id is None:
                # Attach to an episode opened in this same statement, or the sole active episode.
                if area.id in created_episodes_by_area:
                    episode_id = created_episodes_by_area[area.id]
                else:
                    open_eps = self.list_active_episodes(area.id)
                    if len(open_eps) == 1:
                        episode_id = open_eps[0].id

            entry = Entry(
                profile_id=profile.id,
                area_id=area.id,
                event_type=event_type,
                logged_at=now_iso,
                started_at=started_iso,
                start_precision=item.start_precision,
                ended_at=ended_iso,
                end_precision=item.end_precision,
                episode_id=episode_id,
                episode_status=episode_status,
                values=validated_values,
                original_statement=original_statement,
                source=source,
                uncertainty_notes=item.uncertainty_notes,
                notes=item.notes,
                tags=list(item.tags),
                created_at=now_iso,
                updated_at=now_iso,
            )
            self.repo.create_entry(entry)
            saved_entries.append(entry)

            if event_type == EventType.EPISODE and episode_status == EpisodeStatus.ACTIVE:
                created_episodes_by_area[area.id] = entry.id
                self.reminders.schedule_episode_check_in(area, entry, anchor_utc=now_dt)

            receipt_parts.append(self._format_entry_receipt(area, entry))

        # Link multi-category entries with a non-causal Relationship.
        relationships: list[Relationship] = []
        if len(saved_entries) > 1:
            first = saved_entries[0]
            for other in saved_entries[1:]:
                if other.episode_id == first.id or first.episode_id == other.id:
                    continue
                rel = Relationship(
                    source_entry_id=first.id,
                    target_entry_id=other.id,
                    kind=RelationshipKind.RELATED_TO,
                    note="Recorded from the same statement",
                    created_at=now_iso,
                )
                self.repo.create_relationship(rel)
                relationships.append(rel)

        receipt = "Saved: " + "; ".join(receipt_parts) + "."
        return WriteResult(
            status=WriteStatus.SAVED,
            entries=saved_entries,
            relationships=relationships,
            receipt=receipt,
        )

    def close_episode(
        self,
        episode_id: str,
        *,
        ended_at: str | None = None,
        end_precision: TimePrecision | None = None,
        source: EntrySource = EntrySource.CLI,
        now_utc: datetime | None = None,
    ) -> WriteResult:
        """Close an active episode. Never assumes current time when ended_at is omitted."""
        episode = self._require_entry(episode_id)
        if episode.event_type != EventType.EPISODE:
            raise ValidationError("not_an_episode", "Only episode entries can be closed.")

        if ended_at is None and end_precision != TimePrecision.UNKNOWN:
            return WriteResult(
                status=WriteStatus.NEEDS_CLARIFICATION,
                clarification_question="What time did it end?",
                missing_fields=["ended_at"],
            )

        now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
        ended_iso = (
            validate_iso_timestamp(ended_at, field_label="ended_at")
            if ended_at is not None
            else None
        )
        resolved_precision = end_precision or TimePrecision.EXACT

        prev = {
            "episode_status": episode.episode_status.value if episode.episode_status else None,
            "ended_at": episode.ended_at,
            "end_precision": episode.end_precision.value if episode.end_precision else None,
        }
        episode.episode_status = EpisodeStatus.ENDED
        episode.ended_at = ended_iso
        episode.end_precision = resolved_precision
        episode.updated_at = now_iso
        self.repo.update_entry(episode)

        new_vals = {
            "episode_status": episode.episode_status.value,
            "ended_at": episode.ended_at,
            "end_precision": episode.end_precision.value,
        }
        self._append_revision(episode.id, prev, new_vals, source, "Episode closed", now_iso)
        self.reminders.cancel_episode_reminders(
            episode.profile_id, episode.id, now_iso=now_iso
        )

        area = self.repo.get_area(episode.area_id)
        area_name = area.name if area else "Episode"
        end_desc = (
            "unknown end time"
            if resolved_precision == TimePrecision.UNKNOWN
            else f"{ended_iso} ({resolved_precision.value})"
        )
        return WriteResult(
            status=WriteStatus.SAVED,
            entries=[episode],
            receipt=f"Closed {area_name} episode (ended: {end_desc}).",
        )

    def list_active_episodes(self, area_id: str | None = None) -> list[Entry]:
        """Return currently active (unended, non-deleted) episodes."""
        profile = self.get_profile()
        entries = self.repo.list_entries(
            profile.id, area_id=area_id, event_type=EventType.EPISODE
        )
        return [e for e in entries if e.episode_status == EpisodeStatus.ACTIVE]

    def list_episode_medications(self, episode_id: str) -> list[Entry]:
        """Return medication entries logged during a specific episode."""
        episode = self._require_entry(episode_id)
        return self.repo.list_entries(
            episode.profile_id,
            episode_id=episode.id,
            event_type=EventType.MEDICATION,
        )

    def medication_elapsed_time(
        self,
        medication_name: str,
        *,
        now_utc: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Return factual elapsed time since a medication was last logged.

        Strictly factual: never calculates or advises whether another dose is safe.
        """
        profile = self.get_profile()
        meds = self.repo.list_entries(profile.id, event_type=EventType.MEDICATION)
        target = medication_name.strip().lower()
        matching = [
            m
            for m in meds
            if str(m.values.get("medication_name", "")).strip().lower() == target
            and m.started_at is not None
        ]
        if not matching:
            return None

        latest = max(matching, key=lambda m: parse_utc(m.started_at or m.logged_at))
        now = now_utc or datetime.now(timezone.utc)
        taken_dt = parse_utc(latest.started_at or latest.logged_at)
        elapsed_seconds = max(0, int((now - taken_dt).total_seconds()))
        elapsed_minutes = elapsed_seconds // 60
        hours, mins = divmod(elapsed_minutes, 60)
        elapsed_human = f"{hours}h {mins}m" if hours else f"{mins}m"

        episode_dose_count: int | None = None
        if latest.episode_id:
            episode_dose_count = sum(
                1 for m in matching if m.episode_id == latest.episode_id
            )

        return {
            "medication_name": latest.values.get("medication_name", medication_name),
            "last_taken_at": latest.started_at,
            "elapsed_minutes": elapsed_minutes,
            "elapsed_human": elapsed_human,
            "dose_amount": latest.values.get("dose_amount"),
            "dose_unit": latest.values.get("dose_unit"),
            "dose": latest.values.get("dose"),
            "episode_dose_count": episode_dose_count,
            "entry_id": latest.id,
            "episode_id": latest.episode_id,
        }

    def correct_entry(
        self,
        entry_id: str,
        *,
        updates: Mapping[str, Any],
        source: EntrySource = EntrySource.CLI,
        reason: str | None = None,
        now_utc: datetime | None = None,
    ) -> tuple[Entry, Revision]:
        """Apply an attributable correction to an entry and append a Revision."""
        entry = self._require_entry(entry_id)
        area = self._require_area(entry.area_id)
        now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()

        previous: dict[str, Any] = {}
        changed: dict[str, Any] = {}

        if "started_at" in updates:
            previous["started_at"] = entry.started_at
            entry.started_at = (
                validate_iso_timestamp(updates["started_at"], field_label="started_at")
                if updates["started_at"] is not None
                else None
            )
            changed["started_at"] = entry.started_at

        if "ended_at" in updates:
            previous["ended_at"] = entry.ended_at
            entry.ended_at = (
                validate_iso_timestamp(updates["ended_at"], field_label="ended_at")
                if updates["ended_at"] is not None
                else None
            )
            changed["ended_at"] = entry.ended_at

        if "notes" in updates:
            previous["notes"] = entry.notes
            entry.notes = updates["notes"]
            changed["notes"] = entry.notes

        if "values" in updates and isinstance(updates["values"], Mapping):
            previous["values"] = dict(entry.values)
            merged = dict(entry.values)
            merged.update(updates["values"])
            entry.values = validate_entry_values(area.fields, merged)
            changed["values"] = dict(entry.values)

        if not changed:
            raise ValidationError("no_changes", "No editable fields were provided.")

        entry.updated_at = now_iso
        self.repo.update_entry(entry)
        revision = self._append_revision(
            entry.id, previous, changed, source, reason, now_iso
        )
        return entry, revision

    def undo_last_revision(
        self,
        entry_id: str,
        *,
        source: EntrySource = EntrySource.CLI,
        now_utc: datetime | None = None,
    ) -> tuple[Entry, Revision]:
        """Revert an entry to the previous_values of its latest revision."""
        entry = self._require_entry(entry_id)
        revisions = self.repo.list_revisions(entry.id)
        if not revisions:
            raise ValidationError("no_revisions", "Entry has no revisions to undo.")

        last = revisions[-1]
        now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
        current_snapshot: dict[str, Any] = {}

        for field_name, prev_val in last.previous_values.items():
            if field_name == "started_at":
                current_snapshot["started_at"] = entry.started_at
                entry.started_at = prev_val
            elif field_name == "ended_at":
                current_snapshot["ended_at"] = entry.ended_at
                entry.ended_at = prev_val
            elif field_name == "notes":
                current_snapshot["notes"] = entry.notes
                entry.notes = prev_val
            elif field_name == "values":
                current_snapshot["values"] = dict(entry.values)
                entry.values = dict(prev_val)
            elif field_name == "deleted_at":
                current_snapshot["deleted_at"] = entry.deleted_at
                entry.deleted_at = prev_val

        entry.updated_at = now_iso
        self.repo.update_entry(entry)
        undo_rev = self._append_revision(
            entry.id,
            current_snapshot,
            dict(last.previous_values),
            source,
            f"Undo revision #{last.revision_number}",
            now_iso,
        )
        return entry, undo_rev

    def delete_entry(
        self,
        entry_id: str,
        *,
        source: EntrySource = EntrySource.CLI,
        reason: str | None = None,
        now_utc: datetime | None = None,
    ) -> WriteResult:
        """Soft-delete an entry by default and inform the user of the hard-delete option."""
        entry = self._require_entry(entry_id)
        now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
        prev = {"deleted_at": entry.deleted_at}
        entry.deleted_at = now_iso
        entry.updated_at = now_iso
        self.repo.update_entry(entry)

        self._append_revision(
            entry.id, prev, {"deleted_at": now_iso}, source, reason or "Soft-deleted", now_iso
        )
        if entry.event_type == EventType.EPISODE:
            self.reminders.cancel_episode_reminders(
                entry.profile_id, entry.id, now_iso=now_iso
            )

        return WriteResult(
            status=WriteStatus.SAVED,
            entries=[entry],
            receipt=(
                f"Removed entry {entry.id} from your active log. "
                "You can undo/restore it, or permanently hard-delete it at any time."
            ),
        )

    def restore_entry(
        self,
        entry_id: str,
        *,
        source: EntrySource = EntrySource.CLI,
        now_utc: datetime | None = None,
    ) -> Entry:
        """Restore a previously soft-deleted entry."""
        entry = self._require_entry(entry_id)
        now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
        prev = {"deleted_at": entry.deleted_at}
        entry.deleted_at = None
        entry.updated_at = now_iso
        self.repo.update_entry(entry)
        self._append_revision(
            entry.id, prev, {"deleted_at": None}, source, "Restored entry", now_iso
        )
        return entry

    def purge_entry_permanently(self, entry_id: str) -> bool:
        """Permanently hard-delete an entry and its revisions from local SQLite."""
        return self.repo.delete_entry_permanently(entry_id)

    # --- Phase 5: Summaries & user-initiated downloads ---

    def build_summary(
        self,
        *,
        area: str | None = None,
        start_iso: str | None = None,
        end_iso: str | None = None,
        now_utc: datetime | None = None,
    ) -> PeriodSummary:
        """Build a factual summary for an optional area and date range."""
        profile = self.get_profile()
        resolved_area_id: str | None = None
        if area is not None:
            found = self.get_area(area)
            if found is None:
                raise ValidationError("area_not_found", f"Wellness area '{area}' not found.")
            resolved_area_id = found.id
        return build_period_summary(
            self.repo,
            profile.id,
            area_id=resolved_area_id,
            start_iso=start_iso,
            end_iso=end_iso,
            now_utc=now_utc,
        )

    def render_summary_markdown(
        self,
        *,
        area: str | None = None,
        start_iso: str | None = None,
        end_iso: str | None = None,
        now_utc: datetime | None = None,
    ) -> str:
        """Render a Markdown period summary."""
        summary = self.build_summary(
            area=area, start_iso=start_iso, end_iso=end_iso, now_utc=now_utc
        )
        return render_summary_markdown(summary)

    def download_data(
        self,
        *,
        fmt: str,
        output_path: Path | str,
        area: str | None = None,
        start_iso: str | None = None,
        end_iso: str | None = None,
        now_utc: datetime | None = None,
    ) -> DownloadResult:
        """Write a user-initiated local download in Markdown, CSV, or JSON."""
        profile = self.get_profile()
        resolved_area_id: str | None = None
        if area is not None:
            found = self.get_area(area)
            if found is None:
                raise ValidationError("area_not_found", f"Wellness area '{area}' not found.")
            resolved_area_id = found.id
        return write_download(
            self.repo,
            profile.id,
            fmt=fmt,
            output_path=output_path,
            area_id=resolved_area_id,
            start_iso=start_iso,
            end_iso=end_iso,
            now_utc=now_utc,
        )

    # --- Helpers ---

    def _require_entry(self, entry_id: str) -> Entry:
        entry = self.repo.get_entry(entry_id)
        if entry is None:
            raise ValidationError("entry_not_found", f"Entry '{entry_id}' not found.")
        return entry

    def _append_revision(
        self,
        entry_id: str,
        previous_values: dict[str, Any],
        new_values: dict[str, Any],
        source: EntrySource,
        reason: str | None,
        now_iso: str,
    ) -> Revision:
        existing = self.repo.list_revisions(entry_id)
        rev = Revision(
            entry_id=entry_id,
            revision_number=len(existing) + 1,
            previous_values=previous_values,
            new_values=new_values,
            source=source,
            changed_at=now_iso,
            reason=reason,
        )
        return self.repo.append_revision(rev)

    @staticmethod
    def _resolve_active_area(
        area_ref: str | None, active_areas: list[WellnessArea]
    ) -> WellnessArea | None:
        if not area_ref:
            return None
        cleaned = area_ref.strip()
        for a in active_areas:
            if a.id == cleaned or a.name.lower() == cleaned.lower():
                return a
        return None

    @staticmethod
    def _resolve_event_type(area: WellnessArea, item: LogItem) -> EventType:
        if item.event_type is not None:
            return item.event_type
        if item.medication_name or "medication_name" in item.values:
            return EventType.MEDICATION
        if area.pattern == TrackingPattern.EPISODE:
            return EventType.EPISODE
        if area.pattern == TrackingPattern.MEASUREMENT:
            return EventType.MEASUREMENT
        return EventType.ACTIVITY

    @staticmethod
    def _format_entry_receipt(area: WellnessArea, entry: Entry) -> str:
        if entry.event_type == EventType.MEDICATION:
            med = entry.values.get("medication_name", "medication")
            return f"{area.name} medication '{med}' taken at {entry.started_at}"
        if entry.event_type == EventType.EPISODE:
            status = entry.episode_status.value if entry.episode_status else "active"
            extras = (
                f", values={entry.values}" if entry.values else ""
            )
            return f"{area.name} episode ({status}, started {entry.started_at}{extras})"
        extras = f" ({entry.values})" if entry.values else ""
        return f"{area.name} at {entry.started_at}{extras}"
