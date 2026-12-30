# 4Service compatibility milestones

## Keyboard and context-menu audit

The hash-checked references are Monitor **3.4.9.73**, SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`, and DataValidation **3.4.9.76**, SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. Selected-type REA records are `ev_7fd36fee337acb508e887af8984fa30bdfc6826a8a7017462e6fe5b4cb72f5a1` and `ev_94e1823bcf3adc013b635ced81f899511b5358c810b9ae479f56cb848533621f`. Raw evidence stays under ignored `.local/evidence/monitor-dv-shortcuts.rea.json`.

| Surface | Original evidence | Optimo coverage and remaining work |
|---|---|---|
| Monitor refresh and search | `InitializeComponent` (`0x060004f1`, IL 80270) assigns the Aggiorna shortcut. `frmMain_KeyDown` (`0x06000426`) dispatches by tab, including batch search and Postazioni refresh. | F5 reaches Aggiorna from anywhere in the Monitor window and refreshes the active supported tab. Batch search remains available from its toolbar action. Other native shortcut branches need individual acceptance. |
| Monitor batch context menu | `ContextMenuStripBatches_Opening` (`0x060004e1`) governs visible and enabled actions. | Right-click, Shift+F10 and the Menu key share the same context actions. Layout tools, bulk mutations, vendor export and external integrations have separate evidence and fixture requirements. |
| DataValidation batch picker | `frmScegliBatch_KeyDown` (`0x06000551`, IL 52/119) and `DataGridViewBatches_KeyDown` (`0x06000553`, IL 68/129) reach the refresh and acquisition controls. | F5 refresh and Enter resume use the same queue and reviewer checks as the buttons. |
| DataValidation scan and thumbnails | `GdViewer_KeyDown` (`0x06000328`) and `ListViewImages_KeyDown` (`0x0600033e`) are separate keyboard handlers. | The scan keeps frame-scoped F5/F8. The thumbnail menu offers guarded Split and Merge. Other record-level actions and configured shortcut overrides need runtime acceptance. |

The review covers static command and layout evidence from the selected forms. Vendor artwork, screen-by-screen visual identity, configured workflows and original runtime acceptance have separate requirements.

## Postazioni and classic review check

Monitor shows fixture batches with a station lock in **Postazioni** and batches with a reviewer lock in **Utenti**. Both lists are read-only and load on entry or refresh using the fixture Monitor account. Vendor context actions and full profile selection are open. **Produzione** has read-only batch detail with stored counts and activity-date filters. Vendor box summaries and phase timing remain open. [Postazioni trace](MONITOR.md#postazioni) · [Utenti trace](MONITOR.md#utenti) · [Produzione trace](MONITOR.md#produzione).

The DataValidation classic workflow covers scan review, thumbnails, page organization and Jet-backed sticky notes. The REA main-form scan identifies distinct vendor freehand and rectangular highlights. Their annotation storage and PDF behavior still need a matching-runtime replay before a replacement is added.

**29 December update:** one rectangular highlight per TIFF frame is now available, with rotation, publication and erase. Freehand highlights, multiple rectangles, XMP sidecars and annotated PDF output remain open. [Trace](DATAVALIDATION.md#rectangular-highlights).

## Read-only Statistiche checkpoint

Monitor now reports published statistics for selected unlocked fixture batches, with per-job/site statistics authorization, stale-selection checks, file/frame counts and saved review-field states. The original selected-batch form also writes SQL counts and `ImageCount.txt`; this replacement deliberately reads without those side effects. Original count writeback, DATA.4DB and custom statistics remain unimplemented. [Exact-build trace and counting definitions](MONITOR.md#read-only-selected-batch-statistics).

## Monitor filter catalogs and batch actions

Monitor reads client/job choices from active Applications, status choices from active jobs’ Status entries plus the fixture’s EXPORTED state, and site/line choices from Lines. The grid supports right-click and Shift+F10. Its menu uses existing fixture checks for status, priority, routing, assignment and unlock, and exposes published documents, logs, PDFs, both histories and the checked batch folder. Search uses one batch ID/date dialog. CSV remains a local report of the applied filter and sort.

Recordings show Monitor **2.4.9.50**. Static REA evidence comes from the supplied **3.4.9.73** build. The vendor’s role-scoped filter catalogs, layout changes, destructive and bulk actions, vendor import/export, statistics writeback and custom statistics, labels, publication checks, and external integrations remain open. Unsupported menu items stay disabled. [Monitor evidence and behavior](MONITOR.md#batches-catalogs-and-right-click-actions).

## 24 December 2026 - focus and Monitor counts

The review canvas used to take focus when clicking a saved note marker. The marker now preserves the previously focused field while opening the note editor. The 900x620 regression clicks the marker, opens the real Windows Delete confirmation, cancels it, sends Escape and checks the reference entry has focus. This uses Windows messages and a Tk-generated key event with an isolated SQL/Jet batch.

The temporary **Compare published counts** action was removed from Monitor to keep its Batches workflow within the supplied 4Service reference.

## 28 December 2026 - Batches screen alignment

The Batches view now presents the reference's four filters (client, job, status, site/line), ten visible columns (Customer, Job, Name, Status, Box, Supporto, Dimensione, InsDate, Note, Message), and a selection footer with found and selected totals. The SQL bridge now returns the total row count and the fields shown by the grid. The existing fixture-safe inspect, export, status, priority and assignment behavior remains available through the current app's controls.

This is a partial UI match, not complete 4Service parity. The screenshot identifies Monitor **2.4.9.50**, while the available decompiled Monitor is **3.4.9.73**. The current standalone app still has only Batches, Sessioni and Storici tabs; the reference also shows Postazioni, Processi and Produzione. Delete, merge, new-batch and vendor-specific assignment/export actions are not recreated because the available build evidence and safe replacement workflows do not establish their behavior. Manual UI inspection showed the new grid, filter strip and bottom footer. The isolated SQL Server or Jet fixture was not running, so populated field values and footer totals still need a disposable fixture replay.

Full parity remains open. Application setup editing, production/statistics views, wider archives, bulk actions, direct scanner and image cleanup integration, vendor annotations and automatic exporter scheduling need additional evidence and isolated acceptance. The configured delivery-note replay and barcode TIFF intake replay use synthetic fixture data. They do not establish acceptance against a representative redacted customer job.

## 28 December 2026 - Batches screen and REA follow-up

The latest screenshots were used as the visual source. Batches now has the six visible tabs, eight primary icons (without the extra statistics icon visible in the later executable’s metadata), funnel and search controls, four compact filters, and a horizontally scrollable projection of the configured columns. The Strumenti menu mirrors the screenshot labels; CSV and output-folder actions are wired, while unsupported entries stay disabled. REA source mapping is recorded in [HANDOFF.md](HANDOFF.md#henri--exact-build-monitor-batches-ui-pass).

The running local fixture displayed 469 rows; the first 14 columns and far-right metadata were visually inspected, along with the footer totals. Source batch 1001 was not modified. Python compilation and `git diff --check` passed; no test suite or state-changing batch actions were run. Delete, new-batch and merge icons remain disabled, and Postazioni, Utenti and Produzione are empty tab shells. The supplied screenshots identify 2.4.9.50, while the available executable inspected by REA is 3.4.9.73. Therefore layout coverage is screenshot-based, but unshown screens and behavior remain unverified.

The later filter reference prompted compact labeled controls for Cliente, Lavoro, Stato and Sede. The grid now draws horizontal and vertical dividers around visible cells and was visually checked in the live Monitor window. Filter values and rows still come from synthetic local data; no test suite or batch mutation was run for this follow-up.


Working review: 22 December 2026, starting at `e5175a8` (includes `f085131`).
This is a workflow map, not a percentage-complete claim. The videos demonstrate
particular jobs and older builds; an indexed method is evidence of a path, not
proof that every deployed job behaves the same way.

## What to deliver next

| Milestone | Current replacement coverage | Evidence still needed / acceptance gate |
|---|---|---|
| Review a configured job | Customer form; required/optional text, numeric, date and list fields; shared fields; dependent lists; lookup and fill; bounded hooks; corrected/error exits; replacement unresolved-document queue with reasons and navigation. | One representative redacted job definition, its scan set and expected values, messages and outcomes. Run it from intake to export. Arbitrary scripts are unsupported. |
| Organize and correct documents | Full-workspace grouped thumbnails, counts/dividers, TIFF/scan navigation, rotation, split/merge, delete/restore, keyboard context menu and a separate editor for staging page and document order. | Native Windows menu acceptance, additional Impaginatore controls, duplication and all-record structural actions need separate evidence. |
| Automatic field derivation | One fixture job imports ordered CodeReader results, prefills the complete barcode for review, and applies the demo's conditional derivation on confirmation. Missing barcodes stay pending for manual entry. Derivations survive pause and reopen, and PDF output matches source pages. | Replay with a representative redacted job and its expected results. General IF/MID and script compatibility still need separate evidence. |
| Read and group incoming scans | Local TIFF files/folders, Windows OCR candidates with page links, existing result files, ZXing-C++ recognition compared with CodeReader.NEW for one barcode review job, and watched ZIP intake with duplicate handling. | Replay with representative redacted scans and expected grouping. Vendor scheduling, effective deployed reader settings and other separator rules need their own evidence. |
| Monitor and control work | Filtered/paged queue and CSV, counts, published explorer, histories, permission-checked batch folders and CodeReader/ReleaseProcess logs, bounded authorized status/priority/reviewer/site/line changes and recovery guards. | Full profile/permission combinations, production/statistics views, wider archives, bulk actions and representative redacted logs need separate evidence. |
| Application Setup | Read-only inspection of SQL fields, process configuration and status definitions. | Editable job/field/process configuration is a substantial missing application. Establish schema, validation, permissions, audit and safe test-job creation before implementing a write surface. |
| Automatic release/export | Independent PDF export, log/hash checks, EXPORTED transition and failure/retry recovery on the fixture. | The demo's job-specific exporter, linked scheduler/service registration and paired success/failure traces were not supplied. Do not label fixture PDF output as vendor exporter parity. |
| Image tools | Fit/zoom, per-page rotation, reading ruler, OCR overlays, page navigation and one review sticky note per frame with guarded deletion and publication. | Original XMP interoperability, other annotation tools, vendor export behavior, printing, processed image variants and scanner/cleanup workflows need evidence and acceptance. |

## Keep handoffs outcome-based

Each handoff should identify one customer workflow, its before/after behavior,
the video timestamp and/or exact-build REA anchor, disposable acceptance IDs,
saved-data checks, failure/recovery checks and explicit differences. Small layout
fixes belong inside that outcome rather than becoming the entire roadmap.

The next preferred milestone is **one representative job end to end**: intake,
recognition/grouping, configured validation and derivation, correction,
pause/reopen, completion, expected output and Monitor evidence. Until real job
inputs are available, advance only the supported parts demonstrated by the
recordings and supplied binaries. Keep business-rule assumptions explicit.

## Evidence and scope

- Video 3 at **02:20** was revisited on 22 December: Application Setup shows the
  complete-barcode length check and conditional `BARCODE=MID(...,3,17)` / direct
  copy postprocessing. This is configuration evidence, not a recorded runtime
  save. Samples at 01:00 and 01:40 show Setup and its field list. No audio was
  assessed in this pass.
- The [demo review](DEMO-WORKFLOW.md) retains earlier timestamped observations
  across all three recordings. Its older gap tables are historical snapshots;
  several listed gaps have since been implemented.
- [DataValidation findings](DATAVALIDATION.md), [Monitor findings](MONITOR.md),
  [export dispatch](EXPORT-DISPATCH.md), the evidence index and the current
  [handoff](HANDOFF.md) hold method identities and acceptance details.
- Original files and source batch **1001** are protected. Use disposable batches.
  Test passes on the replacement's SQL/Jet fixture do not establish complete
  native vendor-runtime or production acceptance.
