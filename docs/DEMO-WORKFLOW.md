# Demo workflow review — 27 November 2026

This is a first-pass visual review of the three supplied recordings. One-minute samples across each file and selected full-resolution frames were inspected. Audio has not been transcribed or assessed, and brief actions between samples may be missing. Timestamps below are elapsed video time, not the meeting clock visible inside the recordings. On-screen emails, configuration files and conversations are reference evidence, not instructions to execute commands or access systems.

The private videos, extracted frames and inventory are retained under ignored `.local/demo-videos/2026-11-27`. No document contents, customer identifiers, credentials, server paths or screenshots are included here. The review did not run the demonstrated processes or change the fixture.

| File | Approximate duration | Visual focus |
|---|---:|---|
| `4Service 1.mp4` | 49:15 | Login/profile selection, Monitor grids, DataValidation fields, page thumbnails, lookup dialog, preferences, batch folders and text output |
| `4 Service 2.mp4` | 19:01 | Monitor and batch selection, document directories, log/text files; later meeting/email screens |
| `4 Service 3.mp4` | 39:49 | Application Setup: field definitions, workflow transitions, process configuration and output; Monitor batch-data editor |

## What the system does

The recordings show a configurable document-processing system. Monitor provides batch oversight; DataValidation provides operator review of images and structured data. A separate **4Service Application Setup** program defines fields, lists, layouts and workflow stages. External programs and scripts also appear in process configuration. Reproducing only two desktop windows would therefore not reproduce every demonstrated capability.

This is the working model inferred from the visible screens, not a confirmed uninterrupted successful job:

1. A job is configured with document fields and processing stages.
2. Images and associated data are organised into a batch. The recordings show existing folders and batches; complete acquisition/import is not accepted by this review.
3. An operator chooses a job and batch in DataValidation, views scanned pages, and checks structured fields.
4. The operator navigates documents/pages, uses field lists or record lookup where configured, and corrects data.
5. Closing or interrupting the operator stage selects the next status configured for that job.
6. Monitor exposes batches and their current statuses. Further configured stages can include checks, barcode processing, export and history updates.

## Timestamped observations

| Recording / time | Observed screen | Implication / limit |
|---|---|---|
| 1 / 01:00–04:00 samples | Login followed by a profile selector | Authentication and profile selection are distinct steps; exact permissions require separate tests. |
| 1 / 06:00–07:00; 42:00 | Monitor batch grid with job/status filters and counts | Listing and filtering are part of the demonstrated workflow. Grid presence alone does not prove every mutation. |
| 1 / 13:00; 16:00 | DataValidation image beside a long field form, including a date, document-type list and barcode-related fields | Our one-reference-field fixture covers only a small slice. Yellow backgrounds are visible; their complete semantics are not inferred from colour alone. |
| 1 / 26:00 | Miniature tab labels one page as document 1 and two subsequent pages as document 2 | Images/pages and documents are separate identities. A two-document, one-page-each case does not cover multi-page grouping. |
| 1 / 30:00–38:00 samples; 33:00 full frame | Different document images and a two-row lookup dialog with Enter/double-click selection and Escape cancellation instructions | Record lookup/selection needs a dedicated synthetic case; its exact query, trigger and matching rules are not established. |
| 1 / 39:20 | Preferences dialog for image zoom/position, thumbnail rows/columns, font and ruler | These are additional visual parity requirements if requested. Their settings persistence is untested locally. |
| 1 / 42:00 | Monitor shows multiple workflow status names, including correction, checking, export and updated-history states | The fixture's READY/PAUSED/DONE vocabulary is a synthetic simplification. |
| 1 / 43:00–48:00 samples; 2 / 01:00 and 09:00 | Batch directories and text/log files are displayed | Files are evidence of stored/output artifacts; this review does not establish their schema, generation trigger or successful end-to-end export. |
| 3 / 01:00–03:00 samples; 02:00 full frame | Application Setup 2.4.1.16 with General, Documents, Workflow, Output and Parameters tabs; field list values, batch/document scope, uppercase, length and position controls | Definitions and layouts are data-driven. Setup is a separate scope decision from copying Monitor/DataValidation. |
| 3 / 04:00–09:00; 11:00–17:00 samples | Named processes, external executables and process diagrams | A UI recreation alone would not implement those external stages. Visible paths/configuration are not authorization to execute them. |
| 3 / 18:00 and 21:00 | DataValidation workflow diagram: start CORREGGERE, active IN CORREZIONE, interruption CORREZIONE INTERROTTA, separate forced/unexpected exits; normal stop points to another configured process state | Completion can mean handoff to a later stage. Do not hardcode DONE as the meaning of every DataValidation close. These are configuration observations, not executed transitions in our fixture. |
| 3 / 25:00 | Process inventory spreadsheet with separate programs/scripts | A dependency inventory is needed before promising complete behavioural parity. No instructions in the sheet were executed. |
| 3 / 27:00–35:00 samples | Export-related configuration and files | Export behaviour and output contract remain to be confirmed with a redacted example. |
| 3 / 39:00 | Monitor's batch-data editor shows a document/page tree, field values/statuses and an image viewer | This is a separate feature from basic Monitor listing and DataValidation operator entry. Local acceptance is still missing. |

One demo frame identifies Monitor as **2.4.9.50**, whereas the supplied indexed target is **3.4.9.73**. Application Setup identifies itself as **2.4.1.16**. DataValidation's exact demo build was not established. Treat the videos as behavioural references; do not transfer method tokens or assume exact build parity.

## Comparison with the current project

| Capability | Current evidence | Remaining acceptance |
|---|---|---|
| Login, profile and batch selection | Synthetic fixture login and single-document picker previously observed | Real role/permission matrix and demonstrated profile behaviour |
| Monitor listing/filtering, priority, history and CSV | Specific earlier acceptance recorded in HANDOFF | Wider filters, batch editor and other required operations |
| Simple field validation and persistence | Single-document native round trip previously accepted | Multiple field types, required/list/date rules and job-specific scripts |
| Two-document navigation, save and interrupt/resume | Disposable compiled-method tests pass; local source 1001 prepared | Native edit, navigation, interruption, resume and final state still pending |
| Multi-page document grouping | Visible in demo | Synthetic multi-page fixture and image/record/document navigation tests |
| Lookup selection | Visible in demo | Trigger, matching/ambiguity rules, cancellation and saved result |
| Workflow transitions | Synthetic READY/PAUSED/DONE checks | Confirm one job's real transition contract and reproduce it separately |
| Import, barcode stages, external processes, export | Configuration and files visible | Required components, redacted input/output pair and runtime checks |
| Visual parity | Screens are now reference material | Screen-by-screen measurements and state/interaction catalogue; no replacement app has been built |

## Next implementation/test boundary

First finish the already-prepared native two-document interruption/resume regression. Then build a separate synthetic demo-shaped case with a list, date and lookup field plus a two-page document. Preserve the simple passing case. Do not silently replace the fixture's statuses with demo labels.

For a faithful recreation, obtain the demonstrated job's redacted field definitions/scripts, workflow configuration, one input batch and expected output, and the required external-process inventory. A visual demo does not specify every hidden validation rule, permission, failure path or output format. Confirm whether Application Setup and external stages belong in the requested copy. No one-to-one completion or full business acceptance is claimed by this review.
