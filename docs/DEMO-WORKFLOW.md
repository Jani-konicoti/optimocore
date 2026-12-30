# Demo workflow review — 27 November 2026

Update after the historical gap review below: the standalone grid/filtered CSV now include stored document/page/image counts, and review preferences persist field font size. See the current HANDOFF, MONITOR and DATAVALIDATION entries for the isolated acceptance evidence. The table below remains the snapshot at `10482f2`; totals scope and the other evidence gaps remain open.


## Implementation gap review — 15 December 2026

Compared standalone `main` at `10482f2` with the hash-matched Monitor and DataValidation builds and retained frames from the three recordings. The original MP4s were unavailable in this checkout. Video 1's retained grid frame `v1-2600` shows **NDoc**, **NPag** and **NImg**. Video 2 at 09:10 shows a processing log open in a text editor. Video 3 at 26:40 shows a separately configured scheduled export with distinct outcome fields. The earlier timestamped review supplies additional context for the preferences and batch editor. The video Monitor build differs from the supplied build. The executable checks were static.

| App | Implemented at `10482f2` | Remaining work |
|---|---|---|
| Monitor | Filtered and paged batch queue, all-matching CSV, published batch/scan explorer, job inspection, status and batch histories, Sessions and one Storici source, export log/PDF viewing, guarded single-batch actions and note/type/subtype edits. | Document, page and image counts in the queue and CSV. The original totals command needs a scope check before implementation. Production/statistics views, wider archive sources and application-managed processing logs need source, filter and permission evidence. Duplication, wider batch editing and multi-batch actions need separate authorization, audit and recovery traces. |
| DataValidation | TIFF intake, Windows OCR and stored barcode-result grouping, page navigation and regrouping, saved frame rotation, configured and optional fields, lookup/fill, dependent dropdown, pause/resume, manual PDF export and some persisted review preferences. | Saved verification-field font size, additional image/data-entry layout and thumbnail preferences. Direct scanner and vendor image cleanup need input/output evidence. One real job's lookup, validation stages and configured error exits need redacted examples. Current hooks, profile/picker rules and OCR/barcode handling cover bounded fixture cases. |
| Application Setup and automation | Read-only job definition inspector and separate manual PDF export with retry behavior. | Full Setup editing, deployed scheduler/service dispatch, vendor exporter/output and their job-specific state transitions remain separate. Required evidence includes linked deployment records and paired success/failure runtime traces. See [Export dispatch](EXPORT-DISPATCH.md). |

### Exact-build anchors for the next slices

- Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`, complete selected-type record `ev_7a7e2f047c04b862b1af509eb0c38996d0ea641456842eb86952ba7ca2142024`. `frmMainMonitor.ToolStripButtonBatchEsporta_Click` (`0x06000437`) references the three count fields at IL 9569, 9587 and 9605. `ConteggiaTotaliBatchToolStripMenuItem_Click` (`0x060004d8`) references image, document and page counts at IL 1110, 1132 and 1154. The totals anchors establish the original command and its inputs. The population it totals still needs verification. `dbo.Batches` already stores the three counts, and the standalone `monitor-list` and `monitor-export-batches` queries omit them.
- DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, complete options/settings record `ev_b7186763a76707a9ed63712049cadcd696fbe9846b2b4b3ee39085eb3d8ae2`. `MySettings` exposes `DataEntryFont` (`0x06000089`/`0x0600008a`), `SplitterPosition` (`0x06000087`/`0x06000088`) and `ThumbsRow` (`0x06000091`/`0x06000092`). Video 1's earlier 39:20 review documents a font option. The current standalone preferences persist fit mode, thumbnail columns and ruler appearance.

Raw REA output is retained in ignored `.local/evidence/implementation-gap-review-2026-12-15.json`. No vendor code was executed and no fixture data was changed during this review. See [the current handoff](HANDOFF.md) for the implementation sequence and acceptance checks.

## DataValidation toolbar audit, 18 December 2026

Compared the 13:02 screenshot and current Optimo review with fresh samples from the three local MP4s. Video 1 was sampled every 30 seconds from 12:30 to 41:00, with direct frame checks at 13:02–13:03, 16:00, 25:55–26:15, 33:00 and 39:20. Videos 2 and 3 were sampled every minute. Video 1 shows the editor, the **Successivo** tooltip, the thumbnail workspace, the lookup dialog and Options. Video 2 mainly shows Monitor, folders and logs. Video 3 mainly shows Application Setup and the Monitor editor. Audio and brief actions between samples were outside this review. The demo build of DataValidation is unidentified.

The static column below comes from the supplied DataValidation 3.4.9.76 and its local C# reconstruction. The target hash was rechecked. SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, retained complete form evidence `ev_7433488d5cd165e1b1c75f5fb2af378ccbb552da68dafd02425006eeb6e8a640`. The form initializer is `0x06000373`. The table distinguishes recorded UI from static behavior. No native actions or fixture writes were run for this audit.

| 4Service controls | What the supplied build does | Optimo gap or disposition |
|---|---|---|
| Three curved arrows | Rotate left, 180°, and right. Handlers `0x0600030b`, `0x0600030a`, `0x06000309`. | One Rotate menu already covers the angles. Expose three direct icons if matching the interaction. Keep saved rotation in the menu. |
| **Primo**, **Precedente**, **Successivo**, **Ultimo** | First, previous, next and last batch record. Handlers `0x0600030e–0x06000311`. | Optimo's four arrows move between grouped documents. Keep document and record terminology accurate until the record mapping is implemented and tested. |
| **Ultimo modificato**, **Primo da correggere** | Jump to the last edited record or first record marked for correction. Handlers `0x06000317`, `0x06000352`. | Dedicated actions missing. Test the markers and enabled states first. |
| **Immagini elaborate** | Opens the folder for processed images associated with the current image. Handler `0x06000331`. | Missing. Check the applicable job, path scope and behavior when the folder is absent. |
| **Nuovo documento**, **Accorpa al precedente** | Start a document at the current record or merge with the previous document. Handlers `0x06000354`, `0x06000355`. | Optimo has bounded split, thumbnail reorder, and merge with the previous document. The supplied build copies the previous document's field values and statuses into the appended records. Optimo exposes one surviving field set for the combined document and retains the former field rows in Jet. |
| **Cancella / Ripristina** | Prompts to delete the current record or restore it if it was already deleted. Handler `0x060002f3`. | Missing. Verify when the action is enabled and how deletion, restoration, publish and recovery interact before implementation. |
| **Paginazione** | Opens a separate pagination editor on the working batch database, then reloads state in the main form. Handler `0x06000362`. | **Tools → Organize pages…** stages page and document order, including page moves between existing groups. [Trace and fixture behavior](DATAVALIDATION.md#paginazione). |
| **Evidenziatore**, **Nota**, **Evidenziatore rettangolare**, eraser | Freehand highlight, note, rectangular highlight and erase selected highlight. Handlers `0x06000363–0x06000366`. | **Tools → Sticky note…** saves one review note per TIFF frame. **Tools → Rectangular highlight** and **Erase highlight** handle one rectangle per frame. Freehand highlights and original export behavior remain open. [Save trace and fixture test](DATAVALIDATION.md#sticky-notes). |
| Horizontal and vertical arrows, magnifiers | Fit width, fit height, zoom in and zoom out. Zoom handlers `0x060002e8` and `0x060002e9`. The View menu also has zoom choices. | Fit modes exist in the dropdown. Direct fit and incremental zoom buttons remain open. |
| Blue triangles, book arrows, first/last record icons | Previous and next scan file (`0x06000358–0x0600035b)), previous and next page inside the active TIFF (`0x0600035d`, `0x0600035e`, `0x0600036b`, `0x0600036c`), and first and last record within the current document (`0x0600036e–0x06000371`). | Optimo page arrows currently traverse frames and scan files within the document. Separate scan-file and TIFF-page actions. Keep TIFF endpoint actions on their separately verified F5/F8 viewer keys or in the viewer menu. The original record endpoint icons are a different action. |
| **Stampa**, blue picture beside printer | **Stampa** opens the active viewer's print dialog (`0x06000357`). The picture control has a generic caption and an automatic setter (`0x06000471`). The similarly named click handler is wired to **Ultimo modificato**. No functional label or click for the picture control was verified. | Print is missing. Keep the picture control out of the implementation until its behavior is known. |
| Other build-defined tools | A conditional image-format selector opens an image variant dialog (`0x0600036d`). The thumbnail tools labelled select/deselect all documents actually convert every record to a separate document or group all records into one document (`0x06000368`, `0x06000369`). | Verify visibility and permissions before adding. Treat the two thumbnail tools as batch-wide edits. |

