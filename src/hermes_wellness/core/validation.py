"""Deterministic validation rules for Hermes Wellness Core.

Contains zero built-in condition catalogs or medical/dosing rules.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Mapping, Sequence

from hermes_wellness.core.models import (
    FieldDefinition,
    FieldType,
    QuietHours,
    ReminderSchedule,
    TrackingPattern,
)

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ValidationError(ValueError):
    """Structured deterministic validation error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_area_name(name: str) -> str:
    """Trim and validate a user-defined wellness area name."""
    cleaned = name.strip()
    if not cleaned:
        raise ValidationError("empty_area_name", "Wellness area name cannot be empty.")
    if len(cleaned) > 80:
        raise ValidationError(
            "area_name_too_long",
            "Wellness area name must be 80 characters or fewer.",
        )
    return cleaned


def validate_hhmm(value: str, *, field_label: str = "time") -> str:
    """Validate a 24-hour HH:MM time string."""
    cleaned = value.strip()
    if not _HHMM_RE.match(cleaned):
        raise ValidationError(
            "invalid_time_format",
            f"Invalid {field_label} '{value}'. Expected 24-hour HH:MM format.",
        )
    return cleaned


def validate_field_definitions(
    fields: Sequence[FieldDefinition],
) -> list[FieldDefinition]:
    """Validate opt-in field definitions for a user-defined wellness area."""
    validated: list[FieldDefinition] = []
    seen_names: set[str] = set()

    for f in fields:
        fname = f.name.strip()
        if not fname:
            raise ValidationError("empty_field_name", "Field name cannot be empty.")
        key = fname.lower()
        if key in seen_names:
            raise ValidationError(
                "duplicate_field_name",
                f"Duplicate field name '{fname}' in the same wellness area.",
            )
        seen_names.add(key)

        if f.field_type == FieldType.SCALE:
            if f.min_value is not None and f.max_value is not None:
                if f.min_value >= f.max_value:
                    raise ValidationError(
                        "invalid_scale_bounds",
                        f"Scale '{fname}' min_value must be less than max_value.",
                    )
        elif f.field_type == FieldType.CHOICE:
            if not f.choices or not all(c.strip() for c in f.choices):
                raise ValidationError(
                    "invalid_choice_field",
                    f"Choice field '{fname}' must define at least one non-empty choice.",
                )

        validated.append(
            FieldDefinition(
                name=fname,
                field_type=f.field_type,
                label=f.label.strip() if f.label else None,
                unit=f.unit.strip() if f.unit else None,
                min_value=f.min_value,
                max_value=f.max_value,
                choices=[c.strip() for c in f.choices],
                opt_in=f.opt_in,
            )
        )

    return validated


def validate_reminder_schedule(
    pattern: TrackingPattern,
    schedule: ReminderSchedule,
) -> ReminderSchedule:
    """Validate optional reminder schedule against a tracking pattern."""
    validated_times = [
        validate_hhmm(t, field_label="scheduled reminder time")
        for t in schedule.scheduled_times
    ]

    if schedule.check_in_interval_minutes is not None:
        if schedule.check_in_interval_minutes <= 0:
            raise ValidationError(
                "invalid_check_in_interval",
                "Episode check-in interval must be a positive number of minutes.",
            )

    if schedule.enabled:
        if pattern == TrackingPattern.EPISODE:
            if schedule.check_in_interval_minutes is None:
                raise ValidationError(
                    "missing_check_in_interval",
                    "Enabled episode reminders require a positive check_in_interval_minutes.",
                )
        elif pattern in (TrackingPattern.MEASUREMENT, TrackingPattern.ACTIVITY_LOG):
            if not validated_times:
                raise ValidationError(
                    "missing_scheduled_times",
                    "Enabled scheduled reminders require at least one HH:MM time.",
                )

    return ReminderSchedule(
        enabled=schedule.enabled,
        check_in_interval_minutes=schedule.check_in_interval_minutes,
        scheduled_times=validated_times,
    )


def validate_iso_timestamp(value: str, *, field_label: str = "timestamp") -> str:
    """Validate an ISO-8601 timestamp and normalize to UTC ISO format."""
    cleaned = value.strip()
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(
            "invalid_timestamp",
            f"Invalid {field_label} '{value}'. Expected ISO-8601 date/time.",
        ) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def validate_quiet_hours(quiet_hours: QuietHours) -> QuietHours:
    """Validate user quiet-hours preferences."""
    if not quiet_hours.enabled:
        return QuietHours(
            enabled=False,
            start_time=quiet_hours.start_time,
            end_time=quiet_hours.end_time,
            timezone=quiet_hours.timezone or "UTC",
        )
    if not quiet_hours.start_time or not quiet_hours.end_time:
        raise ValidationError(
            "missing_quiet_hours_bounds",
            "Enabled quiet hours require both start_time and end_time (HH:MM).",
        )
    start = validate_hhmm(quiet_hours.start_time, field_label="quiet hours start_time")
    end = validate_hhmm(quiet_hours.end_time, field_label="quiet hours end_time")
    if start == end:
        raise ValidationError(
            "invalid_quiet_hours_window",
            "Quiet hours start_time and end_time must differ.",
        )
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    tz_name = (quiet_hours.timezone or "UTC").strip()
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValidationError(
            "invalid_timezone",
            f"Unknown timezone '{tz_name}'.",
        ) from exc
    return QuietHours(
        enabled=True,
        start_time=start,
        end_time=end,
        timezone=tz_name,
    )


def validate_entry_values(
    fields: Sequence[FieldDefinition],
    values: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate supplied opt-in field values without requiring omitted fields."""
    field_map = {f.name.lower(): f for f in fields}
    cleaned: dict[str, Any] = {}

    for key, val in values.items():
        if val is None:
            continue
        fdef = field_map.get(key.lower())
        if fdef is not None:
            if fdef.field_type == FieldType.SCALE:
                if not isinstance(val, (int, float)) or isinstance(val, bool):
                    raise ValidationError(
                        "invalid_scale_value",
                        f"Scale field '{fdef.name}' requires a numeric value.",
                    )
                if fdef.min_value is not None and val < fdef.min_value:
                    raise ValidationError(
                        "scale_out_of_range",
                        f"'{fdef.name}' value {val} is below minimum {fdef.min_value}.",
                    )
                if fdef.max_value is not None and val > fdef.max_value:
                    raise ValidationError(
                        "scale_out_of_range",
                        f"'{fdef.name}' value {val} exceeds maximum {fdef.max_value}.",
                    )
            elif fdef.field_type == FieldType.CHOICE and fdef.choices:
                if str(val) not in fdef.choices:
                    raise ValidationError(
                        "invalid_choice_value",
                        f"'{fdef.name}' must be one of: {', '.join(fdef.choices)}.",
                    )
            cleaned[fdef.name] = val
        else:
            cleaned[key] = val

    return cleaned
