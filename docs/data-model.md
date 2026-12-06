# Data Model (v1 Design)

This document defines the conceptual and storage model for `v1` (backed by a local SQLite database). Exact SQL migrations are deferred until implementation is approved.

## Design requirements

- Wellness areas are created by the user.
- Different areas can collect different information.
- The original conversational statement is retained.
- Unknown values remain unknown; the assistant must not fill gaps by guessing.
- Corrections are visible and attributable.
- Occurrence time and logging time are separate.
- The user can deliberately download a portable copy without Hermes.

## Core concepts

### Profile

Represents one local user and their preferences. The first version assumes one
profile per installation, but the record format should not make future profile
separation impossible.

### Wellness area

A user-defined topic to track. A fresh installation contains **zero built-in wellness areas**.

Properties:

- stable identifier;
- user-visible name;
- tracking pattern (`episode`, `measurement`, or `activity_log`) — an internal behavior mode selected via simple conversational setup, never required as user-facing jargon;
- optional description and purpose;
- active, paused, or archived status;
- opt-in fields (none required by default; e.g., a simple 1–10 pain/severity scale, triggers, treatment response, duration, or notes);
- preferred scales or units (e.g., `mmHg`, `lb`, `mg/dL`, `1–10`);
- optional schedule and reminder preferences;
- optional episode check-in interval (for `episode` areas);
- creation and update timestamps.

Examples such as Migraine, Neck pain, Lower-back pain, Exercise, Blood Pressure, Weight, or Blood Glucose are user configuration only and never belong in the product schema.

### Tracking patterns (internal behavior modes)

1. **`episode`** (e.g., migraine, flare-up): tracks start time, active/ended state, end time (exact, approximate, or unknown), linked medication events, and optional check-in interval. Supports monthly episode counts, medication histories, and durations with zero extra fields required.
2. **`measurement`** (e.g., blood pressure, weight, blood glucose): tracks a value + unit at a measurement timestamp, with optional scheduled one-shot reminders and opt-in context tags/notes.
3. **`activity_log`** (e.g., exercise, walk, quick symptom check-in): tracks a point-in-time or duration event with opt-in severity/intensity scale and notes.

### Field definition

Describes an **opt-in** piece of information that may be recorded for a wellness area. Candidate field types include number, scale (e.g., 1–10), text, yes/no, choice, duration, measurement with unit, date/time, and tags.

Fields are user-configured rather than inferred from a tracker's name, and optional fields are never required or nagged for during logging. Two users who both track migraines may configure completely different optional fields (or none at all).

### Entry

Records something that occurred in relation to a wellness area.

Properties:

- stable identifier;
- wellness-area identifier;
- optional `episode_id` parent reference (so medication events, check-in updates, or notes logged during an open episode attach cleanly to that episode);
- event type chosen from a small generic vocabulary (`episode`, `measurement`, `activity`, `medication`, `observation`, `note`);
- occurrence time or time range: separate `started_at`, `ended_at`, and time-precision metadata (`exact`, `approximate`, `unknown`);
- `logged_at` timestamp (always separate from occurrence time);
- episode status (`active` or `ended`, when applicable);
- opt-in structured values supplied by the user (e.g., severity/pain scale, measurement value + unit, duration, triggers, treatment response);
- verbatim `original_statement` from the user;
- source (`hermes_chat` or `cli`);
- interpretation status and uncertainty notes;
- optional free-form notes;
- creation, correction, and deletion metadata.

Medication events require the medication name and `taken_at` (date and time taken). If the user does not provide `taken_at`, Core returns a deterministic `needs_clarification` result so Hermes asks for it. Dose and treatment response remain strictly opt-in. The tracker may calculate elapsed time from a recorded medication event, but it never calculates or asserts when another dose is safe.

An episode can be `active` or `ended`. Start time, logged time, and end time are separate. If the user says an episode ended without providing an end time, Core returns `needs_clarification` so Hermes asks *"What time did it end?"*. Exact, approximate, and explicit unknown ending times are all representable; silence never closes an episode.

