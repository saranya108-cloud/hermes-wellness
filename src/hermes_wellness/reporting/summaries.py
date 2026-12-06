"""Factual period summaries for Hermes Wellness (Phase 5).

Summaries strictly separate:
1. Direct facts recorded by the user (counts, timestamps, durations, meds, opt-in values);
2. User-recorded notes/attributions; and
3. Cautious non-causal co-occurrences (explicitly linked entries).

They always include the source period and data-completeness caveats (such as
open episodes or unknown end times) and never diagnose or offer dosing advice.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from hermes_wellness.core.models import (
    AreaStatus,
    Entry,
    EpisodeStatus,
    EventType,
    Relationship,
    TimePrecision,
    TrackingPattern,
    WellnessArea,
)
from hermes_wellness.core.reminders import parse_utc
from hermes_wellness.storage.repository import WellnessRepository


@dataclass
class EpisodeSummaryItem:
    entry_id: str
    started_at: str | None
    ended_at: str | None
    end_precision: str | None
    status: str
    duration_minutes: int | None
    medications: list[dict[str, Any]]
    opt_in_values: dict[str, Any]
    notes: str | None


@dataclass
class AreaPeriodSummary:
    area_id: str
    area_name: str
    pattern: str
    total_entries: int
    episode_count: int = 0
    open_episode_count: int = 0
    unknown_end_count: int = 0
    monthly_counts: dict[str, int] = field(default_factory=dict)
    episodes: list[EpisodeSummaryItem] = field(default_factory=list)
    medications_logged: list[dict[str, Any]] = field(default_factory=list)
    measurement_values: list[dict[str, Any]] = field(default_factory=list)
    activity_entries: list[dict[str, Any]] = field(default_factory=list)
    user_notes: list[str] = field(default_factory=list)


@dataclass
class PeriodSummary:
    profile_id: str
    period_start: str | None
    period_end: str | None
    generated_at: str
    areas: list[AreaPeriodSummary]
    linked_co_occurrences: list[dict[str, Any]]
    completeness_notes: list[str]


def _in_period(
    entry: Entry,
    start_dt: datetime | None,
    end_dt: datetime | None,
) -> bool:
    ts = parse_utc(entry.started_at or entry.logged_at)
    if start_dt is not None and ts < start_dt:
        return False
    if end_dt is not None and ts > end_dt:
        return False
    return True


def _format_duration_minutes(minutes: int | None) -> str:
    if minutes is None:
        return "unknown"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins}m" if hours else f"{mins}m"


def build_period_summary(
    repo: WellnessRepository,
    profile_id: str,
    *,
    area_id: str | None = None,
    start_iso: str | None = None,
    end_iso: str | None = None,
    now_utc: datetime | None = None,
) -> PeriodSummary:
    """Build a structured, factual summary for a selected period (or all time)."""
    start_dt = parse_utc(start_iso) if start_iso else None
    end_dt = parse_utc(end_iso) if end_iso else None
    generated_at = (now_utc or datetime.now(timezone.utc)).isoformat()

    all_areas = repo.list_areas(
        profile_id,
        statuses=(AreaStatus.ACTIVE, AreaStatus.PAUSED, AreaStatus.ARCHIVED),
    )
    if area_id is not None:
        areas = [a for a in all_areas if a.id == area_id]
    else:
        areas = all_areas

    area_by_id = {a.id: a for a in all_areas}
    all_entries = repo.list_entries(profile_id, area_id=area_id, include_deleted=False)
    entries = [e for e in all_entries if _in_period(e, start_dt, end_dt)]

    entries_by_area: dict[str, list[Entry]] = defaultdict(list)
    entries_by_id: dict[str, Entry] = {}
    meds_by_episode: dict[str, list[Entry]] = defaultdict(list)

    for entry in entries:
        entries_by_area[entry.area_id].append(entry)
        entries_by_id[entry.id] = entry
        if entry.event_type == EventType.MEDICATION and entry.episode_id:
            meds_by_episode[entry.episode_id].append(entry)

    area_summaries: list[AreaPeriodSummary] = []
    completeness_notes: list[str] = []

    for area in areas:
        area_entries = entries_by_area.get(area.id, [])
        if not area_entries and area.status == AreaStatus.ARCHIVED:
            continue

        monthly: dict[str, int] = defaultdict(int)
        ep_items: list[EpisodeSummaryItem] = []
        meds_logged: list[dict[str, Any]] = []
        measurements: list[dict[str, Any]] = []
        activities: list[dict[str, Any]] = []
        user_notes: list[str] = []
        open_count = 0
        unknown_end_count = 0

        for e in area_entries:
            month_key = (e.started_at or e.logged_at)[:7]

            if e.notes:
                user_notes.append(f"[{e.started_at or e.logged_at}] {e.notes}")

            if e.event_type == EventType.EPISODE:
                monthly[month_key] += 1
                duration_min: int | None = None
                if e.episode_status == EpisodeStatus.ACTIVE:
                    open_count += 1
                elif e.end_precision == TimePrecision.UNKNOWN or e.ended_at is None:
                    unknown_end_count += 1
                elif e.started_at and e.ended_at:
                    delta = parse_utc(e.ended_at) - parse_utc(e.started_at)
                    duration_min = max(0, int(delta.total_seconds() // 60))

                ep_meds = [
                    {
                        "medication_name": m.values.get("medication_name"),
                        "taken_at": m.started_at,
                        "dose_amount": m.values.get("dose_amount"),
                        "dose_unit": m.values.get("dose_unit"),
                        "dose": m.values.get("dose"),
                        "response": m.values.get("response"),
                    }
                    for m in meds_by_episode.get(e.id, [])
                ]
                ep_items.append(
                    EpisodeSummaryItem(
                        entry_id=e.id,
                        started_at=e.started_at,
                        ended_at=e.ended_at,
                        end_precision=e.end_precision.value if e.end_precision else None,
                        status=e.episode_status.value if e.episode_status else "unknown",
                        duration_minutes=duration_min,
                        medications=ep_meds,
                        opt_in_values=dict(e.values),
                        notes=e.notes,
                    )
                )
            elif e.event_type == EventType.MEDICATION:
                meds_logged.append(
                    {
                        "entry_id": e.id,
                        "medication_name": e.values.get("medication_name"),
                        "taken_at": e.started_at,
                        "episode_id": e.episode_id,
                        "dose": e.values.get("dose"),
                        "response": e.values.get("response"),
                    }
                )
            elif e.event_type == EventType.MEASUREMENT:
                monthly[month_key] += 1
                measurements.append(
                    {
                        "entry_id": e.id,
                        "recorded_at": e.started_at,
                        "unit": e.values.get("unit", area.default_unit),
                        "values": dict(e.values),
                        "notes": e.notes,
                    }
                )
            else:
                monthly[month_key] += 1
                activities.append(
                    {
                        "entry_id": e.id,
                        "occurred_at": e.started_at,
                        "event_type": e.event_type.value,
                        "values": dict(e.values),
                        "notes": e.notes,
                    }
                )

        if open_count > 0:
            completeness_notes.append(
                f"{area.name}: {open_count} episode(s) are still active (no end time recorded)."
            )
        if unknown_end_count > 0:
            completeness_notes.append(
                f"{area.name}: {unknown_end_count} ended episode(s) have an unknown end time."
            )

        area_summaries.append(
            AreaPeriodSummary(
                area_id=area.id,
                area_name=area.name,
                pattern=area.pattern.value,
                total_entries=len(area_entries),
                episode_count=len(ep_items),
                open_episode_count=open_count,
                unknown_end_count=unknown_end_count,
                monthly_counts=dict(sorted(monthly.items())),
                episodes=ep_items,
                medications_logged=meds_logged,
                measurement_values=measurements,
                activity_entries=activities,
                user_notes=user_notes,
            )
        )

    # Collect non-causal relationships among entries in the selected period,
    # collapsing duplicate links for the same area/timestamp pair.
    seen_rels: set[str] = set()
    seen_pairs: set[frozenset[tuple[str, str]]] = set()
    co_occurrences: list[dict[str, Any]] = []
    for entry in entries:
        rels: list[Relationship] = repo.list_relationships(entry.id)
        for rel in rels:
            if rel.id in seen_rels:
                continue
            seen_rels.add(rel.id)
            src = entries_by_id.get(rel.source_entry_id) or repo.get_entry(rel.source_entry_id)
            tgt = entries_by_id.get(rel.target_entry_id) or repo.get_entry(rel.target_entry_id)
            if src is None or tgt is None:
                continue
            src_area = area_by_id.get(src.area_id)
            tgt_area = area_by_id.get(tgt.area_id)
            src_name = src_area.name if src_area else src.area_id
            tgt_name = tgt_area.name if tgt_area else tgt.area_id
            src_time = src.started_at or src.logged_at
            tgt_time = tgt.started_at or tgt.logged_at
            pair_key = frozenset([(src_name, src_time), (tgt_name, tgt_time)])
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            co_occurrences.append(
                {
                    "relationship_id": rel.id,
                    "kind": rel.kind.value,
                    "source_area": src_name,
                    "source_time": src_time,
                    "target_area": tgt_name,
                    "target_time": tgt_time,
                    "note": rel.note,
                }
            )

    if not entries:
        completeness_notes.append(
            "No entries were recorded in the selected period; the record is too sparse for observations."
        )

    return PeriodSummary(
        profile_id=profile_id,
        period_start=start_iso,
        period_end=end_iso,
        generated_at=generated_at,
        areas=area_summaries,
        linked_co_occurrences=co_occurrences,
        completeness_notes=completeness_notes,
    )


def render_summary_markdown(summary: PeriodSummary) -> str:
    """Render a PeriodSummary as a clean, human-readable Markdown report."""
    lines: list[str] = [
        "# Personal Wellness Summary",
        "",
        f"- **Generated:** {summary.generated_at}",
        f"- **Source period:** {summary.period_start or 'Beginning of record'} to {summary.period_end or 'Present'}",
        "- **Scope note:** Personal tracking record only — not a medical diagnosis or dosing recommendation.",
        "",
    ]

    if summary.completeness_notes:
        lines.append("## Data completeness notes")
        lines.append("")
        for note in summary.completeness_notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.append("## Recorded facts by tracking area")
    lines.append("")

    if not summary.areas:
        lines.append("_No tracking areas configured._")
        lines.append("")

    for area in summary.areas:
        lines.append(f"### {area.area_name}")
        lines.append("")
        if area.monthly_counts:
            counts_str = ", ".join(
                f"{month}: {count}" for month, count in area.monthly_counts.items()
            )
            lines.append(f"- **Monthly counts:** {counts_str}")

        if area.episodes:
            lines.append(f"- **Total episodes:** {area.episode_count}")
            for ep in area.episodes:
                dur = _format_duration_minutes(ep.duration_minutes)
                end_label = (
                    "still active"
                    if ep.status == EpisodeStatus.ACTIVE.value
                    else (
                        "unknown end time"
                        if ep.end_precision == TimePrecision.UNKNOWN.value or not ep.ended_at
                        else f"{ep.ended_at} ({ep.end_precision or 'exact'})"
                    )
                )
                meds_desc = ""
                if ep.medications:
                    med_parts = []
                    for m in ep.medications:
                        dose_str = ""
                        if m.get("dose_amount") is not None and m.get("dose_unit"):
                            amt = m["dose_amount"]
                            amt_txt = int(amt) if float(amt).is_integer() else amt
                            dose_str = f" ({amt_txt} {m['dose_unit']})"
                        elif m.get("dose"):
                            dose_str = f" ({m['dose']})"
                        med_parts.append(
                            f"{m['medication_name']}{dose_str} at {m['taken_at']}"
                        )
                    meds_desc = f" | Meds: {', '.join(med_parts)}"
                extras = f" | Details: {ep.opt_in_values}" if ep.opt_in_values else ""
                lines.append(
                    f"  - Started `{ep.started_at}` -> Ended `{end_label}` (duration: {dur}){meds_desc}{extras}"
                )

        if area.measurement_values:
            lines.append(f"- **Measurements recorded:** {len(area.measurement_values)}")
            for m in area.measurement_values:
                unit_str = f" ({m['unit']})" if m.get("unit") else ""
                lines.append(f"  - `{m['recorded_at']}`: {m['values']}{unit_str}")

        if area.activity_entries:
            lines.append(f"- **Logs recorded:** {len(area.activity_entries)}")
            for a in area.activity_entries:
                extras = f" — {a['values']}" if a["values"] else ""
                lines.append(f"  - `{a['occurred_at']}` ({a['event_type']}){extras}")

        if area.user_notes:
            lines.append("- **User-recorded notes / attributions:**")
            for note in area.user_notes:
                lines.append(f"  - {note}")

        lines.append("")

    if summary.linked_co_occurrences:
        lines.append("## Linked co-occurrences (associations only, not proven causes)")
        lines.append("")
        for co in summary.linked_co_occurrences:
            note_part = f" ({co['note']})" if co.get("note") else ""
            lines.append(
                f"- **{co['source_area']}** (`{co['source_time']}`) linked with "
                f"**{co['target_area']}** (`{co['target_time']}`){note_part}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
