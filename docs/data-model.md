# Proposed Data Model

This document describes concepts rather than a final database schema.

## Design requirements

- Wellness areas are created by the user.
- Different areas can collect different information.
- The original conversational statement is retained.
- Unknown values remain unknown; the assistant must not fill gaps by guessing.
- Corrections are visible and attributable.
- Occurrence time and logging time are separate.
- The user can deliberately download a portable copy without Hermes.

## Core concepts

### Profile

Represents one local user and their preferences. The first version assumes one
profile per installation, but the record format should not make future profile
separation impossible.

### Wellness area

A user-defined topic to track.

Proposed properties:

- stable identifier;
- user-visible name;
- optional description and purpose;
- active, paused, or archived status;
- user-selected fields;
- preferred scales or units;
- optional schedule and reminder preferences;
- optional episode behavior, including a user-selected check-in interval;
- creation and update timestamps.

The initial profile would create areas named Migraine, Neck pain, Lower-back
pain, and Exercise. These names do not belong in the product schema.

### Field definition

Describes a piece of information that may be recorded for one wellness area.
Candidate field types include number, scale, text, yes/no, choice, duration,
measurement with unit, date/time, and tags.

Fields should be configurable rather than inferred from the tracker's name. A
user could therefore choose different migraine fields from another migraine
user.

### Entry

Records something that occurred in relation to a wellness area.

Proposed properties:

- stable identifier;
- wellness-area identifier;
- event type chosen from a small generic vocabulary;
- occurrence time or time range, including separate start and end values when
  relevant;
- time logged;
- structured values supplied by the user or extracted from conversation;
- original user statement;
- source, such as Hermes conversation or manual entry;
- interpretation status and uncertainty notes;
- optional free-form notes;
- creation, correction, and deletion metadata.

Possible generic event types include observation, measurement, activity,
treatment, medication, and note. This vocabulary is a proposal and should be
tested against real logging examples before it becomes fixed.

Medication events require the date and time taken. If the user does not provide
that time, Hermes asks for it. Dose and response remain optional. The tracker
may calculate elapsed time from a recorded medication event, but it does not
calculate or assert when another dose is safe.

An episode can be active or ended. Start time, logged time, and end time are
separate. An ending time may be exact, approximate, or unknown, but Hermes must
not infer it from silence.

### Reminder preference

Stores whether reminders are enabled, the user-selected times or intervals,
and the user's quiet hours. The user sees simple conversational questions rather
than a general-purpose rule editor.

An episode reminder can remain pending while the episode is open. A scheduled
measurement reminder is sent once; if ignored, the next action is the next
scheduled reminder. Ignoring a reminder does not create a measurement or a
"missed" entry.

### Revision

Records a correction without silently erasing what was previously stored. The
user-facing interface can show only the current entry by default while retaining
enough history to explain changes.

### Relationship

Optionally links entries without asserting causation. For example, an exercise
entry and a later pain entry may be related by the user or grouped for review.
Automated pattern analysis should describe associations cautiously.

## Conversational write flow

1. Receive the user's statement.
2. Identify the likely wellness area and occurrence time.
3. Extract only supported values.
4. Preserve the original statement.
5. Identify material ambiguity.
6. Ask a follow-up question when necessary.
7. Show or clearly acknowledge what will be stored.
8. Save through the wellness core.
9. Allow immediate correction or undo.

## Query and download concepts

The core should support filtering by wellness area, date range, event type, and
tags. A user-requested download should include tracker definitions, current
entries, original statements, units, and enough revision information to
preserve meaning.

The application does not import medical records or connect to healthcare
systems. It does not automatically send downloaded data anywhere. Once a user
downloads a file to their own device, that file is under their control and they
may share it with anyone they choose.

Human-readable summaries must be derived from the stored record and should
distinguish direct facts, user-attributed causes, and system-observed
associations.

## Questions to resolve with real examples

- Which fields are useful for each of the initial four wellness areas?
- Can a single statement create entries in more than one area?
- How should recurring or continuous symptoms be represented?
- Which optional medication details are useful beyond the required time taken?
- Should exercise be recorded as its own area, a general context event, or both?
- How much revision history should be visible to the user?
