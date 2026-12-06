"""User-initiated local downloads (Markdown, CSV, JSON) for Hermes Wellness (Phase 5).

Downloads are always user-initiated, written locally to the path chosen by the
user, and accompanied by a clear privacy notice.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from hermes_wellness.core.models import AreaStatus, Entry
from hermes_wellness.reporting.summaries import (
    build_period_summary,
    render_summary_markdown,
)
from hermes_wellness.storage.repository import WellnessRepository

PRIVACY_DOWNLOAD_NOTICE = (
    "Notice: This downloaded file may contain sensitive personal wellness "
    "information and is stored outside Hermes Wellness's local database "
    "protections. You control whether to keep it private or share it."
)

SUPPORTED_FORMATS = ("md", "markdown", "csv", "json")


@dataclass
class DownloadResult:
    format: str
    output_path: Path
    notice: str
    entry_count: int


def export_markdown(
    repo: WellnessRepository,
    profile_id: str,
    *,
    area_id: str | None = None,
    start_iso: str | None = None,
    end_iso: str | None = None,
    now_utc: datetime | None = None,
) -> tuple[str, int]:
    """Generate a Markdown summary string and total exported entry count."""
    summary = build_period_summary(
        repo,
        profile_id,
        area_id=area_id,
        start_iso=start_iso,
        end_iso=end_iso,
        now_utc=now_utc,
    )
    count = sum(a.total_entries for a in summary.areas)
    return render_summary_markdown(summary), count


def export_csv(
    repo: WellnessRepository,
    profile_id: str,
    *,
    area_id: str | None = None,
) -> tuple[str, int]:
    """Generate a flat, spreadsheet-friendly CSV export of current entries."""
    areas = {
        a.id: a
        for a in repo.list_areas(
            profile_id,
            statuses=(AreaStatus.ACTIVE, AreaStatus.PAUSED, AreaStatus.ARCHIVED),
        )
    }
    entries = repo.list_entries(profile_id, area_id=area_id, include_deleted=False)

    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=[
            "entry_id",
            "area_name",
            "event_type",
            "started_at",
            "start_precision",
            "ended_at",
            "end_precision",
            "logged_at",
            "episode_id",
            "episode_status",
            "values_json",
            "unit",
            "original_statement",
            "notes",
            "source",
        ],
    )
    writer.writeheader()
    for e in entries:
        area = areas.get(e.area_id)
        writer.writerow(
            {
                "entry_id": e.id,
                "area_name": area.name if area else e.area_id,
                "event_type": e.event_type.value,
                "started_at": e.started_at or "",
                "start_precision": e.start_precision.value,
                "ended_at": e.ended_at or "",
                "end_precision": e.end_precision.value if e.end_precision else "",
                "logged_at": e.logged_at,
                "episode_id": e.episode_id or "",
                "episode_status": e.episode_status.value if e.episode_status else "",
                "values_json": json.dumps(e.values, sort_keys=True),
                "unit": e.values.get("unit", area.default_unit if area else "") or "",
                "original_statement": e.original_statement,
                "notes": e.notes or "",
                "source": e.source.value,
            }
        )
    return buf.getvalue(), len(entries)


def export_json(
    repo: WellnessRepository,
    profile_id: str,
    *,
    area_id: str | None = None,
    now_utc: datetime | None = None,
) -> tuple[str, int]:
    """Generate a lossless JSON archive including areas, entries, links, and revisions."""
    profile = repo.get_or_create_default_profile()
    areas = repo.list_areas(
        profile_id,
        statuses=(AreaStatus.ACTIVE, AreaStatus.PAUSED, AreaStatus.ARCHIVED),
    )
    if area_id is not None:
        areas = [a for a in areas if a.id == area_id]

    entries: list[Entry] = repo.list_entries(
        profile_id, area_id=area_id, include_deleted=False
    )

    revisions_payload: list[dict[str, Any]] = []
    relationships_payload: list[dict[str, Any]] = []
    seen_rels: set[str] = set()

    for e in entries:
        for rev in repo.list_revisions(e.id):
            revisions_payload.append(
                {
                    "id": rev.id,
                    "entry_id": rev.entry_id,
                    "revision_number": rev.revision_number,
                    "previous_values": rev.previous_values,
                    "new_values": rev.new_values,
                    "changed_at": rev.changed_at,
                    "source": rev.source.value,
                    "reason": rev.reason,
                }
            )
        for rel in repo.list_relationships(e.id):
            if rel.id in seen_rels:
                continue
            seen_rels.add(rel.id)
            relationships_payload.append(
                {
                    "id": rel.id,
                    "source_entry_id": rel.source_entry_id,
                    "target_entry_id": rel.target_entry_id,
                    "kind": rel.kind.value,
                    "note": rel.note,
                    "created_at": rel.created_at,
                }
            )

    payload = {
        "export_version": 1,
        "exported_at": (now_utc or datetime.now(timezone.utc)).isoformat(),
        "privacy_notice": PRIVACY_DOWNLOAD_NOTICE,
        "profile": {
            "id": profile.id,
            "display_name": profile.display_name,
            "quiet_hours": profile.quiet_hours.to_dict(),
        },
        "wellness_areas": [
            {
                "id": a.id,
                "name": a.name,
                "pattern": a.pattern.value,
                "status": a.status.value,
                "description": a.description,
                "purpose": a.purpose,
                "default_unit": a.default_unit,
                "fields": [f.to_dict() for f in a.fields],
                "reminder_schedule": a.reminder_schedule.to_dict(),
                "created_at": a.created_at,
                "updated_at": a.updated_at,
            }
            for a in areas
        ],
        "entries": [
            {
                "id": e.id,
                "area_id": e.area_id,
                "event_type": e.event_type.value,
                "started_at": e.started_at,
                "start_precision": e.start_precision.value,
                "ended_at": e.ended_at,
                "end_precision": e.end_precision.value if e.end_precision else None,
                "logged_at": e.logged_at,
                "episode_id": e.episode_id,
                "episode_status": e.episode_status.value if e.episode_status else None,
                "values": e.values,
                "original_statement": e.original_statement,
                "source": e.source.value,
                "interpretation_status": e.interpretation_status,
                "uncertainty_notes": e.uncertainty_notes,
                "notes": e.notes,
                "tags": e.tags,
                "created_at": e.created_at,
                "updated_at": e.updated_at,
            }
            for e in entries
        ],
        "relationships": relationships_payload,
        "revisions": revisions_payload,
    }
    return json.dumps(payload, indent=2, sort_keys=False) + "\n", len(entries)


def write_download(
    repo: WellnessRepository,
    profile_id: str,
    *,
    fmt: str,
    output_path: Path | str,
    area_id: str | None = None,
    start_iso: str | None = None,
    end_iso: str | None = None,
    now_utc: datetime | None = None,
) -> DownloadResult:
    """Write a user-initiated local download file in md, csv, or json format."""
    norm_fmt = fmt.strip().lower()
    if norm_fmt not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported download format '{fmt}'. Choose from: md, csv, json."
        )

    if norm_fmt in ("md", "markdown"):
        content, count = export_markdown(
            repo,
            profile_id,
            area_id=area_id,
            start_iso=start_iso,
            end_iso=end_iso,
            now_utc=now_utc,
        )
        canonical_fmt = "md"
    elif norm_fmt == "csv":
        content, count = export_csv(repo, profile_id, area_id=area_id)
        canonical_fmt = "csv"
    else:
        content, count = export_json(
            repo, profile_id, area_id=area_id, now_utc=now_utc
        )
        canonical_fmt = "json"

    dest = Path(output_path).expanduser()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")

    return DownloadResult(
        format=canonical_fmt,
        output_path=dest,
        notice=PRIVACY_DOWNLOAD_NOTICE,
        entry_count=count,
    )
