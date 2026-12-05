# Proposed Repository Structure

Only the README and design documents exist during the outline phase. The tree
below is a proposal for later implementation, not approved source code.

```text
hermes-wellness/
├── README.md
├── LICENSE                         # license to be selected
├── pyproject.toml                  # Python package metadata
├── docs/
│   ├── concept.md
│   ├── data-model.md
│   ├── privacy-and-safety.md
│   └── repository-structure.md
├── src/hermes_wellness/
│   ├── core/
│   │   ├── models.py               # tracker and entry concepts
│   │   ├── service.py              # application operations
│   │   ├── validation.py           # data validation
│   │   └── downloads.py            # user-requested portable copies
│   ├── storage/
│   │   ├── repository.py           # storage interface
│   │   └── local.py                # local implementation
│   ├── adapters/
│   │   └── hermes/
│   │       ├── plugin.py            # Hermes plugin entry point
│   │       └── tools.py             # conversational tool registration
│   └── reporting/
│       └── summaries.py             # factual summaries and trends
├── tests/
│   ├── fixtures/                    # synthetic data only
│   ├── unit/
│   └── integration/
└── examples/
    └── example-profile.yaml         # generic, non-personal example
```

## Why one repository initially

A single repository keeps the early project understandable while preserving a
boundary between the assistant-independent core and the Hermes adapter. If other
assistant integrations or a substantial dashboard emerge later, the project can
reassess whether separate packages or repositories are justified.

## Proposed responsibility boundaries

| Area | Responsibility | Must not own |
| --- | --- | --- |
| Core | Tracker definitions, entries, corrections, queries, downloads | Hermes conversations or UI |
| Storage | Persistence and retrieval | Interpretation or medical logic |
| Hermes adapter | Translate Hermes tool calls into core operations | Direct database writes |
| Reporting | Evidence-based histories and summaries | Diagnosis or treatment decisions |
| Future UI | Review, correction, visualization, download | A separate incompatible record |

## Deliberately deferred choices

- Python and Hermes package versions
- Hermes plugin manifest and registered tool details
- Database technology and encryption
- Web or desktop dashboard framework
- Packaging and installation flow
- Open-source license
- Continuous integration and release process

These choices should be made during implementation planning after the product
design is reviewed.
