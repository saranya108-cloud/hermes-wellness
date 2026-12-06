# Hermes Wellness

> **Personal wellness tracker — not a medical device:** Hermes Wellness is an
> independent, unofficial community project and is not affiliated with or
> endorsed by Nous Research. It is a personal tracking tool, not a medical
> device, and is not intended for diagnosis, treatment, prescribing, dosing
> advice, emergency monitoring, or replacement of professional care.

Hermes Wellness (`v0.1.1`) is an open-source, local-first personal wellness
tracker and **Hermes Agent** plugin. Describe symptoms, measurements,
medications, exercise, and other wellness events in ordinary conversation; the
plugin turns those statements into a structured, reviewable, correctable local
SQLite record you can summarize and download in **Markdown**, **CSV**, or
**JSON**.

## Key principles

- **Zero built-in conditions:** Each user creates only the tracking areas they
  want (e.g., migraine, neck pain, lower-back pain, exercise, blood pressure,
  weight, blood glucose).
- **Simple by default, opt-in details:** Optional fields (such as a 1–10 pain
  scale, structured dose amount/unit, duration, triggers, or notes) are
  strictly opt-in and never nagged for.
- **Conversation first, deterministic Core:** Clear statements save immediately
  with a concise receipt and verbatim preservation of your original words. Core
  asks a targeted follow-up only when a genuinely required fact is missing (such
  as when a medication was taken or when an episode ended).
- **Factual medication tracking:** Records medication name, time taken, and
  optional dose/response, and reports exact elapsed time since your last logged
  dose — never dosing safety advice.
- **Attributable revisions & deletion choice:** Mistakes (such as wrong start or
  end times) can be adjusted in place with append-only revision history and undo.
  Deletion defaults to reversible soft-delete while clearly informing you of the
  option to permanently hard-delete.
- **Core-owned reminders & quiet hours:** Episode check-ins due during quiet
  hours are held and delivered once when quiet hours end (deduplicated); stale
  scheduled reminders during quiet hours are skipped without nagging.
- **Local-only storage & privacy boundary:** All structured records live locally
  in `~/.hermes-wellness/wellness.db` (`0700` dir / `0600` file permissions)
  with zero cloud sync or EHR integration. The bundled Hermes skill prohibits
  copying raw wellness entries into Hermes's cross-session `MEMORY.md`. *(Note:
  if Hermes is configured with a cloud LLM provider, active chat turns still
  traverse that provider unless you run a local model.)*

## Install in Hermes Agent

```bash
hermes plugins install saranya108-cloud/hermes-wellness
hermes plugins enable hermes-wellness
```

Start a new Hermes chat session, then tell Hermes what you want to track (for
example: *"Add a Migraine tracker with an optional 1–10 pain scale and 6-hour
check-ins, and set my quiet hours to 10pm–7am"*).

### Registered Hermes tools (`hermes_wellness` toolset)

- `wellness_manage_area` — create, list, update (including reminder schedules), pause, resume, or archive user-defined areas
- `wellness_log` — save-when-clear logging with per-item clarification and linked multi-category entries
- `wellness_close_episode` — close an open episode with exact, approximate, or explicit unknown end time
- `wellness_correct_entry` — adjust timestamps, opt-in values, or notes (attributable revisions + undo)
- `wellness_delete_entry` — soft-delete (reversible), restore, or permanently hard-delete (`purge`)
- `wellness_med_elapsed` — strictly factual elapsed time since a medication was last logged
- `wellness_summary` — scoped factual Markdown summary (monthly counts, durations, med timelines, completeness notes, non-causal co-occurrences)
- `wellness_export` — user-initiated local download in `md`, `csv`, or `json`
- `wellness_reminders` — configure quiet hours or evaluate due Core reminders

## Local CLI quickstart (no LLM required)

```bash
PYTHONPATH=src python3 -m hermes_wellness.cli.main area add "Migraine" --pattern episode --opt-in-pain-scale --check-in-minutes 360
PYTHONPATH=src python3 -m hermes_wellness.cli.main area list
PYTHONPATH=src python3 -m hermes_wellness.cli.main summary
PYTHONPATH=src python3 -m hermes_wellness.cli.main export --format csv --output ./wellness.csv
```

## Development & verification

```bash
PYTHONPATH=src python3 -W error -m unittest discover -s tests -v
hermes plugins doctor . --ci
hermes plugins validate .
```

## Design documentation

- [Product concept](docs/concept.md)
- [Data model](docs/data-model.md)
- [Privacy and safety](docs/privacy-and-safety.md)
- [Repository structure](docs/repository-structure.md)
- [Phased v1 implementation plan](docs/implementation-plan.md)
- [Progress note and handoff](docs/PROGRESS-NOTE.md)

## License

This project is licensed under the [MIT License](LICENSE).
