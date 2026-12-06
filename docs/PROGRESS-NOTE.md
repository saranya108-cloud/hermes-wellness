# Hermes Wellness Progress Note and Model Handoff

**Status date:** December 6, 2026  
**Project phase:** `v0.1.1` implemented, verified on Hermes Agent `v0.23.6`, and live in daily trial  
**Authoritative repository:** <https://github.com/saranya108-cloud/hermes-wellness>  
**Default branch:** `main`  
**Latest pushed commit prior to this note:** `a0f748c`

## Read this first

Hermes Wellness `v0.1.1` is now a **working, local-first personal wellness
tracker and Hermes Agent plugin** (stdlib-only Python runtime, zero external
dependencies). All six phases of the approved `v1` implementation plan are
complete, verified with 20 synthetic unit/integration tests (`python3 -W error`),
validated against **Hermes Agent v0.23.6** (`hermes plugins doctor . --ci` and
`hermes plugins validate .`), and verified in live use on macOS Desktop +
Telegram gateway.

No real tracker entries, medical records, chat transcripts, credentials, or
other personal health information may be committed to this public repository.
Use synthetic examples only.

## Accomplished today (December 6, 2026)

1. **Architectural review & design finalization (`6c98a06`):**
   - Resolved all core `v1` product and architectural decisions with the project
     owner: zero built-in conditions, three lightweight tracking patterns
     (`episode`, `measurement`, `activity_log`), strictly opt-in fields,
     save-when-clear + deterministic clarification, linked non-causal
     multi-category entries, Core-owned reminders & quiet hours, local SQLite
     (`0700`/`0600`), Markdown/CSV/JSON exports, thin local CLI, and the Hermes
     privacy boundary (including `MEMORY.md` prohibition).
   - Fixed the stale MIT license placeholder in `docs/repository-structure.md`,
     added defensive `.gitignore`, updated all design docs, and authored
     [implementation-plan.md](implementation-plan.md).
2. **Full `v0.1.0` implementation across all 6 phases (`289d21e`):**
   - **Phase 1:** `pyproject.toml`, domain models (`core/models.py`), storage
     port (`storage/repository.py`), and local SQLite store
     (`storage/sqlite_store.py`) with `0700`/`0600` permissions, WAL mode,
     foreign keys, `schema_version = 1`, and zero built-in categories.
   - **Phase 2:** User-defined area lifecycle (`create`, `list`, `update`,
     `pause`, `resume`, `archive`) and deterministic validation
     (`core/validation.py`, `core/service.py`).
   - **Phase 3:** Save-when-clear writes with concise receipts, deterministic
     `needs_clarification`, episode start/close lifecycle (exact/approximate/unknown
     end times), factual medication logging + elapsed-time queries, linked
     multi-category writes (`related_to`), append-only revisions + undo, and
     reversible soft-delete with explicit notice of the permanent hard-delete
     (`purge`) option.
   - **Phase 4:** Clock-injectable Core reminder & quiet-hours state machine
     (`core/reminders.py`) with overnight quiet-hours holding, single
     deduplicated episode check-in delivery on quiet-hours exit, and
     non-nagging skipped scheduled reminders.
   - **Phase 5:** Factual period summaries (`reporting/summaries.py`),
     user-initiated Markdown/CSV/JSON downloads with privacy notice
     (`core/downloads.py`), and thin local `hermes-wellness` CLI (`cli/main.py`).
   - **Phase 6:** Standalone Hermes Agent plugin packaging (`plugin.yaml`,
     root `__init__.py` shim, `adapters/hermes/{schemas,tools,__init__}.py`,
     and bundled `skills/wellness-tracker/SKILL.md` with `MEMORY.md`
     prohibition and urgent-risk guidance). Verified live against Hermes Agent
     `v0.23.6` (`hermes plugins doctor . --ci` + `hermes plugins validate .`).
