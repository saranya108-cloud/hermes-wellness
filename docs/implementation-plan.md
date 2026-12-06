# Phased v1 Implementation Plan

> **Status:** Draft for project-owner review and approval.  
> **Authorization gate:** No application code, database, dependencies, CLI,
> Hermes plugin, or migrations may be created until this plan is explicitly
> approved.

## Guiding constraints

- **Synthetic data only:** All unit tests, integration tests, and fixtures use
  synthetic examples (never personal health data).
- **Core first, adapter last:** Phases 1–5 are completely independent of Hermes
  Agent and run locally with Python's standard library + `pytest`.
- **No scope expansion:** Every phase stays strictly inside the approved `v1`
  design recorded in [concept.md](concept.md), [data-model.md](data-model.md),
  [privacy-and-safety.md](privacy-and-safety.md), and
  [repository-structure.md](repository-structure.md).

---

## Phase 1: Package Skeleton, Domain Models & Local SQLite Store

- **Scope:** Create the minimal Python package structure (`pyproject.toml`,
  `src/hermes_wellness/`), core domain dataclasses/models, storage port
  (`repository.py`), and local SQLite persistence (`sqlite_store.py`).
- **Core behavior being implemented:**
  - Domain types for `Profile`, `WellnessArea`, `FieldDefinition`, `Entry`,
    `Revision`, `Relationship`, and `ReminderState`.
  - Local SQLite initialization at `~/.hermes-wellness/wellness.db` (configurable
    path for tests), enforcing directory mode `0700` and file mode `0600`,
    foreign keys enabled, WAL mode, and a `schema_version` table.
  - Zero pre-populated health conditions or categories on fresh initialization.
- **Tests / acceptance criteria (synthetic data only):**
  - Fresh DB initialization creates zero wellness areas and sets `0700`/`0600`
    permissions.
  - Round-trip CRUD persistence tests for areas, entries, revisions,
    relationships, and reminder records against a temporary SQLite DB.
  - Verification that `sqlite_store.py` contains no domain validation or
    interpretation logic.
- **Dependencies on prior phases:** None (requires owner approval of this plan).
- **What is deliberately deferred:** Separate DB encryption (SQLCipher),
  automated backups, CLI commands, and Hermes plugin wiring.

---

## Phase 2: User-Defined Wellness Areas & Opt-In Configuration

- **Scope:** Implement Core service operations and validation for managing
  user-defined tracking categories across the three tracking patterns
  (`episode`, `measurement`, `activity_log`).
- **Core behavior being implemented:**
  - Create, list, update, pause, and archive user-defined wellness areas.
  - Configure optional fields (such as a simple 1–10 pain/severity scale,
    triggers, treatment response, duration, units, and notes) as strictly
    **opt-in**, with zero optional fields required by default.
  - Reject invalid configurations deterministically (e.g., duplicate active area
    names, invalid scale bounds) without hard-coding any condition names.
- **Tests / acceptance criteria (synthetic data only):**
  - Synthetic setup tests creating diverse user-defined categories (e.g.,
    an episode tracker with opt-in 1–10 scale, a blood-pressure measurement
    tracker with `mmHg`, a weight tracker with `lb`, a glucose tracker with
    `mg/dL`, and a simple activity log with zero optional fields).
  - Verify pause/archive hides areas from default active lists while preserving
    historical entries.
- **Dependencies on prior phases:** Phase 1.
- **What is deliberately deferred:** Conversational setup prompts (Phase 6),
  condition templates (permanent non-goal for `v1`).

---

## Phase 3: Write Flow, Validation, Episodes, Medications, Links & Revisions

- **Scope:** Implement Core logging orchestration (`service.py`, `validation.py`)
  for save-when-clear writes, deterministic clarification, episode lifecycle,
  factual medication logging, linked multi-category writes, and attributable
  revisions.