### Changes for the Optimo review screen

- Add **File**, **View**, and **Tools** menus using Optimo's own icon set and layout. Move **Open batch** and **Choose job** to one File action backed by the existing job picker. Move **Pause batch** and **Complete batch** to File under the original interrupt and close concepts. They already have equivalents in the supplied form. Move **Review preferences** to Tools. Keep those workflow handlers accessible.
- Give **Thumbnails** the full review workspace when active. Video 1 at **26:00** shows the grid across both pane positions, with document and page labels. Add available context actions there. Optimo currently keeps the form pane beside the thumbnail grid.
- Keep the standard review surface focused on the job fields and scan. **Rerun OCR** and **Export PDFs** are Optimo entries absent from the sampled 4Service review. Move them to existing tools or their dedicated workflows if strict review-screen parity is desired. Monitor is a separate application (`python -m monitor_app`). Preserve their existing recovery and publishing behavior.
- Replace repetitive per-field buttons and status words only after testing keyboard confirmation, lookup with multiple matches and cancel, validation feedback, and visible focus. Keep fields job-defined. The FastWeb screen shows more labels at once and includes job-specific fields farther down. Its yellow-highlight rule is still unverified.
- Implement navigation and direct zoom controls first. Verify three separate movements on a disposable batch with multiple records, multiple scan files, and multiple TIFF pages. Follow with thumbnail layout and menus. Keep record deletion, merge, batch pagination and annotation as separate fixture-tested changes.

## Original visual review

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

## Implementation gap audit

This earlier audit compared the standalone code at the time with the supplied Core inventory of 36 executable files and 132 application exports. It reviewed the retained frame index and OCR for 70 images from the three recordings and ran selected-type REA inspections of Monitor and DataValidation. The original MP4s were unavailable at the time. Full footage and audio still need review.

| Priority | Feature | Current coverage and next implementation |
|---|---|---|
| 1 | Job-defined fields in DataValidation | Recording 1 at 13:00 and 16:00 shows a date, a document type list and other fields. The matched export has seven fields, two configured lists, five required fields, and both document- and batch-level scope. A synthetic profile now verifies a document dropdown and a shared date through pause and reopen. Wider field types and job-specific validation rules remain. |
| 2 | Batch intake and recognition | Barcode grouping, OCR attachment and PDF export work through isolated SQL and Jet. Watched-folder intake now accepts TIFF ZIPs and deduplicates identical archives. Vendor archive metadata, job routing and OCR template parity remain open. |
| 3 | Monitor batch data viewer and operations | Recording 3 at 39:00 shows a document/page tree, field values and statuses, and an image viewer. The standalone read-only explorer now passes disposable SQL/Jet/Tk navigation and data/lock invariance checks; see MONITOR.md. Native visual parity remains separate. Single-batch fixture status/priority changes, reviewer/site assignment and unlock now have bounded permission, row-version, audit and recovery checks. Full vendor hooks, multi-batch operations, role parity and process launch remain open. |
| 4 | Application Setup and process handoff | Recording 3 shows field editing, workflow branches and separate scheduled export. The standalone Monitor job inspector now exposes field definitions, process transitions and the job's status catalog. Scheduled dispatch still needs a redacted scheduler association and success/failure run traces. The demonstrated job-specific exporter remains unavailable. See EXPORT-DISPATCH.md for the fresh registration trace, scoped inventory and the distinction between standalone failure injection and missing vendor runtime outcomes. |
| 5 | Operator preferences, acquisition and reporting | The recordings and packages show user preferences, image tools, batch import and reporting surfaces. The standalone review persists image fit, thumbnail columns and ruler appearance, and supports per-frame preview rotation. Saved image edits, scanner settings and historical reporting still need further work. |

