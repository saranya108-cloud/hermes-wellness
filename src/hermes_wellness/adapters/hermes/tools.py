"""Hermes plugin tool handlers delegating strictly to Hermes Wellness Core.

Rules enforced here:
- Zero direct SQLite access (all operations go through WellnessService).
- Minimal-context JSON responses (never dump the full DB into LLM context).
- Always return a JSON string, even on validation or unexpected errors.
- Accept **kwargs on every handler for Hermes forward-compatibility.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from hermes_wellness.core.models import (
    EntrySource,
    EventType,
    FieldDefinition,
    FieldType,
    LogItem,
    QuietHours,
    ReminderSchedule,
    TimePrecision,
    WriteStatus,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.core.validation import ValidationError
from hermes_wellness.storage.sqlite_store import DEFAULT_DB_PATH, SQLiteWellnessStore

ServiceFactory = Callable[[], WellnessService]


def make_default_service_factory(db_path: Path | str | None = None) -> ServiceFactory:
    """Create a lazy WellnessService factory backed by local SQLite."""
    resolved = Path(db_path).expanduser() if db_path else DEFAULT_DB_PATH

    def _factory() -> WellnessService:
        store = SQLiteWellnessStore(resolved)
        store.initialize()
        return WellnessService(store)

    return _factory


def _json_error(code: str, message: str) -> str:
    return json.dumps({"ok": False, "error_code": code, "error": message})


def build_handlers(service_factory: ServiceFactory) -> dict[str, Callable[..., str]]:
    """Build all Hermes tool handler callables bound to `service_factory`."""

    def wellness_manage_area(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            action = str(args.get("action", "")).strip()
            if action == "list":
                areas = service.list_areas(
                    include_paused=bool(args.get("include_paused", False)),
                    include_archived=bool(args.get("include_archived", False)),
                )
                return json.dumps(
                    {
                        "ok": True,
                        "areas": [
                            {
                                "id": a.id,
                                "name": a.name,
                                "pattern": a.pattern.value,
                                "status": a.status.value,
                                "default_unit": a.default_unit,
                                "opt_in_fields": [f.name for f in a.fields],
                                "reminder_schedule": a.reminder_schedule.to_dict(),
                            }
                            for a in areas
                        ],
                    }
                )
            if action == "update":
                target = str(args.get("name", "")).strip()
                found = service.get_area(target)
                if found is None:
                    return _json_error("area_not_found", f"Wellness area '{target}' not found.")
                update_kwargs: dict[str, Any] = {}
                if args.get("new_name"):
                    update_kwargs["name"] = str(args["new_name"])
                if "default_unit" in args:
                    update_kwargs["default_unit"] = args.get("default_unit")
                if "opt_in_pain_scale" in args:
                    other_fields = [
                        f for f in found.fields if f.name.lower() != "pain_scale"
                    ]
                    if args.get("opt_in_pain_scale"):
                        other_fields.append(
                            FieldDefinition(
                                name="pain_scale",
                                field_type=FieldType.SCALE,
                                label="Pain (1-10)",
                                min_value=1,
                                max_value=10,
                                opt_in=True,
                            )
                        )
                    update_kwargs["fields"] = other_fields
                if any(
                    k in args
                    for k in ("reminders_enabled", "check_in_interval_minutes", "scheduled_times")
                ):
                    check_in = (
                        int(args["check_in_interval_minutes"])
                        if args.get("check_in_interval_minutes") is not None
                        else found.reminder_schedule.check_in_interval_minutes
                    )
                    sched_times = (
                        list(args["scheduled_times"])
                        if "scheduled_times" in args and args["scheduled_times"] is not None
                        else list(found.reminder_schedule.scheduled_times)
                    )
                    enabled = (
                        bool(args["reminders_enabled"])
                        if "reminders_enabled" in args and args["reminders_enabled"] is not None
                        else bool(check_in or sched_times)
                    )
                    update_kwargs["reminder_schedule"] = ReminderSchedule(
                        enabled=enabled,
                        check_in_interval_minutes=check_in,
                        scheduled_times=sched_times,
                    )
                updated = service.update_area(found.id, **update_kwargs)
                return json.dumps(
                    {
                        "ok": True,
                        "area": {
                            "id": updated.id,
                            "name": updated.name,
                            "pattern": updated.pattern.value,
                            "status": updated.status.value,
                            "default_unit": updated.default_unit,
                            "opt_in_fields": [f.name for f in updated.fields],
                            "reminder_schedule": updated.reminder_schedule.to_dict(),
                        },
                    }
                )
            if action == "create":
                name = str(args.get("name", ""))
                pattern = str(args.get("pattern", ""))
                fields: list[FieldDefinition] = []
                if args.get("opt_in_pain_scale"):
                    fields.append(
                        FieldDefinition(
                            name="pain_scale",
                            field_type=FieldType.SCALE,
                            label="Pain (1-10)",
                            min_value=1,
                            max_value=10,
                            opt_in=True,
                        )
                    )
                check_in = args.get("check_in_interval_minutes")
                sched_times = list(args.get("scheduled_times") or [])
                schedule = ReminderSchedule(
                    enabled=bool(check_in or sched_times),
                    check_in_interval_minutes=int(check_in) if check_in is not None else None,
                    scheduled_times=sched_times,
                )
                area = service.create_area(
                    name,
                    pattern,
                    fields=fields,
                    default_unit=args.get("default_unit"),
                    reminder_schedule=schedule,
                )
                return json.dumps(
                    {
                        "ok": True,
                        "area": {
                            "id": area.id,
                            "name": area.name,
                            "pattern": area.pattern.value,
                            "status": area.status.value,
                        },
                    }
                )
            if action in ("pause", "resume", "archive"):
                target = str(args.get("name", "")).strip()
                found = service.get_area(target)
                if found is None:
                    return _json_error("area_not_found", f"Wellness area '{target}' not found.")
                if action == "pause":
                    updated = service.pause_area(found.id)
                elif action == "resume":
                    updated = service.resume_area(found.id)
                else:
                    updated = service.archive_area(found.id)
                return json.dumps(
                    {
                        "ok": True,
                        "area": {
                            "id": updated.id,
                            "name": updated.name,
                            "status": updated.status.value,
                        },
                    }
                )
            return _json_error("invalid_action", f"Unsupported action '{action}'.")
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_log(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            statement = str(args.get("original_statement", "")).strip()
            raw_items = args.get("items") or []
            items: list[LogItem] = []
            for raw in raw_items:
                items.append(
                    LogItem(
                        area=raw.get("area"),
                        event_type=EventType(raw["event_type"]) if raw.get("event_type") else None,
                        started_at=raw.get("started_at"),
                        start_precision=TimePrecision(raw.get("start_precision", "exact")),
                        episode_id=raw.get("episode_id"),
                        medication_name=raw.get("medication_name"),
                        taken_at=raw.get("taken_at"),
                        dose_amount=raw.get("dose_amount"),
                        dose_unit=raw.get("dose_unit"),
                        values=dict(raw.get("values") or {}),
                        notes=raw.get("notes"),
                        tags=list(raw.get("tags") or []),
                    )
                )
            res = service.log_statement(
                statement, items, source=EntrySource.HERMES_CHAT
            )
            if res.status == WriteStatus.NEEDS_CLARIFICATION:
                return json.dumps(
                    {
                        "ok": False,
                        "status": res.status.value,
                        "clarification_question": res.clarification_question,
                        "missing_fields": res.missing_fields,
                        "clarifications": res.clarifications,
                    }
                )
            return json.dumps(
                {
                    "ok": True,
                    "status": res.status.value,
                    "receipt": res.receipt,
                    "entry_ids": [e.id for e in res.entries],
                    "linked_count": len(res.relationships),
                }
            )
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_close_episode(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            episode_id = args.get("episode_id")
            if not episode_id:
                area_ref = args.get("area")
                area = service.get_area(str(area_ref)) if area_ref else None
                active = service.list_active_episodes(area.id if area else None)
                if len(active) == 1:
                    episode_id = active[0].id
                elif not active:
                    return _json_error("no_active_episode", "No active episode found to close.")
                else:
                    return json.dumps(
                        {
                            "ok": False,
                            "status": WriteStatus.NEEDS_CLARIFICATION.value,
                            "clarification_question": "Multiple episodes are active. Which episode ended?",
                            "active_episode_ids": [e.id for e in active],
                        }
                    )

            precision = (
                TimePrecision(args["end_precision"]) if args.get("end_precision") else None
            )
            res = service.close_episode(
                str(episode_id),
                ended_at=args.get("ended_at"),
                end_precision=precision,
                source=EntrySource.HERMES_CHAT,
            )
            if res.status == WriteStatus.NEEDS_CLARIFICATION:
                return json.dumps(
                    {
                        "ok": False,
                        "status": res.status.value,
                        "clarification_question": res.clarification_question,
                        "missing_fields": res.missing_fields,
                        "clarifications": res.clarifications,
                    }
                )
            return json.dumps(
                {
                    "ok": True,
                    "status": res.status.value,
                    "receipt": res.receipt,
                    "episode_id": res.entries[0].id,
                }
            )
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_correct_entry(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            action = str(args.get("action", "")).strip()
            entry_id = str(args.get("entry_id", "")).strip()
            if action == "undo":
                entry, rev = service.undo_last_revision(
                    entry_id, source=EntrySource.HERMES_CHAT
                )
                return json.dumps(
                    {
                        "ok": True,
                        "entry_id": entry.id,
                        "revision_number": rev.revision_number,
                        "receipt": f"Undid last change on entry {entry.id} (revision #{rev.revision_number}).",
                    }
                )
            if action == "correct":
                updates: dict[str, Any] = {}
                for key in ("started_at", "ended_at", "values", "notes"):
                    if key in args and args[key] is not None:
                        updates[key] = args[key]
                entry, rev = service.correct_entry(
                    entry_id,
                    updates=updates,
                    source=EntrySource.HERMES_CHAT,
                    reason=args.get("reason"),
                )
                return json.dumps(
                    {
                        "ok": True,
                        "entry_id": entry.id,
                        "revision_number": rev.revision_number,
                        "receipt": f"Updated entry {entry.id} (revision #{rev.revision_number}).",
                    }
                )
            return _json_error("invalid_action", f"Unsupported action '{action}'.")
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_delete_entry(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            action = str(args.get("action", "")).strip()
            entry_id = str(args.get("entry_id", "")).strip()
            if action == "delete":
                res = service.delete_entry(
                    entry_id, source=EntrySource.HERMES_CHAT, reason=args.get("reason")
                )
                return json.dumps(
                    {"ok": True, "entry_id": entry_id, "receipt": res.receipt}
                )
            if action == "restore":
                entry = service.restore_entry(entry_id, source=EntrySource.HERMES_CHAT)
                return json.dumps(
                    {"ok": True, "entry_id": entry.id, "receipt": f"Restored entry {entry.id}."}
                )
            if action == "purge":
                removed = service.purge_entry_permanently(entry_id)
                if not removed:
                    return _json_error("entry_not_found", f"Entry '{entry_id}' not found.")
                return json.dumps(
                    {
                        "ok": True,
                        "entry_id": entry_id,
                        "receipt": f"Permanently hard-deleted entry {entry_id}.",
                    }
                )
            return _json_error("invalid_action", f"Unsupported action '{action}'.")
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_med_elapsed(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            med_name = str(args.get("medication_name", "")).strip()
            info = service.medication_elapsed_time(med_name)
            if info is None:
                return json.dumps(
                    {
                        "ok": True,
                        "found": False,
                        "message": f"No recorded logs found for '{med_name}'.",
                    }
                )
            return json.dumps({"ok": True, "found": True, **info})
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_summary(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            md = service.render_summary_markdown(
                area=args.get("area"),
                start_iso=args.get("start_iso"),
                end_iso=args.get("end_iso"),
            )
            return json.dumps({"ok": True, "summary_markdown": md})
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_export(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            res = service.download_data(
                fmt=str(args.get("format", "")),
                output_path=str(args.get("output_path", "")),
                area=args.get("area"),
                start_iso=args.get("start_iso"),
                end_iso=args.get("end_iso"),
            )
            return json.dumps(
                {
                    "ok": True,
                    "format": res.format,
                    "output_path": str(res.output_path),
                    "entry_count": res.entry_count,
                    "privacy_notice": res.notice,
                }
            )
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    def wellness_reminders(args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = service_factory()
            action = str(args.get("action", "")).strip()
            if action == "set_quiet_hours":
                profile = service.set_quiet_hours(
                    QuietHours(
                        enabled=bool(args.get("enabled", True)),
                        start_time=args.get("start_time"),
                        end_time=args.get("end_time"),
                        timezone=str(args.get("timezone") or "UTC"),
                    )
                )
                return json.dumps(
                    {"ok": True, "quiet_hours": profile.quiet_hours.to_dict()}
                )
            if action == "evaluate":
                alerts = service.evaluate_reminders()
                return json.dumps(
                    {
                        "ok": True,
                        "alerts": [
                            {
                                "reminder_id": a.reminder_id,
                                "area_name": a.area_name,
                                "kind": a.kind.value,
                                "message": a.message,
                                "episode_id": a.episode_id,
                                "delivered_at": a.delivered_at,
                            }
                            for a in alerts
                        ],
                    }
                )
            return _json_error("invalid_action", f"Unsupported action '{action}'.")
        except (ValidationError, ValueError) as exc:
            code = exc.code if isinstance(exc, ValidationError) else "invalid_input"
            return _json_error(code, str(exc))

    return {
        "wellness_manage_area": wellness_manage_area,
        "wellness_log": wellness_log,
        "wellness_close_episode": wellness_close_episode,
        "wellness_correct_entry": wellness_correct_entry,
        "wellness_delete_entry": wellness_delete_entry,
        "wellness_med_elapsed": wellness_med_elapsed,
        "wellness_summary": wellness_summary,
        "wellness_export": wellness_export,
        "wellness_reminders": wellness_reminders,
    }
