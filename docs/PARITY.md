# 4Service compatibility milestones

## 24 December 2026 - focus and Monitor counts

The review canvas used to take focus when clicking a saved note marker. The marker now preserves the previously focused field while opening the note editor. The 900x620 regression clicks the marker, opens the real Windows Delete confirmation, cancels it, sends Escape and checks the reference entry has focus. This uses Windows messages and a Tk-generated key event with an isolated SQL/Jet batch.

Monitor now offers **Batch > Compare published counts** for one selected fixture batch. It compares stored counts with published active documents, physical TIFF frames and distinct scan files. Missing scans and duplicate or invalid frame references show an error. The action is read-only. The original **Conteggia totali batch** supports selected rows and writes counts back. The standalone comparison does not implement that write or its permission and audit contract. Static REA evidence for the original handler is recorded in [Monitor](MONITOR.md#selected-batch-totals), including the distinction between its image and page counters. The standalone physical-page count can differ from the vendor file-based count.

Full parity remains open. Application setup editing, production/statistics views, wider archives, bulk actions, direct scanner and image cleanup integration, vendor annotations and automatic exporter scheduling need additional evidence and isolated acceptance. The configured delivery-note replay and barcode TIFF intake replay use synthetic fixture data. They do not establish acceptance against a representative redacted customer job.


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
| Monitor and control work | Filtered/paged queue and CSV, counts, published explorer, histories, bounded authorized status/priority/reviewer/site/line changes and recovery guards. | Full profile/permission combinations, production/statistics views, wider archives, bulk actions and processing-log integration need separate evidence. |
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
