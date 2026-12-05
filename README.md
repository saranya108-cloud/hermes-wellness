# Hermes Wellness

> **Early design draft:** This repository does not contain a working
> application. Hermes Wellness is an independent, unofficial community project
> and is not affiliated with or endorsed by Nous Research. It is a personal
> tracking concept, not a medical device, and is not intended for diagnosis,
> treatment, prescribing, emergency monitoring, or replacement of professional
> care.

Hermes Wellness is a proposed open-source, personal-first wellness tracker for
Hermes Agent. A person describes symptoms, measurements, treatments, exercise,
and other relevant events in ordinary conversation. The plugin turns those
statements into a structured tracker that the person can review, correct,
summarize, and download.

This repository is currently an **outline only**. It contains no working plugin,
medical logic, database, or personal health data.

## Product principles

- **User-defined tracking areas.** The product does not impose a fixed list of
  conditions. Each person chooses what to track.
- **Conversation first.** Hermes is the primary logging interface.
- **Reviewable structure.** The user can see and correct what Hermes recorded.
- **Local only.** Tracker data remains on the user's device unless the user
  deliberately downloads a copy.
- **Assistant independent.** The wellness core should not depend permanently on
  Hermes, even though Hermes is the first integration.
- **Support, not diagnosis.** The product helps people record and understand
  their own information; it does not diagnose, prescribe, or replace medical
  care.

## Initial personal use case

The first user wants to create four tracking areas:

1. Migraine
2. Neck pain
3. Lower-back pain
4. Exercise

These are examples of user configuration, not built-in conditions. Another user
might create trackers for blood pressure, glucose, sleep, digestion, medication
effects, or something else.

## Proposed user experience

1. The user creates a tracking area and chooses what matters to them.
2. The user tells Hermes what happened in ordinary language.
3. Hermes proposes a structured entry and asks only for important missing or
   ambiguous information.
4. The user can review and correct the entry.
5. Over time, the user can request histories, summaries, downloads, and
   cautious observations about possible patterns.

## Simple setup and reminders

Hermes keeps setup conversational. It asks what the person wants to track,
which details matter, whether reminders are wanted, and what times to use. The
user does not have to configure a rule engine or choose technical tracker
types.

Different tracking areas can behave differently behind the scenes. An ongoing
episode can have a start and end, a measurement can have scheduled reminders,
and an activity can simply be logged when it happens. Reminder schedules and
quiet hours belong to the user, not to a fixed list of conditions.

Medication logging is factual: Hermes records what the user says they took and
the date and time. It can report when a medication was taken and how much time
has elapsed, but it does not decide when another dose is safe.

## Data boundary

Hermes Wellness is a tracker, not a medical-record system. It does not import
medical records or connect to healthcare systems. Tracker data stays local and
is not automatically transmitted or shared.

The user may deliberately download their tracker data to their own device. The
downloaded file belongs to the user, who may keep it private or share it with
family, a healthcare professional, or anyone else they choose. The application
does not monitor, transmit, or control the file after download.

## Documents

- [Product concept](docs/concept.md)
- [Proposed data model](docs/data-model.md)
- [Privacy and safety](docs/privacy-and-safety.md)
- [Proposed repository structure](docs/repository-structure.md)

## Current status

**Draft for discussion.** The next step is to review and approve the design
before implementation planning begins.

## License

This project is licensed under the [MIT License](LICENSE).
