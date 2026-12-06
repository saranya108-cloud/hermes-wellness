"""LLM-visible JSON schemas for Hermes Wellness plugin tools."""

from __future__ import annotations

WELLNESS_MANAGE_AREA = {
    "name": "wellness_manage_area",
    "description": (
        "Create, list, update, pause, resume, or archive user-defined wellness "
        "tracking areas. There are zero built-in conditions; every category is "
        "created by the user with strictly opt-in optional fields."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["create", "list", "update", "pause", "resume", "archive"],
                "description": "Operation to perform on wellness areas.",
            },
            "name": {
                "type": "string",
                "description": "User-visible tracking category name or ID (for create/update/pause/resume/archive).",
            },
            "new_name": {
                "type": "string",
                "description": "Optional new name when action='update'.",
            },
            "pattern": {
                "type": "string",
                "enum": ["episode", "measurement", "activity_log"],
                "description": (
                    "Internal tracking pattern selected from conversational setup "
                    "(do not expose technical jargon to the user)."
                ),
            },
            "default_unit": {
                "type": "string",
                "description": "Optional default unit (e.g., mmHg, lb, mg/dL).",
            },
            "opt_in_pain_scale": {
                "type": "boolean",
                "description": "If true, enables an opt-in 1-10 pain/severity scale.",
            },
            "reminders_enabled": {
                "type": "boolean",
                "description": "Optional explicit toggle to enable or disable reminders when updating an area.",
            },
            "check_in_interval_minutes": {
                "type": "integer",
                "description": "Optional episode check-in interval in minutes (e.g., 360 for 6 hours).",
            },
            "scheduled_times": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional HH:MM reminder times for scheduled measurements or activity logs.",
            },
            "include_paused": {"type": "boolean"},
            "include_archived": {"type": "boolean"},
        },
        "required": ["action"],
    },
}

WELLNESS_LOG = {
    "name": "wellness_log",
    "description": (
        "Log one or more wellness entries from a single user statement. "
        "Saves immediately when required facts are clear and returns a concise receipt. "
        "Returns needs_clarification (without saving) if a required fact is missing "
        "(such as medication taken_at time or ambiguous area). Never guess omitted opt-in fields."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "original_statement": {
                "type": "string",
                "description": "The user's verbatim statement to preserve alongside structured data.",
            },
            "items": {
                "type": "array",
                "description": "One or more structured entries extracted from the statement.",
                "items": {
                    "type": "object",
                    "properties": {
                        "area": {"type": "string", "description": "Target wellness area name or ID."},
                        "event_type": {
                            "type": "string",
                            "enum": ["episode", "measurement", "activity", "medication", "observation", "note"],
                        },
                        "started_at": {"type": "string", "description": "ISO-8601 occurrence/start time."},
                        "start_precision": {
                            "type": "string",
                            "enum": ["exact", "approximate", "unknown"],
                        },
                        "episode_id": {"type": "string"},
                        "medication_name": {"type": "string"},
                        "taken_at": {"type": "string", "description": "ISO-8601 time medication was taken (required for medications)."},
                        "dose_amount": {"type": "number", "description": "Optional factual numeric dose amount (e.g., 1 or 440)."},
                        "dose_unit": {"type": "string", "description": "Optional factual dose unit (e.g., tablet, mg)."},
                        "values": {
                            "type": "object",
                            "description": "Opt-in structured values explicitly supplied by the user (e.g., pain_scale, reading, duration_minutes, dose, response).",
                        },
                        "notes": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
        },
        "required": ["original_statement", "items"],
    },
}

WELLNESS_CLOSE_EPISODE = {
    "name": "wellness_close_episode",
    "description": (
        "Close an active episode. Never assume the current time when the user "
        "omits an ending time; omit ended_at so Core returns needs_clarification "
        "('What time did it end?'). Exact, approximate, and explicit unknown end times are supported."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "episode_id": {
                "type": "string",
                "description": "ID of the open episode (or omit if area has a single active episode).",
            },
            "area": {
                "type": "string",
                "description": "Optional area name if episode_id is omitted.",
            },
            "ended_at": {
                "type": "string",
                "description": "ISO-8601 end time supplied by the user.",
            },
            "end_precision": {
                "type": "string",
                "enum": ["exact", "approximate", "unknown"],
            },
        },
    },
}

WELLNESS_CORRECT_ENTRY = {
    "name": "wellness_correct_entry",
    "description": (
        "Adjust an entry's start time, end time, opt-in values, or notes (recording "
        "an attributable revision), or undo the latest revision."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["correct", "undo"],
                "description": "Whether to apply a correction or undo the last revision.",
            },
            "entry_id": {"type": "string"},
            "started_at": {"type": "string"},
            "ended_at": {"type": "string"},
            "values": {"type": "object"},
            "notes": {"type": "string"},
            "reason": {"type": "string"},
        },
        "required": ["action", "entry_id"],
    },
}

