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

## Initial scope (v1)

The first working version (`v1`) is **Hermes chat + a thin local CLI (`hermes-wellness`) only** (no web or desktop dashboard). It will support:

- zero built-in health conditions or pre-installed tracking areas;
- creating, editing, pausing, and archiving user-defined wellness areas;
- three lightweight tracking patterns behind the scenes — **Episode**, **Measurement**, and **Activity / Quick Log** — selected from simple conversational questions without exposing technical labels;
- strictly opt-in optional details (such as a simple 1–10 pain/severity scale, triggers, treatment response, duration, and notes) that are never required or nagged for;
- logging events conversationally through Hermes with **save-when-clear** behavior, a concise receipt, and immediate correction or undo;
- deterministic clarification only when genuinely required facts are missing (such as medication time taken, episode end time on close, or an ambiguous category);
- recording multiple linked entries from a single statement (without implying causation);
- recording when an event occurred separately from when it was logged;
- reviewing, correcting, and deleting entries;
- requesting histories and concise summaries (such as monthly counts, medications taken, and episode durations);
- user-initiated local downloads in **Markdown**, **CSV**, and **JSON** formats;
- deterministic Core-owned reminders and quiet hours.

Example personal configuration (such as migraine, neck pain, lower-back pain, and exercise — or blood pressure, weight, and blood glucose) is created by the user during setup, not shipped as built-in product categories.

## Non-goals for the first version

- Diagnosis, treatment recommendations, or medication prescribing
- Emergency triage or continuous medical monitoring
- Importing medical records or connecting to healthcare systems
- Insurance, billing, or clinician workflow
- A built-in sharing service or public social network
- A comprehensive library of medical-condition templates
- Claims that a pattern proves causation

## Agreed interaction model

Conversation is the primary input. A typical exchange might be:

> User: Walked 30 minutes this afternoon, and my lower-back pain was a 5 afterward.

Hermes identifies the relevant user-created wellness areas, times, and any optional details the user chose to share (such as duration or a 1–10 pain scale). It preserves the original statement, **saves immediately when required facts are clear**, and returns a concise receipt showing what was recorded so the user can immediately correct or undo it.

If optional details (pain scale, triggers, treatment response, duration, notes) are omitted, they remain unknown and Hermes does not nag for them. Hermes pauses to ask a short follow-up **only when a genuinely required fact is missing or materially ambiguous** (for example, a medication logged without a time, an episode marked ended without an end time, or an unclear tracking category).

A single conversational statement may create linked entries across multiple tracking areas (for example, an Exercise log linked to a Lower-back pain log) without asserting that one caused the other.

A later dashboard may provide a second interface for reviewing entries, correcting mistakes, viewing trends, and downloading a copy of tracker data. For `v1`, the interface is **Hermes chat plus a thin local CLI (`hermes-wellness`)** sharing the same Wellness Core.

## Simple configuration

The user never sees a rules engine or technical tracker types. Hermes starts with **zero built-in categories** and asks short questions in ordinary language, such as:

- What would you like to track?
- Does it start and end like an episode, is it a reading/number, or is it a quick log/activity?
- Would you like any optional details (like a simple 1–10 pain scale) or keep it minimal?
- Would you like reminders? If so, what times or interval?
- Do you want quiet hours? If so, what hours?

Hermes stores the answers as tracker configuration mapped to one of three lightweight patterns (**Episode**, **Measurement**, or **Activity / Quick Log**). Everything beyond the bare minimum remains strictly opt-in.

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
end. Quiet hours are a user preference owned by the Wellness Core that applies
across tracking areas and can be changed or disabled. No wellness alert is
delivered during quiet hours.

When quiet hours end:

- **Held episode check-ins** (such as an open migraine follow-up that became due
  overnight) are delivered **once** when quiet hours end (deduplicated even if
  multiple intervals elapsed), and the next interval counts forward from
  delivery or response.
- **Stale scheduled measurement reminders** (such as a measurement reminder
  whose scheduled time fell inside quiet hours) are **skipped** without nagging;
  Core waits for the next scheduled reminder time.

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

- Exact deletion semantics in v1: soft-delete by default (preserving revision history and undo) with an explicit permanent-purge command, versus immediate hard-delete
- Exact wording and triggering policy for statements that may indicate urgent risk
- Exact Hermes Agent runtime version and scheduler/notification hook signatures (to be verified against the target Hermes Agent installation before implementing the adapter)