3. **First live trial & `v0.1.1` polish release (`a0f748c`):**
   - Installed and exercised live in Hermes Agent (macOS Desktop + Telegram
     gateway) across episodes, backdated entries, factual medication elapsed-time
     queries, timestamp corrections/revisions, summaries, and reminders.
   - Shipped `v0.1.1` addressing trial feedback:
     - Added `update` action to `wellness_manage_area` (and CLI `area update`)
       plus scheduled reminders on `activity_log` areas;
     - Added structured per-item clarifications in multi-entry `wellness_log`
       batches;
     - Added opt-in factual `dose_amount` and `dose_unit` fields + factual
       `episode_dose_count` (preserving the strict no-dosing-advice boundary);
     - Collapsed duplicate co-occurrence links in `wellness_summary`;
     - Updated `README.md` to reflect the working plugin and install steps.
   - Verified `v0.1.1` live after `hermes plugins update hermes-wellness`
     (20/20 synthetic tests passing under `python3 -W error`, Hermes doctor &
     validate passing).

## Project objective

Create an open-source, personal-first wellness tracker that is easy to use
through ordinary conversation. Hermes Agent is the first assistant integration,
but the tracker core should remain independent enough to support another
assistant or a small review interface later.

The product is a tracker, not a medical-record system. It helps users record,
review, correct, summarize, and download information that they choose to track.
It must not diagnose, prescribe, interpret medication directions, claim that a
correlation proves causation, or imply continuous emergency monitoring.

## Governing product decisions

These decisions were made with the project owner and should not be reopened without new,
specific evidence or an explicit request from her.

### 1. Tracking areas are created by the user

The application must not impose a fixed catalog of medical conditions. Each
person decides what to track and which details matter. A tracking area may
represent a symptom, condition, measurement, treatment, habit, or activity.

The initial user's personal configuration will contain four tracking areas:

1. Migraine
2. Neck pain
3. Lower-back pain
4. Exercise

These four areas are examples of user configuration, not built-in product
conditions. Another person might create a blood-pressure, glucose, sleep, or
digestion tracker. Do not hard-code the initial user's four areas into the core schema.

### 2. Conversation is the primary interface

The user should be able to tell Hermes what happened in normal language. Hermes
extracts supported details, preserves the user's original statement, and asks a
short follow-up only when important information is missing or ambiguous.

Setup should also be conversational. Questions should be simple, for example:

- What would you like to track?
- What information matters to you?
- Would you like reminders?
- What time or times should reminders arrive?
- Do you want quiet hours? If so, what hours?

The user should not see a general-purpose rules engine or be required to
understand internal tracker categories.

### 3. The core is independent from Hermes

The agreed direction is one repository with clear internal boundaries:

- The core owns tracker definitions, entries, corrections, validation, queries,
  summaries, and user-requested downloads.
- Local storage persists and retrieves tracker data.
- The Hermes adapter translates conversational tool calls into core operations.
- A future dashboard or another assistant must use the same core and record
  format rather than creating an incompatible second record.

Hermes is the first adapter, not the permanent owner of the data model.

### 4. Tracker data remains local

Tracker data stays on the user's device. The product does not import medical
records, connect to healthcare systems, automatically synchronize tracker data
to a cloud service, or provide an automatic sharing service.

The user may deliberately download a copy of their tracker data to their own
device. After download, the file belongs to the user. They may keep it private
or share it with family, a healthcare professional, or anyone else. The product
does not select a recipient, transmit the file, monitor it, or control what the
user does with it.

The public source repository must contain synthetic fixtures only. Local
databases, downloads, logs, environment files, credentials, and personal data
must be excluded from version control before any storage implementation is
introduced.

### 5. Medication tracking is factual, not advisory

Every medication-use event requires the medication name and the date and time
it was taken. If the user logs a medication without a time, Hermes asks what
time it was taken. Dose and response may be recorded when the user chooses to
provide them, but they are not currently mandatory.

Hermes may answer factual questions such as:

- When was this medication last logged?
- How much time has elapsed since it was logged?
- Which medications were logged during this episode?

Hermes must not determine whether another dose is safe, calculate a medically
appropriate dosing interval, interpret drug directions, or tell the user to
take a medication. A user's intended schedule may be preserved as the user's
own note, but it must not be presented as verified guidance.

