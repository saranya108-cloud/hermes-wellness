"""Core-owned reminder and quiet-hours state machine (Phase 4).

Deterministic rules:
- Quiet hours are evaluated in the user's configured timezone, including
  overnight windows spanning midnight (e.g., 22:00 to 07:00).
- Episode check-ins are anchored to logged_at + check_in_interval_minutes.
  If due during quiet hours, they transition to HELD_FOR_QUIET_HOURS and are
  delivered ONCE when quiet hours end (deduplicated across multiple elapsed
  intervals). Silence never closes an episode.
- Scheduled measurement reminders are sent once. If due during quiet hours or
  unanswered, they are marked SKIPPED and advance cleanly to the next scheduled
  time without nagging or creating "missed" entries.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EpisodeStatus,
    Profile,
    QuietHours,
    ReminderKind,
    ReminderState,
    ReminderStatus,
    TrackingPattern,
    WellnessArea,
    utc_now_iso,
)
from hermes_wellness.storage.repository import WellnessRepository


@dataclass
class DueAlert:
    """An outbound alert emitted by Core for delivery by CLI or Hermes."""

    reminder_id: str
    area_id: str
    area_name: str
    kind: ReminderKind
    message: str
    due_at: str
    delivered_at: str
    episode_id: str | None = None


def parse_utc(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_hhmm(hhmm: str) -> time:
    hour_str, minute_str = hhmm.split(":")
    return time(int(hour_str), int(minute_str))


def is_in_quiet_hours(dt_utc: datetime, quiet_hours: QuietHours) -> bool:
    """Return True if dt_utc falls inside the user's configured quiet hours."""
    if not quiet_hours.enabled or not quiet_hours.start_time or not quiet_hours.end_time:
        return False

    tz = ZoneInfo(quiet_hours.timezone or "UTC")
    local_t = dt_utc.astimezone(tz).time().replace(second=0, microsecond=0)
    start = _parse_hhmm(quiet_hours.start_time)
    end = _parse_hhmm(quiet_hours.end_time)

    if start < end:
        return start <= local_t < end
    # Overnight window spanning midnight (e.g., 22:00 to 07:00)
    return local_t >= start or local_t < end


def next_measurement_due_at(
    scheduled_times: list[str],
    tz_name: str,
    *,
    after_utc: datetime,
) -> datetime | None:
    """Compute the earliest scheduled measurement UTC datetime strictly after after_utc."""
    if not scheduled_times:
        return None

    tz = ZoneInfo(tz_name or "UTC")
    local_after = after_utc.astimezone(tz)
    candidates: list[datetime] = []

    for day_offset in (0, 1):
        day = (local_after + timedelta(days=day_offset)).date()
        for hhmm in scheduled_times:
            t = _parse_hhmm(hhmm)
            candidate_local = datetime(
                day.year, day.month, day.day, t.hour, t.minute, tzinfo=tz
            )
            candidate_utc = candidate_local.astimezone(timezone.utc)
            if candidate_utc > after_utc:
                candidates.append(candidate_utc)

    return min(candidates) if candidates else None


