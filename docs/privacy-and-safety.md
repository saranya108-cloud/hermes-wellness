# Privacy and Safety

Wellness information is sensitive even when the product is not presented as a
medical device. Privacy and safety are product requirements, not optional
enhancements.

## Proposed privacy defaults

- Keep tracker data on the user's device unless the user deliberately downloads
  a copy.
- Do not import medical records or connect to healthcare systems.
- Do not include personal records, transcripts, or exports in the source-code
  repository.
- Do not send stored history to an AI provider unless it is needed for an
  explicit user request.
- Minimize the amount of history sent for each request.
- Make external model and service use visible to the user.
- Do not provide automatic cloud synchronization, remote backup, or sharing.
- Provide deliberate download and complete deletion controls.
- Keep secrets and credentials outside the wellness record.

## User-controlled downloads

The user may download a copy of their tracker data to their own device. The
application does not choose a recipient, upload the file, or track what happens
to it. The user may keep it private or share it with family, a healthcare
professional, or anyone else they choose.

Before download, the interface should make clear that the resulting file may
contain sensitive personal information and will be outside the application's
local protections. This notice informs the user without restricting their
control of their own data.

## Repository safety

The repository should include synthetic fixtures only. Examples must not be
copied from a real user's health history. Development logs and error reports
must avoid recording entry contents by default.

Future version-control protections should include ignores for local databases,
exports, environment files, and diagnostic logs before any working storage is
introduced.

## Interpretation safety

The assistant should:

- preserve uncertainty rather than invent details;
- separate the user's own attribution from an observed association;
- avoid presenting correlation as causation;
- show the source period and data completeness behind summaries;
- make it easy to inspect the entries supporting a conclusion;
- avoid diagnosis, prescribing, or medication changes;
- state when the record is too sparse or inconsistent to support an observation.

## Urgent situations

The application is not an emergency monitor and cannot guarantee detection of
urgent symptoms. Its interface should not imply continuous surveillance.

Before implementation, the project needs a narrowly written policy for handling
statements that may indicate urgent risk. That policy should favor clear advice
to seek appropriate real-world help while avoiding unsupported diagnosis. The
exact language and triggering behavior remain design decisions requiring review.

## Security questions for the design phase

- Is operating-system account protection sufficient for the first local
  prototype, or must the database be encrypted separately?
- How will local backups be protected?
- What is the minimum information Hermes needs for each query?
- Which download formats provide useful context without unnecessary data?
- How will deletion interact with backups and revision history?
- What threat model is appropriate for an open-source personal tool?

## Safety boundary

The product may help a user organize observations and prepare a summary for a
health professional. It must not claim to determine what condition the user has,
whether a treatment is safe, or whether professional care is unnecessary.