### 6. Episodes have explicit start and end information

An episode records at least:

- when it started;
- when it was logged;
- whether it is active or ended; and
- when it ended, if known.

If the user says an episode is over without providing an ending time, Hermes
asks, "What time did it end?" It does not assume the current time. Exact,
approximate, and unknown ending times must all be representable. Silence must
never be interpreted as proof that an episode ended.

### 7. The initial migraine tracker uses six-hour follow-ups

For the initial user's migraine configuration, the first status check is scheduled
six hours after the migraine is **logged**, regardless of when it began. The
message asks whether the migraine that began at the recorded start time is still
active.

If the user says it is still active, the episode remains open and another check is
scheduled at the configured interval. If she says it ended, Hermes asks what
time it ended unless that time was already supplied. If she does not respond,
the episode remains open; Hermes must not invent an ending.

This six-hour behavior is configuration for the initial migraine tracker. It is not a
universal rule for every user or tracking area.

### 8. Quiet hours and reminders are owned by the Wellness Core

Hermes asks whether the user wants quiet hours and, if so, when they begin and
end. No wellness alert is delivered during quiet hours. The **Wellness Core**
(not free-form Hermes cron prompts) owns reminder state, quiet hours,
deduplication, and skip behavior:

- **Held episode check-ins** that become due during quiet hours remain pending
  and are delivered **once** when quiet hours end (deduplicated even if multiple
  intervals elapsed).
- **Stale scheduled measurement reminders** that fall inside quiet hours are
  **skipped** without nagging; Core waits for the next scheduled reminder time.

### 9. Scheduled measurements use simple reminders

For a scheduled measurement such as blood pressure, weight, or blood glucose,
Hermes asks the user:

- how often they want to record it;
- what time or times they choose; and
- whether they want reminders.

Hermes records the schedule selected by the user. It must not recommend a
medically appropriate frequency or measurement time.

Each scheduled reminder is sent once. If ignored or skipped due to quiet hours,
Core waits for the next scheduled reminder. It does not send a second reminder,
invent a reading, or mark the measurement as missed unless the user explicitly
records that fact. A late measurement is stored with the actual measurement time.

### 10. Unknown information stays unknown

Hermes must not fill gaps by guessing. The original user statement is retained
with the structured interpretation. Occurrence time and logging time are
separate. Corrections are attributable through append-only revisions, and
summaries must distinguish:

- facts directly recorded by the user;
- causes or relationships suggested by the user; and
- associations observed by the software.

Automated observations must not be described as proven causes.

### 11. Zero built-in conditions, three lightweight patterns, strictly opt-in extras

A fresh install contains **zero built-in health conditions or categories**. Every
user creates only the categories they want (e.g., migraine, neck pain,
lower-back pain, exercise, blood pressure, weight, blood glucose).

Behind conversational setup, Core maps each category to one of three lightweight
patterns: **Episode**, **Measurement**, or **Activity / Quick Log**. Optional
fields — including a simple 1–10 pain/severity scale, triggers, treatment
response, duration, and notes — are **strictly opt-in** and never required or
nagged for.

### 12. Save-when-clear, deterministic clarification, and linked multi-category entries

- **Save-when-clear:** When required facts are present, Core saves immediately
  and returns a concise receipt supporting immediate correction or undo.
- **Deterministic clarification:** Core returns `needs_clarification` (pausing
  before save) **only** for genuinely required missing facts: medication time
  taken, episode end time on close, or an ambiguous tracking category.
- **Linked multi-category entries:** A single conversational statement may
  create entries in multiple areas linked via a non-causal `Relationship`
  (`related_to`) without implying causation.

### 13. Local SQLite storage, v1 interface scope, exports, and Hermes privacy boundary

- **Storage:** Local single-file SQLite (`~/.hermes-wellness/wellness.db`,
  `0700` dir / `0600` file permissions, stdlib `sqlite3`, append-only
  `revisions` table). Separate DB encryption is deferred beyond `v1`.