class ReminderEngine:
    """Deterministic Core reminder scheduler and quiet-hours evaluator."""

    def __init__(self, repo: WellnessRepository) -> None:
        self.repo = repo

    def schedule_episode_check_in(
        self,
        area: WellnessArea,
        episode: Entry,
        *,
        anchor_utc: datetime | None = None,
    ) -> ReminderState | None:
        """Schedule an episode check-in anchored to logged_at (or explicit anchor)."""
        if (
            area.pattern != TrackingPattern.EPISODE
            or not area.reminder_schedule.enabled
            or not area.reminder_schedule.check_in_interval_minutes
        ):
            return None

        anchor = anchor_utc or parse_utc(episode.logged_at)
        due = anchor + timedelta(
            minutes=area.reminder_schedule.check_in_interval_minutes
        )
        now_iso = anchor.isoformat()
        reminder = ReminderState(
            profile_id=area.profile_id,
            area_id=area.id,
            kind=ReminderKind.EPISODE_CHECK_IN,
            due_at=due.isoformat(),
            status=ReminderStatus.PENDING,
            episode_id=episode.id,
            created_at=now_iso,
            updated_at=now_iso,
        )
        return self.repo.save_reminder(reminder)

    def reschedule_area_reminders(
        self,
        profile: Profile,
        area: WellnessArea,
        *,
        now_utc: datetime,
    ) -> ReminderState | None:
        """Cancel pending scheduled reminders for an area and re-queue if enabled."""
        now_iso = now_utc.isoformat()
        pending = self.repo.list_reminders(
            profile.id,
            statuses=(ReminderStatus.PENDING,),
            area_id=area.id,
        )
        for rem in pending:
            if rem.kind == ReminderKind.SCHEDULED_MEASUREMENT:
                rem.status = ReminderStatus.CANCELLED
                rem.updated_at = now_iso
                self.repo.save_reminder(rem)
        return self.ensure_next_measurement_reminder(profile, area, now_utc=now_utc)

    def cancel_episode_reminders(
        self,
        profile_id: str,
        episode_id: str,
        *,
        now_iso: str | None = None,
    ) -> int:
        """Cancel any active/held check-in reminders when an episode closes or deletes."""
        ts = now_iso or utc_now_iso()
        active = self.repo.list_reminders(
            profile_id,
            statuses=(ReminderStatus.PENDING, ReminderStatus.HELD_FOR_QUIET_HOURS),
            episode_id=episode_id,
        )
        for rem in active:
            rem.status = ReminderStatus.CANCELLED
            rem.updated_at = ts
            self.repo.save_reminder(rem)
        return len(active)

    def ensure_next_measurement_reminder(
        self,
        profile: Profile,
        area: WellnessArea,
        *,
        now_utc: datetime,
    ) -> ReminderState | None:
        """Ensure an active measurement or activity_log area has its next scheduled reminder queued."""
        if (
            area.status != AreaStatus.ACTIVE
            or area.pattern not in (TrackingPattern.MEASUREMENT, TrackingPattern.ACTIVITY_LOG)
            or not area.reminder_schedule.enabled
            or not area.reminder_schedule.scheduled_times
        ):
            return None

        existing = self.repo.list_reminders(
            profile.id,
            statuses=(ReminderStatus.PENDING,),
            area_id=area.id,
        )
        if existing:
            return existing[0]

        next_due = next_measurement_due_at(
            area.reminder_schedule.scheduled_times,
            profile.quiet_hours.timezone,
            after_utc=now_utc,
        )
        if next_due is None:
            return None

        now_iso = now_utc.isoformat()
        reminder = ReminderState(
            profile_id=profile.id,
            area_id=area.id,
            kind=ReminderKind.SCHEDULED_MEASUREMENT,
            due_at=next_due.isoformat(),
            status=ReminderStatus.PENDING,
            created_at=now_iso,
            updated_at=now_iso,
        )
        return self.repo.save_reminder(reminder)

    def reschedule_area_reminders(
        self,
        profile: Profile,
        area: WellnessArea,
        *,
        now_utc: datetime,
    ) -> ReminderState | None:
        """Cancel pending scheduled reminders for an area and re-queue if enabled."""
        now_iso = now_utc.isoformat()
        pending = self.repo.list_reminders(
            profile.id,
            statuses=(ReminderStatus.PENDING,),
            area_id=area.id,
        )
        for rem in pending:
            if rem.kind == ReminderKind.SCHEDULED_MEASUREMENT:
                rem.status = ReminderStatus.CANCELLED
                rem.updated_at = now_iso
                self.repo.save_reminder(rem)
        return self.ensure_next_measurement_reminder(profile, area, now_utc=now_utc)

    def evaluate_due_reminders(
        self,
        profile: Profile,
        *,
        now_utc: datetime,
    ) -> list[DueAlert]:
        """Evaluate all pending/held reminders at `now_utc` and return due alerts.

        Never emits alerts during quiet hours.
        """
        now_iso = now_utc.isoformat()
        in_quiet = is_in_quiet_hours(now_utc, profile.quiet_hours)

        candidates = self.repo.list_reminders(
            profile.id,
            statuses=(ReminderStatus.PENDING, ReminderStatus.HELD_FOR_QUIET_HOURS),
        )
        due_items = [r for r in candidates if parse_utc(r.due_at) <= now_utc]

        if not due_items:
            return []

        if in_quiet:
            for rem in due_items:
                if rem.kind == ReminderKind.EPISODE_CHECK_IN:
                    if rem.status != ReminderStatus.HELD_FOR_QUIET_HOURS:
                        rem.status = ReminderStatus.HELD_FOR_QUIET_HOURS
                        rem.updated_at = now_iso
                        self.repo.save_reminder(rem)
                elif rem.kind == ReminderKind.SCHEDULED_MEASUREMENT:
                    # Stale measurement reminders during quiet hours are skipped, never held.
                    rem.status = ReminderStatus.SKIPPED
                    rem.updated_at = now_iso
                    self.repo.save_reminder(rem)
                    area = self.repo.get_area(rem.area_id)
                    if area is not None:
                        self.ensure_next_measurement_reminder(
                            profile, area, now_utc=now_utc
                        )
            return []

        # Outside quiet hours: process due + held reminders.
        alerts: list[DueAlert] = []
        episode_groups: dict[str, list[ReminderState]] = {}
        measurement_items: list[ReminderState] = []

        for rem in due_items:
            if rem.kind == ReminderKind.EPISODE_CHECK_IN:
                key = rem.episode_id or rem.id
                episode_groups.setdefault(key, []).append(rem)
            elif rem.kind == ReminderKind.SCHEDULED_MEASUREMENT:
                measurement_items.append(rem)

        # 1. Deduplicated episode check-ins (at most 1 alert per open episode).
        for ep_id, group in episode_groups.items():
            episode = self.repo.get_entry(ep_id) if group[0].episode_id else None
            area = self.repo.get_area(group[0].area_id)

            if (
                episode is None
                or episode.deleted_at is not None
                or episode.episode_status != EpisodeStatus.ACTIVE
                or area is None
                or area.status != AreaStatus.ACTIVE
            ):
                for rem in group:
                    rem.status = ReminderStatus.CANCELLED
                    rem.updated_at = now_iso
                    self.repo.save_reminder(rem)
                continue

            # Emit the latest due/held reminder once; cancel any older duplicates.
            primary = group[-1]
            for dup in group[:-1]:
                dup.status = ReminderStatus.CANCELLED
                dup.updated_at = now_iso
                self.repo.save_reminder(dup)

            primary.status = ReminderStatus.DELIVERED
            primary.delivered_at = now_iso
            primary.updated_at = now_iso
            self.repo.save_reminder(primary)

            start_desc = episode.started_at or episode.logged_at
            alerts.append(
                DueAlert(
                    reminder_id=primary.id,
                    area_id=area.id,
                    area_name=area.name,
                    kind=ReminderKind.EPISODE_CHECK_IN,
                    message=(
                        f"Check-in: Is your {area.name} that started at "
                        f"{start_desc} still active?"
                    ),
                    due_at=primary.due_at,
                    delivered_at=now_iso,
                    episode_id=episode.id,
                )
            )

            # Schedule the next check-in forward from delivery time.
            self.schedule_episode_check_in(area, episode, anchor_utc=now_utc)

        # 2. One-shot scheduled measurement reminders.
        for rem in measurement_items:
            area = self.repo.get_area(rem.area_id)
            if area is None or area.status != AreaStatus.ACTIVE:
                rem.status = ReminderStatus.CANCELLED
                rem.updated_at = now_iso
                self.repo.save_reminder(rem)
                continue

            # If its scheduled time fell inside quiet hours, skip rather than send late.
            if is_in_quiet_hours(parse_utc(rem.due_at), profile.quiet_hours):
                rem.status = ReminderStatus.SKIPPED
                rem.updated_at = now_iso
                self.repo.save_reminder(rem)
                self.ensure_next_measurement_reminder(profile, area, now_utc=now_utc)
                continue

            rem.status = ReminderStatus.DELIVERED
            rem.delivered_at = now_iso
            rem.updated_at = now_iso
            self.repo.save_reminder(rem)

            msg = (
                f"Reminder: Time to log your {area.name} measurement."
                if area.pattern == TrackingPattern.MEASUREMENT
                else f"Reminder: Time for your {area.name} log."
            )
            alerts.append(
                DueAlert(
                    reminder_id=rem.id,
                    area_id=area.id,
                    area_name=area.name,
                    kind=ReminderKind.SCHEDULED_MEASUREMENT,
                    message=msg,
                    due_at=rem.due_at,
                    delivered_at=now_iso,
                )
            )
            self.ensure_next_measurement_reminder(profile, area, now_utc=now_utc)

        return alerts