WELLNESS_DELETE_ENTRY = {
    "name": "wellness_delete_entry",
    "description": (
        "Soft-delete an entry by default (reversible; always inform the user they "
        "also have the option to permanently hard-delete it), restore a soft-deleted "
        "entry, or permanently hard-delete (purge) an entry."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["delete", "restore", "purge"],
            },
            "entry_id": {"type": "string"},
            "reason": {"type": "string"},
        },
        "required": ["action", "entry_id"],
    },
}

WELLNESS_MED_ELAPSED = {
    "name": "wellness_med_elapsed",
    "description": (
        "Return strictly factual timing for when a medication was last logged "
        "and how much time has elapsed. Never advise whether another dose is safe."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "medication_name": {"type": "string"},
        },
        "required": ["medication_name"],
    },
}

WELLNESS_SUMMARY = {
    "name": "wellness_summary",
    "description": (
        "Return a scoped, factual period summary (monthly counts, episode durations, "
        "medications logged, opt-in values, completeness notes, and non-causal links). "
        "Returns only the minimal scoped summary needed for the user's request."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "area": {"type": "string", "description": "Optional area name or ID filter."},
            "start_iso": {"type": "string", "description": "Optional ISO-8601 start filter."},
            "end_iso": {"type": "string", "description": "Optional ISO-8601 end filter."},
        },
    },
}

WELLNESS_EXPORT = {
    "name": "wellness_export",
    "description": (
        "Write a user-initiated local download file in md, csv, or json format "
        "and return the file path with a clear privacy notice."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "format": {"type": "string", "enum": ["md", "csv", "json"]},
            "output_path": {"type": "string", "description": "Local destination path."},
            "area": {"type": "string"},
            "start_iso": {"type": "string"},
            "end_iso": {"type": "string"},
        },
        "required": ["format", "output_path"],
    },
}

WELLNESS_REMINDERS = {
    "name": "wellness_reminders",
    "description": (
        "Configure user quiet hours or run a Core reminder evaluation tick to "
        "retrieve due alerts (respecting quiet hours, episode check-in deduplication, "
        "and non-nagging measurement skips)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["set_quiet_hours", "evaluate"],
            },
            "enabled": {"type": "boolean"},
            "start_time": {"type": "string", "description": "HH:MM local start time."},
            "end_time": {"type": "string", "description": "HH:MM local end time."},
            "timezone": {"type": "string", "description": "IANA timezone name (e.g., America/Los_Angeles)."},
        },
        "required": ["action"],
    },
}

ALL_SCHEMAS = (
    WELLNESS_MANAGE_AREA,
    WELLNESS_LOG,
    WELLNESS_CLOSE_EPISODE,
    WELLNESS_CORRECT_ENTRY,
    WELLNESS_DELETE_ENTRY,
    WELLNESS_MED_ELAPSED,
    WELLNESS_SUMMARY,
    WELLNESS_EXPORT,
    WELLNESS_REMINDERS,
)
