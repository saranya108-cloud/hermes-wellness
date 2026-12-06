"""Thin v1 local CLI (hermes-wellness) delegating all logic to Wellness Core."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from hermes_wellness.core.models import (
    EntrySource,
    EventType,
    FieldDefinition,
    FieldType,
    LogItem,
    QuietHours,
    ReminderSchedule,
    TimePrecision,
    TrackingPattern,
    WriteStatus,
)
from hermes_wellness.core.service import WellnessService
from hermes_wellness.core.validation import ValidationError
from hermes_wellness.storage.sqlite_store import DEFAULT_DB_PATH, SQLiteWellnessStore


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hermes-wellness",
        description="Local-first personal wellness tracker CLI (v1).",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="Path to local SQLite database (default: ~/.hermes-wellness/wellness.db).",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # --- area ---
    area_p = sub.add_parser("area", help="Manage user-defined wellness areas.")
    area_sub = area_p.add_subparsers(dest="area_cmd", required=True)

    area_add = area_sub.add_parser("add", help="Create a user-defined tracking area.")
    area_add.add_argument("name", help="User-visible category name.")
    area_add.add_argument(
        "--pattern",
        required=True,
        choices=[p.value for p in TrackingPattern],
        help="Tracking pattern: episode, measurement, or activity_log.",
    )
    area_add.add_argument("--unit", default=None, help="Optional default unit (e.g. mmHg, lb).")
    area_add.add_argument(
        "--opt-in-pain-scale",
        action="store_true",
        help="Add an optional 1-10 pain/severity scale.",
    )
    area_add.add_argument(
        "--check-in-minutes",
        type=int,
        default=None,
        help="Optional episode check-in interval in minutes (e.g. 360 for 6 hours).",
    )
    area_add.add_argument(
        "--remind-at",
        action="append",
        default=[],
        help="Optional scheduled measurement reminder time (HH:MM, repeatable).",
    )

    area_list = area_sub.add_parser("list", help="List tracking areas.")
    area_list.add_argument("--include-paused", action="store_true")
    area_list.add_argument("--include-archived", action="store_true")

    area_upd = area_sub.add_parser("update", help="Update an existing tracking area.")
    area_upd.add_argument("area", help="Area ID or name.")
    area_upd.add_argument("--new-name", default=None)
    area_upd.add_argument("--unit", default=None)
    area_upd.add_argument("--check-in-minutes", type=int, default=None)
    area_upd.add_argument("--remind-at", action="append", default=None)
    area_upd.add_argument("--disable-reminders", action="store_true")

    for action in ("pause", "resume", "archive"):
        p = area_sub.add_parser(action, help=f"{action.capitalize()} a tracking area.")
        p.add_argument("area", help="Area ID or name.")

    # --- log ---
    log_p = sub.add_parser("log", help="Log an event, episode, measurement, or medication.")
    log_p.add_argument("--area", default=None, help="Target tracking area name or ID.")
    log_p.add_argument(
        "--statement",
        required=True,
        help="Original user statement preserved verbatim.",
    )
    log_p.add_argument(
        "--type",
        dest="event_type",
        choices=[e.value for e in EventType],
        default=None,
        help="Optional explicit event type.",
    )
    log_p.add_argument("--started-at", default=None, help="ISO-8601 start/occurrence time.")
    log_p.add_argument(
        "--start-precision",
        choices=[p.value for p in TimePrecision],
        default=TimePrecision.EXACT.value,
    )
    log_p.add_argument("--med", dest="medication_name", default=None, help="Medication name.")
    log_p.add_argument("--taken-at", default=None, help="ISO-8601 time medication was taken.")
    log_p.add_argument("--dose-amount", type=float, default=None, help="Optional factual numeric dose amount.")
    log_p.add_argument("--dose-unit", default=None, help="Optional factual dose unit (e.g., tablet, mg).")
    log_p.add_argument("--pain-scale", type=float, default=None, help="Optional pain/severity value.")
    log_p.add_argument("--value", default=None, help="Optional measurement reading value.")
    log_p.add_argument("--unit", default=None, help="Optional unit for measurement value.")
    log_p.add_argument("--duration-minutes", type=int, default=None, help="Optional duration in minutes.")
    log_p.add_argument("--notes", default=None, help="Optional free-form notes.")

    # --- episode ---
    ep_p = sub.add_parser("episode", help="Manage active episodes.")
    ep_sub = ep_p.add_subparsers(dest="ep_cmd", required=True)
    ep_close = ep_sub.add_parser("close", help="Close an active episode.")
    ep_close.add_argument("episode_id", help="Episode entry ID.")
    ep_close.add_argument("--ended-at", default=None, help="ISO-8601 ending time.")
    ep_close.add_argument(
        "--precision",
        choices=[p.value for p in TimePrecision],
        default=None,
        help="exact, approximate, or unknown.",
    )

    # --- entry ---
    ent_p = sub.add_parser("entry", help="Correct, undo, delete, restore, or purge entries.")
    ent_sub = ent_p.add_subparsers(dest="ent_cmd", required=True)

    ent_corr = ent_sub.add_parser("correct", help="Adjust an entry's timestamps, values, or notes.")
    ent_corr.add_argument("entry_id")
    ent_corr.add_argument("--started-at", default=None)
    ent_corr.add_argument("--ended-at", default=None)
    ent_corr.add_argument("--notes", default=None)
    ent_corr.add_argument("--values-json", default=None, help="JSON object of field value updates.")
    ent_corr.add_argument("--reason", default=None)

    ent_undo = ent_sub.add_parser("undo", help="Undo the latest revision on an entry.")
    ent_undo.add_argument("entry_id")

    ent_del = ent_sub.add_parser("delete", help="Soft-delete an entry (reversible; hard-delete available).")
    ent_del.add_argument("entry_id")
    ent_del.add_argument("--reason", default=None)

    ent_rest = ent_sub.add_parser("restore", help="Restore a soft-deleted entry.")
    ent_rest.add_argument("entry_id")

    ent_purge = ent_sub.add_parser("purge", help="Permanently hard-delete an entry and its revisions.")
    ent_purge.add_argument("entry_id")

    # --- med ---
    med_p = sub.add_parser("med", help="Factual medication history queries.")
    med_sub = med_p.add_subparsers(dest="med_cmd", required=True)
    med_el = med_sub.add_parser("elapsed", help="Show factual elapsed time since last logged dose.")
    med_el.add_argument("medication_name")

    # --- summary ---
    sum_p = sub.add_parser("summary", help="Print a factual Markdown summary.")
    sum_p.add_argument("--area", default=None, help="Optional area name or ID.")
    sum_p.add_argument("--start", default=None, help="Optional ISO-8601 start bound.")
    sum_p.add_argument("--end", default=None, help="Optional ISO-8601 end bound.")

    # --- export ---
    exp_p = sub.add_parser("export", help="Download tracker data locally (md, csv, json).")
    exp_p.add_argument("--format", dest="fmt", required=True, choices=["md", "csv", "json"])
    exp_p.add_argument("--output", required=True, type=Path, help="Destination file path.")
    exp_p.add_argument("--area", default=None, help="Optional area name or ID.")
    exp_p.add_argument("--start", default=None, help="Optional ISO-8601 start bound (md).")
    exp_p.add_argument("--end", default=None, help="Optional ISO-8601 end bound (md).")

    # --- quiet-hours ---
    qh_p = sub.add_parser("quiet-hours", help="Configure quiet hours.")
    qh_sub = qh_p.add_subparsers(dest="qh_cmd", required=True)
    qh_set = qh_sub.add_parser("set", help="Set quiet-hours window.")
    qh_set.add_argument("--start", required=True, help="Start time HH:MM.")
    qh_set.add_argument("--end", required=True, help="End time HH:MM.")
    qh_set.add_argument("--tz", default="UTC", help="IANA timezone name (e.g. America/Los_Angeles).")
    qh_set.add_argument("--disable", action="store_true", help="Disable quiet hours.")

    # --- reminders ---
    rem_p = sub.add_parser("reminders", help="Evaluate Core reminder queue.")
    rem_sub = rem_p.add_subparsers(dest="rem_cmd", required=True)
    rem_sub.add_parser("check", help="Evaluate and print due alerts.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    store = SQLiteWellnessStore(args.db)
    store.initialize()
    service = WellnessService(store)

    try:
        if args.command == "area":
            return _handle_area(service, args)
        if args.command == "log":
            return _handle_log(service, args)
        if args.command == "episode":
            return _handle_episode(service, args)
        if args.command == "entry":
            return _handle_entry(service, args)
        if args.command == "med":
            return _handle_med(service, args)
        if args.command == "summary":
            print(
                service.render_summary_markdown(
                    area=args.area, start_iso=args.start, end_iso=args.end
                ),
                end="",
            )
            return 0
        if args.command == "export":
            res = service.download_data(
                fmt=args.fmt,
                output_path=args.output,
                area=args.area,
                start_iso=args.start,
                end_iso=args.end,
            )
            print(res.notice)
            print(f"Exported {res.entry_count} entries ({res.format}) to {res.output_path}")
            return 0
        if args.command == "quiet-hours":
            profile = service.set_quiet_hours(
                QuietHours(
                    enabled=not args.disable,
                    start_time=args.start,
                    end_time=args.end,
                    timezone=args.tz,
                )
            )
            state = "enabled" if profile.quiet_hours.enabled else "disabled"
            print(
                f"Quiet hours {state}: {profile.quiet_hours.start_time}-{profile.quiet_hours.end_time} "
                f"({profile.quiet_hours.timezone})"
            )
            return 0
        if args.command == "reminders":
            alerts = service.evaluate_reminders()
            if not alerts:
                print("No reminders due.")
            else:
                for a in alerts:
                    print(a.message)
            return 0
    except ValidationError as exc:
        print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2

    return 0


def _handle_area(service: WellnessService, args: argparse.Namespace) -> int:
    if args.area_cmd == "add":
        fields: list[FieldDefinition] = []
        if args.opt_in_pain_scale:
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
        schedule = ReminderSchedule(
            enabled=bool(args.check_in_minutes or args.remind_at),
            check_in_interval_minutes=args.check_in_minutes,
            scheduled_times=list(args.remind_at),
        )
        area = service.create_area(
            args.name,
            args.pattern,
            fields=fields,
            default_unit=args.unit,
            reminder_schedule=schedule,
        )
        print(f"Created area '{area.name}' ({area.pattern.value}, id={area.id})")
        return 0

    if args.area_cmd == "list":
        areas = service.list_areas(
            include_paused=args.include_paused,
            include_archived=args.include_archived,
        )
        if not areas:
            print("No wellness areas configured.")
            return 0
        for a in areas:
            print(f"- {a.name} [{a.pattern.value}, {a.status.value}] (id={a.id})")
        return 0

    found = service.get_area(args.area)
    if found is None:
        raise ValidationError("area_not_found", f"Wellness area '{args.area}' not found.")
    if args.area_cmd == "update":
        kwargs: dict[str, Any] = {}
        if args.new_name is not None:
            kwargs["name"] = args.new_name
        if args.unit is not None:
            kwargs["default_unit"] = args.unit
        if args.disable_reminders or args.check_in_minutes is not None or args.remind_at is not None:
            check_in = (
                args.check_in_minutes
                if args.check_in_minutes is not None
                else found.reminder_schedule.check_in_interval_minutes
            )
            sched_times = (
                list(args.remind_at)
                if args.remind_at is not None
                else list(found.reminder_schedule.scheduled_times)
            )
            kwargs["reminder_schedule"] = ReminderSchedule(
                enabled=not args.disable_reminders and bool(check_in or sched_times),
                check_in_interval_minutes=check_in,
                scheduled_times=sched_times,
            )
        updated = service.update_area(found.id, **kwargs)
        print(f"Updated area '{updated.name}' (id={updated.id}).")
        return 0
    if args.area_cmd == "pause":
        service.pause_area(found.id)
        print(f"Paused area '{found.name}'.")
    elif args.area_cmd == "resume":
        service.resume_area(found.id)
        print(f"Resumed area '{found.name}'.")
    elif args.area_cmd == "archive":
        service.archive_area(found.id)
        print(f"Archived area '{found.name}' (historical entries preserved).")
    return 0


def _handle_log(service: WellnessService, args: argparse.Namespace) -> int:
    values: dict[str, Any] = {}
    if args.pain_scale is not None:
        values["pain_scale"] = args.pain_scale
    if args.value is not None:
        values["value"] = args.value
    if args.unit is not None:
        values["unit"] = args.unit
    if args.duration_minutes is not None:
        values["duration_minutes"] = args.duration_minutes

    item = LogItem(
        area=args.area,
        event_type=EventType(args.event_type) if args.event_type else None,
        started_at=args.started_at,
        start_precision=TimePrecision(args.start_precision),
        medication_name=args.medication_name,
        taken_at=args.taken_at,
        dose_amount=args.dose_amount,
        dose_unit=args.dose_unit,
        values=values,
        notes=args.notes,
    )
    res = service.log_statement(args.statement, [item], source=EntrySource.CLI)
    if res.status == WriteStatus.NEEDS_CLARIFICATION:
        print(f"Clarification needed: {res.clarification_question}")
        return 3
    print(res.receipt)
    for e in res.entries:
        print(f"entry_id={e.id}")
    return 0


def _handle_episode(service: WellnessService, args: argparse.Namespace) -> int:
    precision = TimePrecision(args.precision) if args.precision else None
    res = service.close_episode(
        args.episode_id,
        ended_at=args.ended_at,
        end_precision=precision,
        source=EntrySource.CLI,
    )
    if res.status == WriteStatus.NEEDS_CLARIFICATION:
        print(f"Clarification needed: {res.clarification_question}")
        return 3
    print(res.receipt)
    return 0


def _handle_entry(service: WellnessService, args: argparse.Namespace) -> int:
    if args.ent_cmd == "correct":
        updates: dict[str, Any] = {}
        if args.started_at is not None:
            updates["started_at"] = args.started_at
        if args.ended_at is not None:
            updates["ended_at"] = args.ended_at
        if args.notes is not None:
            updates["notes"] = args.notes
        if args.values_json is not None:
            updates["values"] = json.loads(args.values_json)
        entry, rev = service.correct_entry(
            args.entry_id,
            updates=updates,
            source=EntrySource.CLI,
            reason=args.reason,
        )
        print(f"Updated entry {entry.id} (revision #{rev.revision_number}).")
        return 0
    if args.ent_cmd == "undo":
        entry, rev = service.undo_last_revision(args.entry_id, source=EntrySource.CLI)
        print(f"Reverted entry {entry.id} (revision #{rev.revision_number}).")
        return 0
    if args.ent_cmd == "delete":
        res = service.delete_entry(
            args.entry_id, source=EntrySource.CLI, reason=args.reason
        )
        print(res.receipt)
        return 0
    if args.ent_cmd == "restore":
        entry = service.restore_entry(args.entry_id, source=EntrySource.CLI)
        print(f"Restored entry {entry.id}.")
        return 0
    if args.ent_cmd == "purge":
        deleted = service.purge_entry_permanently(args.entry_id)
        if deleted:
            print(f"Permanently hard-deleted entry {args.entry_id}.")
            return 0
        print(f"Entry {args.entry_id} not found.", file=sys.stderr)
        return 2
    return 0


def _handle_med(service: WellnessService, args: argparse.Namespace) -> int:
    info = service.medication_elapsed_time(args.medication_name)
    if info is None:
        print(f"No recorded logs found for '{args.medication_name}'.")
        return 0
    print(
        f"{info['medication_name']}: last logged at {info['last_taken_at']} "
        f"({info['elapsed_human']} elapsed)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