### Reminder preference and Core reminder state

The **Wellness Core** owns reminder schedules, quiet hours, and pending reminder state (Hermes acts only as the periodic trigger and outbound delivery channel).

Stored reminder state includes:

- user quiet-hours window (start time, end time, timezone, enabled flag);
- per-area reminder rule (episode check-in interval, or measurement schedule times);
- pending reminder records (`due_at`, status: `pending`, `held_for_quiet_hours`, `delivered`, `skipped`, `cancelled`, and associated `episode_id` when applicable).

Core reminder rules:

- **Episode check-ins:** remain active while the episode is open. If a check-in becomes due during quiet hours, it transitions to `held_for_quiet_hours` and is delivered **once** when quiet hours end (deduplicated so multiple elapsed intervals do not produce multiple alerts). The next check-in is scheduled forward from delivery/response.
- **Scheduled measurement reminders:** sent once at the scheduled time. If due during quiet hours or ignored by the user, Core marks it `skipped` and waits for the next scheduled slot. Ignoring or skipping a reminder never creates a measurement or a `"missed"` entry.

### Revision

Append-only correction record stored in SQLite so edits never silently erase what was previously recorded. Each revision records `entry_id`, `revision_number`, changed fields (previous and new values), `changed_at`, `source` (`hermes_chat` or `cli`), and optional user reason. Default views show the current entry state while allowing inspection of prior revisions on request.

### Relationship

Optionally links entries across wellness areas without asserting causation (e.g., `related_to`). When one conversational statement produces entries in multiple areas (such as an Exercise activity and a Lower-back pain log), Core records both entries and links them with a non-causal relationship. Automated summaries must describe any observed co-occurrence cautiously.

## Local storage (v1)

- **Engine:** Local single-file **SQLite** using Python's standard library `sqlite3` (no external database server).
- **Location & permissions:** User-local directory (`~/.hermes-wellness/` with `0700` permissions; `wellness.db` with `0600` permissions).
- **Integrity:** Foreign keys enabled, WAL mode, append-only `revisions` table, and explicit schema versioning for future migrations.

## Conversational write flow

1. Receive the user's statement.
2. Identify the target wellness area (or areas, for multi-category statements) and occurrence time.
3. Extract only supported values explicitly provided by the user; leave omitted opt-in fields unknown.
4. Preserve the verbatim original statement.
5. Run Core validation:
   - If a **genuinely required fact** is missing or ambiguous (medication `taken_at`, episode `ended_at` on close, or ambiguous category), Core returns `needs_clarification` and Hermes asks a single focused follow-up before saving.
   - Otherwise, **save immediately** through the Wellness Core.
6. Reply with a concise receipt showing exactly what was saved (including any linked multi-category entries).
7. Support immediate conversational correction or undo (recorded via Revisions).

## Query and download concepts

The core supports filtering by wellness area, date range, event type, active/ended episode status, and tags. Standard summary queries answer everyday questions directly (e.g., monthly episode count, medications logged per episode, episode durations, and opt-in severity/measurement trends).

User-initiated local downloads are generated directly by Core in three formats:

- **Markdown (`.md`):** Human-readable period summary distinguishing direct facts, user-attributed causes, and cautious system-observed associations, along with source period and data-completeness notes.
- **CSV (`.csv`):** Flat tabular export suitable for spreadsheets or sharing with a healthcare professional.
- **JSON (`.json`):** Complete, lossless portable archive including wellness-area definitions, current entries, original statements, units, relationships, and revision history.

The application does not import medical records or connect to healthcare systems, and never automatically transmits downloaded files.

## Remaining open data-model questions

- **Deletion vs. revision history:** Whether v1 deletion defaults to soft-delete (reversible via undo/audit trail) plus an explicit permanent-purge command, or immediate hard-delete.
- **Continuous or multi-day background symptoms:** Users can model these either as long-running `episode` entries or daily `activity_log` check-ins; how summaries combine data if a user later changes patterns remains to be decided if needed.