- **Core behavior being implemented:**
  - **Save-when-clear:** Valid statements save immediately and return a
    structured receipt with `original_statement`, `occurred_at`, `logged_at`,
    and saved values. Omitted opt-in fields remain `None`/unknown.
  - **Deterministic clarification:** Return `needs_clarification` (without
    writing) when a genuinely required fact is missing: medication `taken_at`,
    episode `ended_at` on close, or ambiguous target area.
  - **Episodes:** Open, update, and close episodes with `exact`, `approximate`,
    or explicit `unknown` end times; silence never closes an episode.
  - **Medications:** Require `name` + `taken_at`; dose and response opt-in;
    attach to an active episode via `episode_id` when relevant; compute factual
    elapsed time only (never dosing safety).
  - **Linked multi-category writes:** Record multiple entries from one
    statement linked by a non-causal `Relationship` (`related_to`).
  - **Revisions & corrections:** Append-only revision records on every edit or
    undo; entry deletion implemented according to the owner-approved deletion
    policy (see open ambiguity #1 below).
- **Tests / acceptance criteria (synthetic data only):**
  - Synthetic tests covering: clear migraine start + med taken → immediate save
    + receipt; med without time → `needs_clarification`; "migraine ended"
    without time → `needs_clarification`; explicit "ended around 4pm" and
    "not sure when it ended" → saved accurately.
  - Synthetic multi-category statement (walk + back pain) creates two linked
    entries with non-causal `related_to` relationship and preserves the verbatim
    statement on both.
  - Edit/undo tests confirm prior values remain intact in `revisions`.
  - Factual medication elapsed-time query test verifies elapsed time output with
    zero dosing-advice fields or strings.
- **Dependencies on prior phases:** Phases 1 and 2. (Also requires owner
  confirmation of **Open Ambiguity #1: soft-delete + purge vs. hard-delete**.)
- **What is deliberately deferred:** Reminders/quiet hours (Phase 4), exports
  (Phase 5), LLM parsing/Hermes tools (Phase 6).

---

## Phase 4: Core-Owned Reminder & Quiet-Hours State Machine

- **Scope:** Implement deterministic reminder scheduling, quiet-hours holding,
  deduplication, and skip rules inside `src/hermes_wellness/core/reminders.py`.
- **Core behavior being implemented:**
  - User quiet-hours preference (start, end, timezone, enabled flag).
  - Episode check-in scheduling anchored to `logged_at` (e.g., +6h for an
    episode tracker configured with a 6-hour interval), repeating while open.
  - Quiet-hours evaluation (`evaluate_due_reminders(now)` with injectable
    clock):
    - Never emit alerts during quiet hours.
    - Hold episode check-ins as `held_for_quiet_hours` and deliver **once**
      when quiet hours end (deduplicated across multiple elapsed intervals).
    - Mark scheduled measurement reminders due during quiet hours (or ignored
      after one delivery) as `skipped`, advancing cleanly to the next scheduled
      slot without creating `"missed"` entries.
- **Tests / acceptance criteria (synthetic data only):**
  - Deterministic clock-driven unit tests covering: 6h post-log check-in
    regardless of earlier start time; overnight quiet-hours window spanning
    midnight (e.g., 22:00–07:00) holding an episode check-in and emitting
    exactly one alert at 07:00; unanswered episode check-in keeping the episode
    open; scheduled measurement reminder inside quiet hours skipped with zero
    late alerts and zero `"missed"` entries; late actual measurement saved with
    its true timestamp.
- **Dependencies on prior phases:** Phases 1, 2, and 3.
- **What is deliberately deferred:** Background daemon/cron triggering and
  outbound messaging delivery (wired in Phase 6).

---

## Phase 5: Factual Summaries, Exports & Thin Local CLI

- **Scope:** Implement reporting/summaries (`reporting/summaries.py`),
  user-initiated downloads (`core/downloads.py`), and the thin `v1` local CLI
  (`cli/main.py`).
- **Core behavior being implemented:**
  - Period queries and summaries (monthly episode counts, medications logged
    during episodes, episode durations, opt-in severity/measurement values)
    explicitly distinguishing recorded facts, user-attributed causes, and
    cautious associations, plus source period and data-completeness notes.
  - User-initiated local downloads in **Markdown**, **CSV**, and **JSON**,
    accompanied by a clear pre-download privacy notice.
  - Thin `hermes-wellness` CLI exposing area management, logging, review,
    correction/undo, summary queries, reminder evaluation, and downloads
    directly through Core.
- **Tests / acceptance criteria (synthetic data only):**
  - Synthetic 30-day dataset (migraines, meds, pain scale, BP readings, walks)
    produces accurate monthly count, med list, and duration summaries.
  - Export tests validate Markdown readability, CSV column integrity, and
    lossless JSON round-trip (areas, entries, original statements, links,
    revisions).
  - End-to-end CLI smoke tests run against an isolated temp DB with zero
    network access.
- **Dependencies on prior phases:** Phases 1–4.
- **What is deliberately deferred:** Web/desktop dashboard, graphical charts,
  Hermes chat integration (Phase 6).

---

## Phase 6: Hermes Agent Plugin Adapter & Privacy Guardrails

- **Scope:** Verify target Hermes Agent plugin/scheduler APIs and implement the
  thin Hermes adapter (`adapters/hermes/`) packaging Core as a Hermes plugin.
- **Core behavior being implemented:**
  - `plugin.yaml` manifest and `__init__.py` (`register(ctx)`) entrypoint.
  - `tools.py` schemas and handlers delegating exclusively to Core, returning
    **minimal scoped records/summaries** (never dumping the full DB into LLM
    context) and surfacing Core's `needs_clarification` prompts directly.
  - Scheduler tick hook calling Core's `evaluate_due_reminders(now)` and
    delivering due alerts via Hermes's outbound channel.
  - `skill.md` conversational & safety guardrails:
    - enforce save-when-clear and no-nagging for opt-in fields;
    - prohibit diagnosing, prescribing, or dosing advice;
    - **prohibit copying raw wellness entries or health history into Hermes's
      cross-session memory (`MEMORY.md`)**;
    - apply owner-approved urgent-risk guidance (see open ambiguity #2 below).
- **Tests / acceptance criteria (synthetic data only):**
  - Unit tests with mocked Hermes `ctx` verifying tool registration, minimal
    context payloads, `needs_clarification` propagation, and zero direct SQLite
    access from the adapter.
  - `hermes plugins validate` passes against the target Hermes Agent runtime.
  - Synthetic end-to-end walkthrough: create area, log episode + med, trigger
    6h check-in respecting quiet hours, close episode, query monthly count,
    export Markdown/CSV/JSON, and confirm no raw wellness data is written to
    `MEMORY.md`.
- **Dependencies on prior phases:** Phases 1–5, plus:
  - verification of target Hermes Agent runtime version & scheduler APIs;
  - owner approval of **Open Ambiguity #2: exact urgent-risk wording & triggers**.
- **What is deliberately deferred:** Cloud sync, EHR/medical-record import,
  multi-user/multi-profile separation UI, CI/release packaging automation.

---

## Open ambiguities to confirm before relevant phases

1. **Deletion semantics (needed before Phase 3):** Should deleting an entry
   default to soft-delete (reversible via undo/revision history) with an
   explicit permanent-purge command, or hard-delete immediately?
2. **Urgent-risk policy wording (needed before Phase 6):** Exact plain-language
   response and narrow trigger scope when a user describes acute emergency red
   flags in chat.
3. **Target Hermes Agent runtime (needed before Phase 6):** Confirm the exact
   installed Hermes Agent version and scheduler/notification hook signatures.
