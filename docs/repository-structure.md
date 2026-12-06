# Repository Structure (v1 Design)

Only the README, MIT license, `.gitignore`, and design documents exist today.
The source tree below is the agreed `v1` architectural layout; no application
code, database, or dependencies will be created until the implementation plan is
explicitly approved.

```text
hermes-wellness/
├── README.md
├── LICENSE                         # MIT License
├── .gitignore                      # excludes local DBs, exports, env files, logs
├── pyproject.toml                  # Python package metadata (added in Phase 1)
├── docs/
│   ├── concept.md
│   ├── data-model.md
│   ├── privacy-and-safety.md
│   ├── repository-structure.md
│   ├── implementation-plan.md      # phased v1 implementation plan (draft)
│   └── PROGRESS-NOTE.md
├── src/hermes_wellness/
│   ├── core/
│   │   ├── models.py               # Area, Entry, Revision, Relationship, Reminder models
│   │   ├── service.py              # application use cases & save-when-clear orchestration
│   │   ├── validation.py           # deterministic validation & needs_clarification rules
│   │   ├── reminders.py            # Core-owned reminder state machine & quiet-hours rules
│   │   └── downloads.py            # user-initiated Markdown, CSV, and JSON exports
│   ├── storage/
│   │   ├── repository.py           # storage port / interface
│   │   └── sqlite_store.py         # local SQLite implementation (0700 dir / 0600 file)
│   ├── reporting/
│   │   └── summaries.py            # factual histories, monthly counts, cautious associations
│   ├── cli/
│   │   └── main.py                 # thin v1 local CLI (hermes-wellness)
│   └── adapters/
│       └── hermes/
│           ├── plugin.yaml         # Hermes Agent plugin manifest
│           ├── __init__.py         # register(ctx) plugin entrypoint
│           ├── tools.py            # Hermes tool schemas & Core-backed handlers
│           └── skill.md            # conversational guardrails & MEMORY.md prohibition
├── tests/
│   ├── fixtures/                   # synthetic data only (never personal health data)
│   ├── unit/
│   └── integration/
└── examples/
    └── example-profile.yaml        # generic, synthetic example configuration
```

## Why one repository initially

A single repository keeps `v1` understandable while preserving a strict
boundary between the assistant-independent Wellness Core and the Hermes adapter.
If other assistant integrations or a local dashboard emerge later, the project
can reassess whether separate packages or repositories are justified.

## Responsibility boundaries

| Area | Responsibility | Must not own |
| --- | --- | --- |
| Core | User-defined areas, entries, deterministic validation (`needs_clarification`), linked multi-category writes, revisions, queries, reminder & quiet-hours state machine, exports | Hermes conversations, LLM prompts, or UI |
| Storage | Local SQLite persistence, schema versioning, `0600` file permissions, append-only revisions | Interpretation, validation rules, or medical logic |
| Reporting | Evidence-based histories, monthly counts, Markdown/CSV/JSON formatting | Diagnosis, dosing advice, or causal claims |
| Local CLI (`v1`) | Thin command-line wrapper over Core for setup, logging, review, and downloads | Separate storage or business logic |
| Hermes adapter | `plugin.yaml`, `register(ctx)` tool registration, minimal-context responses, scheduler tick trigger, outbound alert delivery, and `skill.md` guardrails (including `MEMORY.md` prohibition) | Direct SQLite writes, reminder state logic, or copying raw wellness logs to cross-session memory |
| Future UI (post-`v1`) | Visual review, correction, trends, and download | A separate incompatible record |

## Deliberately deferred beyond v1 (or pending runtime verification)

- Separate database encryption (e.g., SQLCipher) beyond OS account protection and `0600` file permissions
- Web or desktop review dashboard
- Exact Hermes Agent version pinning, verified scheduler/notification hook APIs, and installation flow (to be verified against the target Hermes Agent runtime before implementing the Hermes adapter slice)
- Continuous integration, packaging distribution, and release automation
