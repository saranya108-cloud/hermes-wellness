# Hermes Wellness Progress Note and Model Handoff

**Status date:** December 6, 2026  
**Project phase:** v1 design consolidated; phased implementation plan drafted for owner approval  
**Authoritative repository:** <https://github.com/saranya108-cloud/hermes-wellness>  
**Default branch:** `main`  
**Baseline prior to this update:** `a1baaaa`

## Read this first

Hermes Wellness has completed its `v1` architectural design and drafted a phased
implementation plan ([implementation-plan.md](implementation-plan.md)). The
repository still contains **no application code, package manifest, database,
tests, CLI, or working Hermes plugin**.

Do **not** write application code, create the database, add dependencies,
implement the CLI/plugin, or begin migrations until the project owner explicitly
approves the completed `v1` design and implementation plan.

No real tracker entries, medical records, chat transcripts, credentials, or
other personal health information may be committed to this public repository.
Use synthetic examples only.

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

## Current repository state

The public repository is named `saranya108-cloud/hermes-wellness`. It was first
created with an accidental trailing hyphen and then renamed successfully.
GitHub redirects the former address, but the canonical address above should be
used in all new references.

The repository is public and uses the `main` branch. It currently contains:

- `README.md` — project overview, principles, draft status, personal-use
  examples, local-data boundary, and safety disclaimer;
- `LICENSE` — MIT License, copyright 2026 `saranya108-cloud`;
- `.gitignore` — defensive exclusions for local SQLite databases, exports,
  downloads, profiles, `.env` files, logs, and Python caches;
- `docs/concept.md` — consolidated `v1` product concept, tracking patterns,
  interaction rules, quiet-hours policy, and open items;
- `docs/data-model.md` — consolidated `v1` conceptual & SQLite storage model,
  revisions, relationships, reminder state, and exports;
- `docs/privacy-and-safety.md` — local storage permissions, Hermes & LLM
  privacy boundary (including `MEMORY.md` prohibition), user-controlled
  downloads, and safety boundaries;
- `docs/repository-structure.md` — agreed `v1` package and adapter boundaries
  (MIT license inconsistency resolved);
- `docs/implementation-plan.md` — drafted phased `v1` implementation plan for
  owner review; and
- `docs/PROGRESS-NOTE.md` — this progress note and handoff.

There is still no source package, `pyproject.toml`, database, test suite, CLI,
CI workflow, release, or working Hermes integration.

## Authoritative project state

The GitHub repository is the authoritative project source. Future work should
begin from the current `main` branch rather than an earlier chat attachment,
export, or saved ZIP.

## Remaining open design ambiguities (flagged, not silently resolved)

The following items remain genuinely open and must be confirmed rather than
assumed during implementation:

1. **Deletion vs. revision history and backups:** Whether `v1` entry deletion
   defaults to soft-delete (reversible via undo/revision history) plus an
   explicit permanent-purge command, or immediate hard-delete.
2. **Urgent-risk policy wording and triggers:** Exact phrasing and narrow
   triggering guidance for statements that may indicate acute emergency risk.
3. **Target Hermes Agent runtime verification:** Exact Hermes Agent version,
   `plugin.yaml` schema, `register(ctx)` hook details, and scheduler/outbound
   notification APIs must be verified against the target Hermes Agent runtime
   before implementing Phase 6 (Hermes adapter).
4. **Continuous/multi-day symptom aggregation:** If a user switches a symptom
   area between `episode` and `activity_log` patterns over time, how summaries
   combine mixed records remains to be decided if real use requires it.

## Recommended next work sequence

1. **Owner review of updated design docs and implementation plan.** Review the
   diff across `docs/` and [implementation-plan.md](implementation-plan.md).
2. **Resolve the two small product ambiguities** (deletion semantics and
   urgent-risk wording) before Phase 3 and Phase 6 respectively.
3. **Obtain explicit owner approval** to commit the design docs and begin
   Phase 1 of the implementation plan.
4. **Implement phase-by-phase** using synthetic data only, verifying each slice's
   acceptance criteria before advancing.

## Authority and change boundaries

- The project owner owns product decisions and scope.
- Read-only inspection and analysis are allowed without additional permission.
- Ask before editing source, tests, configuration, or additional documentation;
  installing dependencies; creating branches, issues, or pull requests; or
  changing repository settings.
- Do not create a working plugin, database, dashboard, scheduler, notification,
  or cloud service until the design and implementation plan are approved.
- Do not add real health information to tests, examples, issues, logs, or commit
  messages.
- Do not connect to healthcare systems or build medical-record import features.
- Do not convert medication timing into dosing advice.
- Preserve unresolved choices and meaningful caveats in future handoffs.

## Definition of a successful next milestone

The next milestone is an approved design for a minimal Hermes-chat-first
prototype. It should define:

- the user-created tracker model;
- the minimum fields and conversational flows for the initial four tracking
  areas;
- factual medication and episode behavior;
- reminder and quiet-hours rules;
- the local storage and model-privacy boundary;
- the Hermes integration seam;
- correction, review, summary, and download behavior;
- safety and non-goals; and
- acceptance criteria that can be tested with synthetic data.

Reaching that milestone does not require a dashboard, healthcare integration,
cloud sync, a condition-template library, or production deployment.
