# Hermes Wellness Progress Note and Model Handoff

**Status date:** December 5, 2026  
**Project phase:** Product definition and design outline  
**Authoritative repository:** <https://github.com/saranya108-cloud/hermes-wellness>  
**Default branch:** `main`  
**Baseline reviewed for this note:** `d8fbd3c4393719973d164f829f7da2f294f811ec`

## Read this first

Hermes Wellness is an early design-stage project. The repository contains a
README, an MIT license, and design documents. It does **not** contain a working
plugin, application code, package manifest, database, tests, reminders, or user
interface.

Do not treat the proposed repository tree as approved implementation work. The
next model should continue design work, preserve the decisions below, and obtain
the project owner's approval of the completed design before creating application code,
installing dependencies, or scaffolding the plugin.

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

### 8. Quiet hours are configurable by each user

Hermes asks whether the user wants quiet hours and, if so, when they begin and
end. No wellness alert should be delivered during quiet hours. An alert that
becomes due during quiet hours remains pending rather than being discarded or
treated as a response.

It remains undecided whether a pending alert should be delivered immediately
when quiet hours end. Do not invent this behavior during implementation.

### 9. Scheduled measurements use simple reminders

For a scheduled measurement such as blood pressure, Hermes asks the user:

- how often they want to record it;
- what time or times they choose; and
- whether they want reminders.

Hermes records the schedule selected by the user. It must not recommend a
medically appropriate frequency or measurement time.

Each scheduled reminder is sent once. If ignored, Hermes waits for the next
scheduled reminder. It does not send a second reminder, invent a reading, or
mark the measurement as missed unless the user explicitly records that fact.
A late measurement is stored with the actual measurement time.

This non-nagging behavior is a provisional first-version default. It may later
become configurable if real use demonstrates a need, but no additional reminder
logic is currently approved.

### 10. Unknown information stays unknown

Hermes must not fill gaps by guessing. The original user statement is retained
with the structured interpretation. Occurrence time and logging time are
separate. Corrections must be attributable, and summaries must distinguish:

- facts directly recorded by the user;
- causes or relationships suggested by the user; and
- associations observed by the software.

Automated observations must not be described as proven causes.

## Current repository state

The public repository is named `saranya108-cloud/hermes-wellness`. It was first
created with an accidental trailing hyphen and then renamed successfully.
GitHub redirects the former address, but the canonical address above should be
used in all new references.

The repository is public and uses the `main` branch. At the baseline reviewed
for this note, `main` contains:

- `README.md` — project overview, principles, draft status, personal-use
  examples, local-data boundary, and safety disclaimer;
- `LICENSE` — MIT License, copyright 2026 `saranya108-cloud`;
- `docs/concept.md` — goals, non-goals, interaction decisions, privacy boundary,
  and open design decisions;
- `docs/data-model.md` — proposed concepts for profiles, wellness areas, fields,
  entries, reminders, revisions, relationships, queries, and downloads;
- `docs/privacy-and-safety.md` — local-data policy, user-controlled downloads,
  repository hygiene, interpretation limits, urgent-situation boundary, and
  security questions; and
- `docs/repository-structure.md` — proposed future package organization and
  component boundaries.

There is no source package, `pyproject.toml`, `.gitignore`, database, test suite,
CI workflow, release, issue backlog, or working Hermes integration.

## Authoritative project state

The GitHub repository is the authoritative project source. Future work should
begin from the current `main` branch rather than an earlier chat attachment,
export, or saved ZIP.

## Known documentation inconsistency

`docs/repository-structure.md` still labels the license as "to be selected" and
lists the open-source license among deferred choices. That is stale. The project
has adopted the MIT License. Correct this in the next approved documentation
edit; do not reopen the license decision unless the project owner asks.

## Important unresolved design decisions

The following choices are genuinely unresolved. Preserve them as open rather
than filling them with convenient defaults.

### Product behavior

- The exact fields the initial user wants for migraine, neck pain, lower-back pain, and
  exercise
- When Hermes should save immediately, when it should confirm, and which missing
  details justify a follow-up
- Whether one conversational statement may create entries in multiple tracking
  areas
- How recurring or continuous symptoms should be represented
- Whether exercise is only its own tracking area, context for other entries, or
  both
- How much correction and revision history the user should see
- Whether pending alerts are delivered immediately when quiet hours end

### Privacy and storage

- The local storage format
- Whether operating-system account protection is sufficient for the first
  prototype or the tracker database requires separate encryption
- How local backups and deletion interact with revision history
- The minimum stored history Hermes needs for a query
- The first user-download format or formats

### Interface and integration

- Whether version one is Hermes-chat-only or also includes a minimal review and
  correction screen
- The current Hermes plugin manifest, public APIs, tool-registration mechanism,
  scheduler, notification capability, installation flow, and compatible version
- Packaging, dependency versions, CI, release process, and branch policy
- The exact policy and wording for statements that may indicate urgent risk

### Critical privacy question before implementation

"Local data" must be defined at the model boundary. If Hermes uses a remote
model, a conversational statement or selected history may be transmitted to the
model provider even though the structured database remains local. The design
must explicitly decide what may leave the device, under what user action, and
how that use is disclosed. Do not claim that all information remains on-device
unless the complete inference path is local.

## Recommended next work sequence

The next model should work in this order:

1. **Inspect current state.** Read this note, `README.md`, and all four design
   documents. Confirm the current `main` branch and working-tree status before
   proposing changes.
2. **Correct the known license inconsistency.** Ask the project owner for permission to update
   `docs/repository-structure.md`, then remove the obsolete license placeholders.
3. **Complete the personal-use design.** Work through the initial user's four tracking areas
   one at a time. Start with the smallest natural conversation and derive only
   the fields and follow-ups that real use requires.
4. **Test the generic model with synthetic examples.** Confirm that the same
   core concepts can represent an episode, a scheduled measurement, and a
   simple activity without hard-coding a condition catalog.
5. **Resolve the privacy boundary.** Decide how Hermes inference works, what
   information a remote provider may receive, and how the user controls that
   transfer.
6. **Verify Hermes capabilities.** Inspect current first-party Hermes Agent
   plugin documentation and source. Confirm public APIs, scheduling, local
   notifications, quiet-hours feasibility, and packaging. Do not design against
   remembered or obsolete interfaces.
7. **Finish the written design.** Consolidate the accepted behavior, chosen
   architecture, storage decision, safety boundary, and first-version scope.
8. **Obtain the project owner's explicit approval of the completed design.** Approval of this
   progress note or the current outline is not authorization to implement.
9. **Write an implementation plan.** Define small, testable slices, beginning
   with a local core and synthetic data. Identify verification evidence for each
   slice.
10. **Implement only after approval.** Add code, dependencies, tests, and plugin
    packaging only within the approved plan.

## Suggested first question for the next design session

Continue with the initial user's migraine tracker, but do not ask the user to design a database.
Ask what information she would want to retrieve later from a typical migraine
entry beyond start time, end time, medication times, treatment response, and
possible triggers. Use her answer to identify the minimum useful fields.

After migraine behavior is complete, repeat the same process separately for
neck pain, lower-back pain, and exercise.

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