REA confirmed the exact DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. Complete selected-type record `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046` locates `CreaCampo` (`0x060002bd`), `CaricaItemsCampoCombo` (`0x0600032c`) and `VerificaFormatoCampo` (`0x0600031d`). Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`, record `ev_8f347c99b5b013837563576e573c29c6db6023d16b1dc6c8e286227333ea5ea2` locates `CaricaTREEListBoxImmagini` (`0x0600081b`), `CaricaDocumento` (`0x06000822`) and `CaricaDefinizioniCampi` (`0x0600086a`) in the batch editor. These static coordinates support the two proposed slices. The full records remain under ignored `.local/evidence`.

## Comparison at the time of the first video review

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

## Original implementation/test boundary

First finish the already-prepared native two-document interruption/resume regression. Then build a separate synthetic demo-shaped case with a list, date and lookup field plus a two-page document. Preserve the simple passing case. Do not silently replace the fixture's statuses with demo labels.

For a faithful recreation, obtain the demonstrated job's redacted field definitions/scripts, workflow configuration, one input batch and expected output, and the required external-process inventory. A visual demo does not specify every hidden validation rule, permission, failure path or output format. Confirm whether Application Setup and external stages belong in the requested copy. No one-to-one completion or full business acceptance is claimed by this review.
## Review of the three recordings and their subwindows

Local frame sampling shows Video 1’s review workspace (**13:02**), batch picker (**14:47**), thumbnails (**26:00**), lookup results (**33:00**), Options (**39:20**), and Monitor batch grid and context menu (**42:00–44:30**). Video 2 shows the picker (**02:30**), a scan preview (**07:30**) and a processing log (**09:10**). Video 3 shows process setup (**26:40**) and Monitor’s batch editor with document fields and a scan (**39:00**). The recording shows Monitor **2.4.9.50**. The supplied binary is **3.4.9.73**.

| Surface | Hash-identified REA evidence | Optimo update or remaining boundary |
|---|---|---|
| Monitor search and filter windows | Monitor `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Search/status/editor/history record `ev_47138be2b17a5d0befab8e636bdcdaa34e92d626ab884cfb0161ebb656e14fcc`. Filter/main-form record `ev_a3228291cfd16f32b185b60fb660074c6df0fa9d006bc4af847f7265577fa8a6`. `SearchingBatch` (`0x0600041c`, IL 3609/9187) builds a name-contains predicate. | **Cerca batch** now accepts **Nome batch**. Names use literal substring matching alongside ID/date and the grid filters. Filtered CSV uses the same predicate. |
| Monitor status, editor and history | Same Monitor build and subwindow record. `ButtonOk_Click` (`0x060003fe`, IL 281) returns the selected status. The batch editor’s XMP loader (`0x06000825`, IL 89) calls the viewer. `ButtonHistory_Click` (`0x06000829`) opens the Jet history window. | Status change retains its existing profile and audit checks. The explorer and history already cover fixture reads. Vendor XMP display and the external processing-log format need their own evidence. |
| DataValidation options, picker and image browser | DataValidation `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. Options/settings record `ev_829700ddd8cd1bda32c485513688f6e1529b7c5133a89154666f485b14c467e4`. `Button1_Click` (`0x0600052a`, IL 113) opens the font chooser. The `DataEntryFont` property uses `0x06000089` and `0x0600008a`. Picker/browser record `ev_4679ca235dc3c212d91e68812c630b409082319b3f8ef1d2b55c7c51fa87ce70` includes the viewer’s XMP call at `0x060000fc`, IL 303. | **Opzioni** and standard Review preferences now choose an installed field font and preserve the current draft. The original’s font style serialization and external viewer annotation format remain open. |
| Page organization and setup | Impaginatore `afdbacd03f28584767a8fb555c3ebcba2d5cc1ee2a84e1fb28b84ecaebddfc7d`, MVID `e1fcdab4-b9f4-48c3-9419-a348e6d7bcb7`, record `ev_d635c5645d4a0e3057f2970f8db4351a69f551022f4335291a9d7a78ec80ac54`, `HandleSave` (`0x0600006e`, IL 218) enters the Jet writer. Configurator `7b639c578ccc9695feefb16c0540faff39f412c96d4e71e8725f48bfb079cdbf`, MVID `ee4aea41-8278-420f-aafc-64505f150e09`, record `ev_c92aef976512337bf262935d8b09df6be05fd5fd372207cdb957fa809267490f` covers its separate setup form. | Page organization uses Optimo’s guarded working-copy path. Setup inspection is available through the existing job inspector. Editing vendor configuration and executing configured exports remain separate workflows. |

This review uses sampled video frames and static executable evidence. Raw REA bundles stay in ignored `.local/evidence/video-dialogs-parity.rea.json` and `.local/evidence/video-dialogs-configurator.rea.json`.
