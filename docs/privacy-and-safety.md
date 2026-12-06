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

## Local storage and permissions (v1)

- Tracker data is stored locally in a single SQLite database (`~/.hermes-wellness/wellness.db`).
- For `v1`, operating-system account protection combined with strict filesystem permissions (`0700` on `~/.hermes-wellness/`, `0600` on `wellness.db`) is the approved baseline. Separate database-level encryption (e.g., SQLCipher) is deliberately deferred beyond `v1`.
- The database stays on the user's device and is never automatically synced, backed up to a cloud service, or shared.

## Hermes and model privacy boundary

"Local storage" does not automatically mean "local-only inference." The design explicitly separates three boundaries and requires clear disclosure to the user:

1. **Local Wellness Core (`~/.hermes-wellness/`):** Owns the SQLite database, revision history, and user-initiated downloads. Never makes outbound network calls.
2. **LLM provider boundary (remote vs. local model):** If the user configures Hermes Agent to use a remote/cloud model provider, the user's conversational statements and the tool responses returned during that turn are sent to that provider. To minimize exposure, Hermes wellness tools must return **only the minimum scoped records or aggregated summary** needed to answer the user's explicit request — never dumping the entire tracker history into model context. Do not claim all data remains strictly on-device unless the user's Hermes inference path is also local.
3. **Hermes cross-session memory and session logs (`~/.hermes/`):** Hermes Agent maintains its own session transcripts and cross-session memory (`MEMORY.md` or memory plugins) outside `hermes-wellness`.
   - **Hard rule:** The Hermes wellness plugin skill must explicitly **prohibit Hermes from copying raw wellness entries, symptoms, medication logs, or health history into Hermes's general cross-session memory (`MEMORY.md`)**. Structured wellness data belongs exclusively in the local wellness database.
   - Onboarding and documentation must disclose that Hermes's own chat session transcripts live under `~/.hermes/` and are managed separately from deleting or purging records inside `hermes-wellness`.

## User-controlled downloads

The user may deliberately download a copy of their tracker data to their own
device in **Markdown**, **CSV**, or **JSON** format. The application does not
choose a recipient, upload the file, or track what happens to it. The user may
keep it private or share it with family, a healthcare professional, or anyone
else they choose.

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

## Remaining open privacy and safety questions

- **Deletion vs. revision history and backups:** Whether `v1` deletion defaults to soft-delete (reversible via undo/revision history) plus an explicit permanent-purge command, or immediate hard-delete, and how local backups should be handled.
- **Urgent-situation wording and triggers:** Exact phrasing and narrow triggering guidance for statements that may indicate acute emergency risk (still requires owner review before implementation).

## Safety boundary

The product may help a user organize observations and prepare a summary for a
health professional. It must not claim to determine what condition the user has,
whether a treatment is safe, or whether professional care is unnecessary.