- **Interface (`v1`):** Hermes chat + thin local CLI (`hermes-wellness`) only.
  No web or desktop dashboard in `v1`.
- **Downloads:** User-initiated local **Markdown**, **CSV**, and **JSON**
  exports.
- **Hermes privacy boundary:** Tool calls return minimal scoped records rather
  than dumping full history into LLM context; cloud LLM transmission and Hermes
  session logs (`~/.hermes/`) are explicitly disclosed; and the Hermes plugin
  skill **prohibits copying raw wellness history into Hermes's cross-session
  memory (`MEMORY.md`)**.

### 14. Deletion semantics (soft-delete default + hard-delete option)

Deleting an entry defaults to **reversible soft-delete** (`deleted_at` stamped,
hidden from active views and summaries, recorded in `revisions`, and restorable
via undo/restore). Every delete receipt explicitly informs the user that they
also have the option to **permanently hard-delete** (`purge`) the entry and its
revisions from local SQLite at any time.

## Current repository state

The public repository is `saranya108-cloud/hermes-wellness` (`main` branch).
At `a0f748c`, `main` contains:

- `README.md` — working `v0.1.1` overview, Hermes install/enable steps, tool
  list, CLI quickstart, privacy boundary, and non-medical-device disclaimer;
- `LICENSE` — MIT License, copyright 2026 `saranya108-cloud`;
- `.gitignore` — defensive exclusions for local SQLite databases, exports,
  downloads, profiles, `.env` files, logs, and Python caches;
- `pyproject.toml`, `plugin.yaml`, `__init__.py` — Python package metadata
  (`v0.1.1`, zero runtime dependencies) and standalone Hermes Agent plugin
  manifest/shim;
- `src/hermes_wellness/` — assistant-independent Core (`models`, `validation`,
  `service`, `reminders`, `downloads`), local SQLite storage (`repository`,
  `sqlite_store`), factual reporting (`reporting/summaries`), thin local CLI
  (`cli/main`), and Hermes Agent adapter (`adapters/hermes/` + bundled
  `SKILL.md`);
- `tests/` — 20 synthetic unit and integration tests passing under
  `python3 -W error`; and
- `docs/` — consolidated design docs, phased implementation plan, and this
  progress note.

## Authoritative project state

The GitHub repository is the authoritative project source. Future work should
begin from the current `main` branch rather than an earlier chat attachment,
export, or saved ZIP.

## Remaining open items / candidates for `v0.1.2`

- **Telegram daily-use UX pass:** Observe real-world reminder → reply → auto-log
  friction over Telegram (and whether any shortcut or reply-handling ergonomics
  help).
- **Exercise remaining untested paths in live use:** `wellness_export` (CSV /
  Markdown / JSON), `wellness_reminders` overnight quiet-hours rollover, and
  `wellness_delete_entry` restore/purge.
- **Mixed-pattern symptom aggregation (low priority):** If a user switches a
  symptom area between `episode` and `activity_log` patterns over time, decide
  how summaries should combine mixed records if real use requires it.
- **CI / automated checks (deferred beyond `v1`):** Optional GitHub Actions
  workflow running `python3 -W error -m unittest` on PRs.

## Authority and change boundaries

- The project owner owns product decisions and scope.
- Read-only inspection and analysis are allowed without additional permission.
- Ask before editing source, tests, configuration, or additional documentation;
  installing dependencies; creating branches, issues, or pull requests; or
  committing/pushing changes.
- Do not add real health information to tests, examples, issues, logs, or commit
  messages.
- Do not connect to healthcare systems or build medical-record import features.
- Do not convert medication timing or dose counts into dosing advice or max-dose
  safety verdicts.
- Preserve unresolved choices and meaningful caveats in future handoffs.

## Definition of a successful next milestone (`v0.1.2`)

A focused UX polish release informed by 1–2 weeks of real daily use (including
Telegram logging, scheduled reminders across quiet hours, and clinician-ready
CSV/Markdown downloads), keeping the core simple, local-first, and strictly
within the factual non-medical-device boundary.
