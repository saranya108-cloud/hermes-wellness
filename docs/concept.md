# Product Concept

## Intent

Create a personal wellness record that is easy to maintain through natural
conversation. Hermes is the first conversational interface, while the stored
record remains structured, inspectable, portable, and usable by other
interfaces in the future.

The first version is for one person. The project may later be released as an
open-source tool that other people can configure for their own needs.

## The central idea

The product tracks **user-created wellness areas**, not a predefined catalog of
medical conditions. A wellness area can represent a symptom, condition,
measurement, treatment goal, habit, or activity.

Examples include migraine, neck pain, lower-back pain, exercise, blood pressure,
glucose, sleep, and medication effects. The software treats all of these as
configuration supplied by the user.

## Goals

- Make logging easier than maintaining a traditional symptom diary.
- Preserve the user's original words alongside any structured interpretation.
- Let the user decide what information matters for each wellness area.
- Make every entry reviewable and correctable.
- Produce useful histories and concise summaries for the user.
- Let the user deliberately download their tracker data in portable, documented
  formats.
- Keep the core independent from a single AI assistant.
- Allow open-source contributors to add integrations without changing the
  personal record format.

## Initial scope

The initial design will support:

- creating, editing, pausing, and archiving wellness areas;
- logging events conversationally through Hermes;
- recording when an event occurred separately from when it was logged;
- reviewing, correcting, and deleting entries;
- requesting a history or summary for a selected period;
- downloading a copy of the user's tracker data to their own device;
- four initial user-configured areas: migraine, neck pain, lower-back pain, and
  exercise.

## Non-goals for the first version

- Diagnosis, treatment recommendations, or medication prescribing
- Emergency triage or continuous medical monitoring
- Importing medical records or connecting to healthcare systems
- Insurance, billing, or clinician workflow
- A built-in sharing service or public social network
- A comprehensive library of medical-condition templates
- Claims that a pattern proves causation

## Proposed interaction model

Conversation is the primary input. A typical exchange might be:

> User: My neck pain was about a six after my walk this afternoon.

Hermes would identify the relevant wellness area, time, severity, and context.
It would preserve the original statement and propose a structured entry. If a
detail is uncertain but not essential, it should remain unknown rather than be
invented. If ambiguity would materially change the record, Hermes should ask a
short follow-up question.

A later dashboard would provide a second interface for reviewing entries,
correcting mistakes, viewing trends, and downloading a copy of tracker data.
The dashboard is not required for the earliest conversational prototype.

## Simple configuration

The user should not have to understand tracker categories or build automation
rules. Hermes asks short questions in ordinary language, such as:

- What would you like to track?
- What information matters to you?
- Would you like reminders?
- What time or times should reminders arrive?
- Do you want to set quiet hours? If so, what hours?

Hermes stores the answers as tracker configuration. A user may create an
ongoing episode, a scheduled measurement, or a simple activity log without
seeing those implementation labels.

## Agreed interaction behaviors

### Medication events

Hermes records the medication name and the date and time it was taken. Dose and
response are optional details supplied by the user. If a medication is logged
without a time, Hermes asks what time it was taken.

Hermes may answer factual questions such as when a medication was last taken,
how much time has elapsed, and which medications were logged during an episode.
It does not determine whether another dose is safe or interpret drug
instructions.

### Episodes such as the first user's migraine tracker

An episode records when it started, when it was logged, whether it remains
active, and when it ended. If the user says an episode ended without giving an
ending time, Hermes asks what time it ended rather than assuming the current
time. Approximate and unknown ending times are allowed.

For the first user's migraine tracker, Hermes schedules a check-in six hours
after the migraine is logged, regardless of when it started. The check-in asks
whether the migraine is still active and identifies its start time. While it
remains open, the check-in repeats at the configured interval. Hermes never
invents an ending because the user did not respond.

### Quiet hours

Hermes asks whether the user wants quiet hours and, if so, when they begin and
end. Alerts due during quiet hours remain pending and are not delivered during
that period. Quiet hours are a user preference that applies across tracking
areas and can be changed or disabled.

### Scheduled measurements such as blood pressure

Hermes asks how often the user wants to record the measurement, at what times,
and whether reminders are wanted. Hermes records the schedule chosen by the
user; it does not recommend a medically appropriate schedule.

Each scheduled reminder is sent once. If it is ignored, Hermes waits for the
next scheduled reminder. It does not send a second prompt, invent a reading, or
mark a measurement as missed unless the user explicitly records that fact. A
late measurement is saved with the actual measurement time.

## Product boundary

Hermes is an adapter around an independent wellness core:

```mermaid
flowchart TD
    H["Hermes conversation"] --> A["Hermes adapter"]
    A --> C["Wellness core"]
    D["Future dashboard"] --> C
    C --> S["Local record"]
```

The core owns tracker definitions, entries, validation, corrections, queries,
and user-requested downloads. The Hermes adapter exposes those capabilities as
conversational tools. A future dashboard or another assistant should be able to
use the same core and local tracker data.

## Data and sharing boundary

Tracker data remains local. The product does not import medical records, link to
healthcare systems, or automatically send tracker data to another person or
service.

A user may deliberately download a copy of their tracker data to their own
device. That file is under the user's control. They may keep it private or share
it with family, a healthcare professional, or anyone else they choose. The
product does not monitor, transmit, or control what happens to the file after
download.

## Success for an early prototype

An early prototype is useful if the user can create the four personal wellness
areas, log several real-life events naturally, verify exactly what was saved,
correct mistakes, and retrieve an accurate summary without editing files by
hand.

## Decisions still open

- Which details the first user wants to capture for each of the four areas
- When Hermes should save immediately versus request confirmation
- The local storage format and encryption approach
- Whether the first interface needs a minimal review screen
- Which download formats are required initially
- Whether a pending alert should be delivered immediately when quiet hours end
