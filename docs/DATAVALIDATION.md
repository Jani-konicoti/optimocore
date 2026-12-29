# DataValidation.exe findings

## Classic review and remaining annotation controls

Recording 1 at **13:02** shows the original review form beside the scan and the **Paginazione**, highlighter, note, rectangular highlighter and eraser controls. The replacement classic review connects pagination and sticky notes to the existing SQL/Jet workflow. Fresh selected-type REA work on DataValidation **3.4.9.76**, SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, is retained as `ev_9650ae84c5009411c54dd3de1eeb09daa0745d9a110909e1340d1fe9d30a465f`. `ToolStripPaginazione_Click` (`0x06000362`) opens pagination. The adjacent handlers `0x06000363` through `0x06000366` distinguish freehand highlight, sticky note, erasing a selected annotation and rectangular highlight. Optimo’s existing note editor supports deleting a saved sticky note. [Rectangular highlights](#rectangular-highlights) are traced and available. Freehand highlights, XMP interoperability and vendor PDF output remain open.

## Rectangular highlights

In Optimo, **Tools → Rectangular highlight** (**Evidenziatore rettangolare**) starts drawing on the current TIFF frame. Drag a rectangle on the scan; Escape or a second click cancels. Each frame holds one rectangle, and drawing again replaces it. **Erase highlight** (**Cancella evidenziazione**) removes it. The box is stored in `StandaloneScanHighlight` in the working Jet copy as unrotated source pixel edges by `(ScanId, FrameIndex)`. The reviewer lock, document/frame membership and previous-value checks match sticky notes. Pause or Complete publishes it. TIFFs and exported PDFs are unchanged. Run `python -m datavalidation_app.test_highlight_legacy`.

### Original trace

Static REA records cover DataValidation **3.4.9.76** (SHA-256 and MVID above, `ev_c093a2a4c48a98c068acefe1682415ef372a505f5e42c847e3a6d97af2694f67`) and GdPicture.NET.9 **9.4.0.3** (SHA-256 `1436847b85565268bda4598e7ed86e1b2eff5aac5df394597cc9ac10f6883657`, MVID `d09c19b3-8636-4a40-9673-cdac582040a7`, `ev_70fbd57e4113bc14e275495f69416a9c03198e4f786ea8d9918fbcc9c9b1b0dd`). Raw records are in ignored `.local/evidence/highlight-2026-12-29`.

- **Draw and save.** `ToolStripButtonHighlightRectangle_Click` (`0x06000366`, IL 91/250) starts the viewer's interactive yellow rectangle. `AnnotaionAdded` (`0x06000367`, IL 23) saves all annotations to the image name plus `.xmp`. The original does not limit the number of rectangles; one per frame is this slice's limit.
- **Coordinates.** `AddRectangleHighlighterAnnot` (`0x06000b23`) passes `Left + Width/2` and `Top + Height/2` to the annotation layer. The library describes Left and Top as the middle of the bounding box, and all four values as inches. The XMP serializer (`0x0600009c`) has `PageNo`, `Left`, `Top`, `Width` and `CanvasRotation` names. Converting Optimo's pixels to this form needs the frame's horizontal and vertical DPI.
- **Rotation.** `RotateImage` (`0x06000305`) calls `RotateAnnotations` at IL 1183 and saves XMP at IL 836/1250. `RotateAnnotations` (`0x060019b8`) accepts 90, 180 or 270 and adds the angle to `CanvasRotation`; its write is not to Left or Top. It loops over every loaded annotation. Whether that also turns highlights on other pages of a multipage TIFF needs a runtime check. Optimo keeps the box fixed on the source pixels and turns it with the frame.
- **Appearance.** `Render` (`0x06000d83`, IL 869) sets the raster operation to 9, a bitwise AND, so dark text stays readable. Optimo multiplies with pure yellow, which gives the same pixels.
- **Erase.** `0x06000365` deletes the selected annotation and saves the sidecar, without a confirmation call in the traced path.

### Original PDF output

Checked separately, statically. Among the supplied non-GdPicture binaries only `DataValidation.exe`, `Monitor.exe` and `ImageHighlighter.exe` contain an `.xmp` string or the XMP annotation calls. None of the supplied non-GdPicture binaries references GdPicture's `BurnAnnotationsToPage`, `SaveAnnotationsToPage` or `SaveDocumentToPDF`. The supplied build therefore shows no path that puts highlights in a PDF. The customer exporters seen in recording 3 are not in the supplied files, so whether delivered PDFs contain highlights is unknown.

## Sticky notes

**Delete note** is available when editing a saved frame note. It asks for confirmation; Cancel keeps the note and dialog. Deletion uses the same reviewer ownership, SQL review version, document/frame membership and saved-text checks as editing. It removes one `(ScanId, FrameIndex)` row from the working Jet database, using the previous text in the DELETE predicate. Pause or Complete publishes the change. Deleting the last note leaves an empty note table; it does not remove another frame's note or modify TIFF pixels. Completed batch notes remain read-only.

### Original deletion and last-annotation trace

The hash-checked DataValidation build below has `ToolStripButtonEraseSelectedHighlight_Click` (`0x06000365`). Complete REA record `ev_f7328bfacc3b9e86a150dd78b7a1093016a7d5ee3c0ed7ad250fd68bfbee5dd2` shows selected-annotation deletion in the main viewer at IL 313 and the image browser at IL 164, followed by `SaveAnnotationsToXMP` at IL 665/722. The handler is shared by annotations, including sticky notes; the image-browser branch protects the ruler. It does not delete the sidecar just because the last annotation was selected.

The supplied **GdPicture.NET.9.dll 9.4.0.3** (SHA-256 `1436847b85565268bda4598e7ed86e1b2eff5aac5df394597cc9ac10f6883657`, MVID `d09c19b3-8636-4a40-9673-cdac582040a7`) confirms the save chain:

- REA `ev_ca68f79730d071ea04c8f6fcae13cb9f0f30f2848aa6ba1065acd084b69907c1`: viewer filename overload `0x060019ed`, IL 96 → annotation-manager filename overload `0x06000b45`.
- REA `ev_0bd6f5ca5a12b115e48d3cc2c58ed314b95d711f95e1d04b81a6f63e841e36e8`: manager filename save opens the output and calls stream save `0x06000b48` at IL 128. Stream save obtains serialized bytes at IL 113 and writes them at IL 125.
- REA `ev_0185faf9b79e04d275bef166c5ade9d7233720787055114fe14a5edc848ff095`: serializer `0x0600009c` starts with the XMP template (`0x7000097d`), accumulates annotations in a count-controlled loop (count `0x06000066`, IL 391; loop test IL 278–282), replaces the annotations placeholder at IL 461 and encodes UTF-8 at IL 475. With zero annotations it takes the empty-loop path and still emits the wrapper. The file helper `0x06000888` has an existing-file delete/open-write path, independent of annotation count. This supports rewriting an empty sidecar rather than retaining its removed note.

These are static REA observations and CIL interpretation, not execution of the vendor viewer or byte-for-byte XMP interoperability acceptance. Optimo continues to store notes in Jet, not vendor sidecars. Raw selected-type records are ignored `.local/evidence/sticky-delete-{gdviewer,manager,serializer}.json`; regenerate with REA `inspect-managed-members` for exact types `GdPicture9.GdViewer`, `GdPicture9.AnnotationManager`, and `gdpicture_\u1706` / `gdpicture_\u172f`, respectively. Type names use those actual Unicode code points.

In DataValidation **3.4.9.76** (SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`), `ToolStripButtonPostIt_Click` (`0x06000364`, IL 249/353) calls the active viewer's interactive sticky-note action. REA record `ev_9fca690c4adb92a776e06947574a4adac2aa0f945d4ecd8410ac930c801cd536` shows `set_GdViewerMain` (`0x06000391`, IL 268) wiring `AnnotaionAdded` (`0x06000367`). Its IL 23 calls `SaveAnnotationsToXMP` against the current scan name plus `.xmp`. `CaricaeVisualizzaXmp` (`0x06000262`, IL 245) loads annotations from the sidecar when opening the scan. This is the original viewer's static save and load path. The deployed exporter's treatment of these notes is unverified.

In Optimo, **Tools → Sticky note…** adds or edits one note of up to 255 characters per TIFF frame during active review. Click the **Sticky note** marker to reopen the text. It is stored by scan and physical frame in the working Jet database, so Pause or Complete publishes it with the batch. The review shows the saved note after reopen. The manual PDF exporter keeps the source page images and leaves the review note in Jet. Run `python -m datavalidation_app.test_sticky_note_legacy` to verify the workflow on a disposable batch.

## Conditional barcode derivation (22 December 2026)

Video 3 at **02:20** shows Application Setup's rule:
`IF(LEN(BARCODECOMPLETO)=20;BARCODE=MID(BARCODECOMPLETO,3,17);BARCODE=BARCODECOMPLETO)`.
The preprocessor also checks lengths 12 or 20. These are recorded configuration
settings, not a runtime save demonstration. No audio was assessed in this review.

The source executable was rehashed as SHA-256
`bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID
`d74808a9-03f2-4e3f-b101-c198aff91fa6`. Retained complete REA record
`ev_f7328bfacc3b9e86a150dd78b7a1093016a7d5ee3c0ed7ad250fd68bfbee5dd2`
anchors `ValoreCalcolato` (`0x060002f9`): LEN at IL 3820 and MID at IL 9394.
`ElaboraScript` (`0x06000287`) calls the calculator and sets control text
(e.g. IL 5576 / 5586). This pass reused the retained extraction after rehashing;
it did not generate a new REA record.

A control-only compiled probe returned `23456789012345679` for
`MID(BARCODECOMPLETO,3,17)` with `00123456789012345679`. That is a **zero-based
index 3** in this build, not Visual Basic Mid's usual one-based start. The
12-character input `123456789012` returned an empty result for that standalone
MID call. The full conditional assignment initially returned the 17-character
result for the 20-character input and the unchanged 12-character input. Later
undisplayed interpreter replays stalled; this is not reliable native application
acceptance. `scripts/Test-BarcodeCalculation.ps1` separates the calculator from
an optional `-Assignment` interpreter probe; run the latter with an external
timeout. No SQL or Jet connection is supplied to this probe.

`--legacy-fixture new-barcode-fields` creates two disposable synthetic scans,
REFERENCE plus complete and derived barcode fields. The adapter accepts only the
exact rule above and its supported document-field definitions. It never executes
configured text. A complete barcode requires exactly 12 or 20 ASCII digits.
Confirmation saves the source and calculated target in one working-Jet
transaction, retaining leading zeros. A changed target becomes pending; an
unchanged target keeps its previous review status. Confirm the target separately.
The form refreshes the derived value without restoring an obsolete target draft,
while preserving unrelated drafts. Pause/reopen and PDF export use existing
publication, reviewer, lock and recovery paths.

**Deliberate difference:** the compiled assignment changes a WinForms control
without a Jet connection. The replacement durably stages the derived value as
pending with source confirmation, rather than leaving it only in an unsaved UI
control. This avoids losing derived output on pause and prevents silent approval
of a changed value. The fixture's digit-length check replaces the demonstrated
SETRIGHT/SETWRONG/EXITSCRIPT preprocessor for this rule. Neither generic script
interpretation nor the complete customer job is implemented. Run
`python -m datavalidation_app.test_barcode_fields_legacy` for the isolated workflow.


## Delete and restore a document

**What the original Restore writes.** REA member evidence `ev_83ecbf4ec9451d4010ee94ed313081ceefcf4e84aab4d38cf20546189a0a0695` binds `ForService.frmMainDV` to DataValidation 3.4.9.76, SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. The raw bundle is ignored at `.local/evidence/restore-record-rea-2026-12.json`.

In `RipristinoRecord` (`0x060002f4`), decimal IL 68–97 queries the application's `Fields` rows. IL 537–552 converts each field's `DefaultStatus` to an integer and stores it in local 5. IL 360–429 uses that same local to construct and execute `UPDATE Data SET Status = … WHERE FieldName = … AND RecNum = …`. The complete method calls contain no saved-value read or validation call. The update assigns only `Status`. The decompiled control flow uses `changePanel` to gate field recoloring. This is static evidence for the restore method. No original app or compiled method was run in this pass.

**Monitor fixture policy.** The published explorer labels the document **Deleted**, reports field status as **Deleted (99)**, and keeps the saved values and scans viewable. Its document edit controls disable and the server rejects a direct edit until DataValidation restores and publishes the document. Shared batch fields retain their own edit rules.

**Evidenced by the original (static).** DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, rechecked on 21 December 2026, local reconstruction of `frmMainDV`, with tokens taken from `.local/evidence/datavalidation-complete-members.json`. The toolbar button `ToolStripButtonDelete` toggles between **Cancella** and **Ripristina**. Its click handler (`ToolStripButtonDelete_Click`, `0x060002f3`) calls `CancellaRecordCorrente` (`0x060002f2`) with `conferma: true, RipristinaSeCancellato: true`. When the current record is not deleted, the handler asks "Cancellare il documento?". It then calls `CancellazioneRecord` (`0x060002f5`), which runs `UPDATE Data SET Status = 99` for the record's field rows. It does not remove them. When the current record is already at status 99, the handler asks "Ripristinare il documento ?" and calls `RipristinoRecord` (`0x060002f4`). The status assignment is detailed above. Deleted rows are excluded from the error list (`Status>0 AND Status<>99`), duplicate-value checks and shared-field writes (`STATUS <> 99`). `CambiaStatoBatch` (`0x060002df`) publishes `NDocDel` and `NRecDel` beside the unchanged `NDoc`/`NRec` totals. Separately, `EliminaRecord` runs a hard `DELETE` in another path, which was not traced to this button. This pass did not establish a deletion-specific permission gate. The handler works on the batch the reviewer has already locked. The reconstruction's `C-Global` customer branch remains unresolved. This trace was not run against the original UI.

**Standalone implementation (fixture policy).** In an active SQL/Jet review, choose **Delete document** below the scan and confirm the prompt. All of that document's field rows in the working Jet copy become status 99 in one transaction. Batch fields and page rows are unchanged. The document stays in the list as **Deleted**. Its fields are read-only, and First needing correction skips it. Completion treats it as reviewed, and PDF export skips it, so the remaining PDFs keep their position numbers. **Restore document** applies each document field's configured `DefaultStatus` (0 or 1) without revalidating or changing stored values. Pending missing references restore at status 1 and approved missing references restore at status 0. An unsupported default for an ordinary field rejects the restore before any Jet writes. Each request carries the document ID and its expected deleted state, so a stale or repeated request changes nothing. Deleting the last active document is refused. Merge, split and page regrouping are refused while any document is deleted. Pause or complete publishes the working copy as usual. `NDoc` stays the total, and `NDocDel` is written only when the schema has that column. Run `python -m datavalidation_app.test_delete_document_legacy`.

## Last edited

The hash-checked DataValidation 3.4.9.76 build (SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`) exposes the toolbar and menu handlers `0x06000317` and `0x0600031e` in retained REA form record `ev_7433488d5cd165e1b1c75f5fb2af378ccbb552da68dafd02425006eeb6e8a640`. The reconstructed handlers load the form's `IDUltimaImmagineCorretta` marker. The form assigns `RecordCorrente` to that marker in correction paths including `ForzaCampo` (`0x060002a7`) and `ConfermaCampo` (`0x060002a9`), and clears it during logout (`0x06000295`). These are static observations.

Optimo tracks a stable document ID after a successful correction in the current review session. Invalid confirmation and canceled lookup leave it alone. The command uses the normal draft-preserving navigation, and a reopened review starts without a target. The marker is held in memory.

## Standalone View menu

**View** exposes the existing Scan and Thumbnails tabs, the three saved fit choices, temporary zoom, and the reading ruler. The active tab drives the menu selection, including when a thumbnail opens a page in Scan. The fit selector and menu share the displayed mode. A temporary zoom leaves the fit choices unselected, and choosing a fit again returns to automatic sizing. A failed preference save restores the displayed fit. The ruler shares the toolbar checkbox state and uses the same keyboard and drawing handler.

The menu retains the selected document, TIFF frame, thumbnail order and unsaved field inputs when switching views. It mirrors the toolbar's image availability and zoom limits. The View menu is a standalone addition based on the existing actions and the recorded review workflow.

## Full review thumbnails and workflow menus — 18 December 2026

The standalone **Scan** tab now owns the form and image pane; its **Thumbnails** sibling occupies the whole review workspace. In the ordinary queue layout the queue is temporarily removed while Thumbnails is selected and restored with its divider position on return. The customer form keeps the same widgets, field variables, side and saved width. Switching views does not navigate, reload fields or publish data. Choosing a tile still opens that tile's page; drag order uses the existing working Jet path.

**File** exposes the existing open/resume/review, job picker, reopen, pause, complete, PDF export and TIFF import commands. **Tools** exposes preferences, the Windows OCR import option, rerun and batch correction history. The original Tk action controls remain unmounted as the shared callback/state source for menus and existing fixture callers. Menu posting and invocation refresh disabled states and the resume/review/error-completion captions. Field confirmation buttons, Return bindings, reviewer guards and PDF recovery handlers are unchanged. Error and import feedback remains outside the two views; empty notices occupy no row.

This is a standalone layout adaptation of Video 1's 26:00 thumbnail workspace and the [18 December toolbar/menu audit](DEMO-WORKFLOW.md#datavalidation-toolbar-audit-18-december-2026), not an additional vendor behavior claim. The local DataValidation SHA-256 was rechecked as `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`; indexed MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. Retained evidence `ev_2765eab74318a3bbd0367deaf7ddfd2f3047efb1a4e9fbe8f9f547444f2c469a` anchors confirmation/writes (`0x060002a9`, `0x060002dc`) and interruption (`0x060002e7`); the navigation evidence below remains applicable. No new REA extraction or original UI execution was performed for this layout change. See HANDOFF for disposable acceptance IDs and exact commands.

The checks include full-width geometry at 900×620, selected nonfirst TIFF frame, thumbnail selection/order, unchanged entry-variable identities and drafts, both customer form sides/divider restoration, menu eligibility, keyboard confirmation, pause failure/retry, and a PDF-published/SQL-status-failed retry through File while Thumbnails remains visible. Fixture publication, reopen and PDF verification remain separate from native vendor acceptance.

## First and last review documents

REA verified `Core/DataValidation.exe` 3.4.9.76, SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. Artifact evidence `ev_6caf7c709bafffb927209e5d9d3a84929aeab9f067ab7b2e40e02467e6b0872a` and complete selected-type evidence `ev_83ecbf4ec9451d4010ee94ed313081ceefcf4e84aab4d38cf20546189a0a0695` are retained in `.local/evidence/review-document-navigation-rea-2026-12-17.json`. To reproduce, run REA `inspect_managed_artifact` and `inspect_managed_members` on the hash-checked executable with `type_names` set to `ForService.frmMainDV` for member inspection, then export the evidence bundle locally. The offsets below are decimal IL offsets.

| Original action | Exact-build evidence |
|---|---|
| Go To → Prima / Ultima and the batch record toolbar | The menu setters `0x060003ef` / `0x060003f5` and toolbar setters `0x060003ad` / `0x060003af` each take their handler delegate at IL 1. `ToolStripMenuItemFirst_Click` (`0x0600030e`) sets `RecordCorrente` to 1 and calls `CaricaRecord` at IL 159. `ToolStripButtonEnd_Click` (`0x06000311`) reads `RecordTotali` at IL 147, assigns the rounded value at IL 159 and calls `CaricaRecord` at IL 179. Both restore the old record on cancellation and call `AggiornaPosizione` and `EvidenziaCampo`. `AggiornaPosizione` (`0x060002de`) sets last availability at IL 911–934 and first at IL 1793–1807. |
| Go To → Documento | `DocumentToolStripMenuItem_Click` (`0x0600031f`) opens a position dialog at IL 80 and loads the selected record at IL 793. `CaricaRecord` (`0x060002c8`) resolves `IDDoc` from the record number, including the query literal at IL 239. |
| First / last record within the current document | `GoToFirstRecordOfCurrentDocument` / `GoToLastRecordOfCurrentDocument` (`0x0600036e` / `0x0600036f`) query `RecNum` ordered within the current `IDDoc` at IL 1 / 36. `Form_KeyUp` (`0x060002ab`) reads the two action names at IL 18191 / 18116 and calls those methods at IL 16905 / 17459. The defaults are **Ctrl+Shift+F6 / Ctrl+Shift+F7** (`InitkeysDictionary`, `0x060002b1`, IL 971–992 / 883–904). `MappaturaTasti` (`0x060002b2`, IL 289–306, and `0x060002b4`, IL 185 and 357) allows per-application overrides. |
| Image and TIFF viewer | The default map assigns F6 / F7 to previous / next image (IL 227 / 553), Shift+F6 / Shift+F7 to previous / next page (IL 1215 / 759), and F5 / F8 to `PRIMAIMMAGINE` / `ULTIMAIMMAGINE` (IL 1567 / 1041). In `GdViewer_KeyDown` (`0x06000328`), the F5 / F8 comparisons at IL 1402 / 295 lead to `DisplayFirstPage` / `DisplayLastPage` at IL 632 / 1475 when the viewer has more than one page. |

The selected form's complete member evidence has no `ShortcutKeys` assignment. The only incoming references to the two batch endpoint handlers are the four Click delegate bindings above. The form and viewer key handlers have no references to those endpoint buttons or menu items. This establishes the shipped form's static bindings and default map. Decompiler control flow supports the record assignment and cancellation paths. Original UI behavior and deployed shortcut overrides remain unverified.

The 18 December compiled-method check ran `InitkeysDictionary` on a constructed original WinForms form in memory. The returned codes were **11117 / 11118** for first/last record within the current document and **116 / 119** for the viewer's F5/F8 actions. Run `scripts/Test-ReferenceNavigationKeys.ps1` in 32-bit Windows PowerShell with `-STA` to reproduce it. The per-application override path instantiates the parameter reader with `IDApplicazione` and calls `GetParameterByValue` at IL 357 in `0x060002b4`. The local SQL fixture had zero parameter rows, so no deployed override was available to verify.

The standalone review uses one review row per document group. **First doc** and **Last doc** select the endpoints of that ordered list, including after a split, and open the destination's first scan page through the existing document navigation path. That path preserves unsaved drafts and updates the document row, thumbnails and status strip. The endpoint controls are button actions. Each disables at its boundary, and both disable in an empty or single-document view.

**First frame** and **Last frame** are separate viewer actions. They use the physical frame numbers of the displayed TIFF among the frames assigned to the current document. They preserve the saved document and page order, and update the thumbnail selection and status strip. The scan viewer binds F5/F8 to those same actions while it has focus. Run `python -m datavalidation_app.test_tiff_frame_navigation_legacy` to exercise two multi-frame scans in a single document.

## Compact review toolbar

Document navigation, document-page navigation, fit, rotation and ruler actions sit in a wrapping toolbar above the form/scan workspace. Text labels distinguish document movement from page movement. Whole groups wrap at narrow widths. Boundary buttons are visible and disabled. Split remains a separate structural action below the scan.

The fit selector reuses the existing JSON preference save/apply path, preserving draft controls and other settings. A save failure restores the selector to the applied preference and leaves drafts intact. Rotation, saved rotation and ruler use their existing handlers; Enter confirmation and preview Up/Down bindings remain unchanged. No-image views disable fit, rotation, ruler and page navigation. The existing Document/Image/TIFF frame/Zoom strip updates through those same view actions.

The incoming handoff cited the 13:08 reference. The compact toolbar layout used the retained Video 1 frame at **13:00** (`4Service 1-780.jpg`), which shows the original grouped tools beside the review form. The exact-build trace for the later endpoint controls is above.

Final customer review **70719613** passed at 900x620 and 1120x720, including form scrolling/side change, toolbar boundaries, fit choices, ruler and rotation, drafts, live strip, pause/resume, and export. The window-targeted capture is ignored at `.local/evidence/review-toolbar-900x620.png`. A render assertion guards against a visually obscured toolbar. Multi-frame **64144471** retained Image 1/2 while advancing TIFF Page 1/2 to 2/2; grouped **16805629** advanced Image 1/3 to 2/3 while Page stayed 1/1 and completed PDF export/retry. All source 1001 fingerprints matched. One SQL-free toolbar test also checks geometry/no overlap, keyboard ruler input, draft navigation, and preference save failure; the complete SQL-free suite has 31 passing tests.


## Customer correspondence review screen

The customer review divider saves the form width in local review preferences when the operator releases it. The width follows the form when it moves to the opposite side of the scan. Narrow windows clamp the displayed width to keep room for both panes without overwriting the saved preference. The earlier original-build trace identifies `set_SplitterPosition` at IL 769 in `frmMain_FormClosing` (`0x060002ea`). The standalone implementation saves on divider release.

Recording 1 at 13:08 shows a long field form beside a scan. The standalone customer correspondence job uses a scrollable form beside a separate scan pane with the existing page navigation and fit controls. Keyboard focus brings fields into view, and changing documents returns the form to the top. The disposable job includes two synthetic TIFFs and 15 configured fields, including separate full and lookup barcodes, receipt date, document type, and customer code, name, contact, tax ID, and address. The two barcode values are entered from the scan. Required fields and valid options come from the SQL job definition. The confirmation actions write the working Jet copy, and Pause or Complete publishes it. The test covers the layout, document-specific drafts and saved values, pause/resume, and PDF export.

### Customer lookup barcode

In the standalone customer review, a lookup miss keeps the last confirmed barcode and all saved customer fields. Confirming an empty lookup barcode saves the blank barcode and keeps the nine mapped fields, including values corrected by the operator. A new accepted match writes its configured field mapping. The confirmed-clear behavior is covered by `python -m datavalidation_app.test_customer_lookup_legacy`.

On the original build, a field's `OnCheck` invokes the lookup on confirmation. The SQL Server form is `SQLSERVER~connection~table~column~mode`. `EXACT` uses equality, `LIKE` matches the prefix, and `LIKENOLIST` matches the prefix with `TOP 1`. Multiple rows open `frmScegliRisultato`. The application parameter `ALWAYSSHOWGRID` also opens it for one result. The verifier can save an accepted row per image through `SalvaFileTabella`. `PostProc` assignments using `GETTABLE(0,"Column")` read columns from that selected row.

**REA anchors.** Complete `ForService.frmMainDV` record `ev_746e0d62c1f3585c6d5a068255efe4a1d864a510086d975777a3d0b5a2d07ea3` covers DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `CercaValoreSuDB` (`0x0600027e`) loads `EXACT`, `LIKE` and `LIKENOLIST` at IL 575, 706 and 1096. `VerificaValoreCampoCorrente` (`0x06000282`) clears `dsRisultatiRicerche.Tables` at IL 363–373, reads `OnCheck` at 2532 and calls the lookup at 3425. It reads `ALWAYSSHOWGRID` from `sParametriAggiuntivi` at IL 2885–2895 and reaches `frmScegliRisultato.ShowDialog` at 3176–3181. The result-file save is at 4354, `PostProc` at 5740, and the no-match error string at 6660. `ValoreCalcolato` (`0x060002f9`) loads `GETTABLE` at IL 13307. Raw REA export is under ignored `.local/evidence/customer-lookup-no-match-d917625.rea.json`.

**Compiled-method probe.** On the marked synthetic fixture, `EXACT` returned one row for a known value and zero for an unknown value. `LIKE` returned two rows for a shared prefix. `LIKENOLIST` returned one row for that prefix and zero for an unknown prefix. Passing `=` or `ALWAYSSHOWGRID` in the SQL Server rule's fifth slot left the query text empty. Setting `ALWAYSSHOWGRID` as the application parameter alongside `EXACT` displayed the original one-result chooser, which the probe canceled. With a previously populated result table and mapped customer control, an ordinary `EXACT` miss returned false with `Valore non trovato in tabella`, cleared the temporary result table, and preserved the mapped control's prior value. The probe used in-memory form state and the synthetic lookup table. It did not run a full vendor review or test how explicitly clearing and committing a barcode affects persisted fields. Full local SQL and source batch `1001` fingerprints matched before and after.

Run the probe from the repository root after creating a disposable customer review fixture to seed the table.

```powershell
& "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -STA -ExecutionPolicy RemoteSigned -File .\scripts\Test-ReferenceCustomerLookup.ps1
```

**Fixture-only.** The customer job configures `LOOKUP_BARCODE` with `OnCheck` `SQLSERVER~~dbo.ReaStandaloneCustomerLookup~LookupBarcode~=` (exact match) and a nine-assignment `GETTABLE` `PostProc` for customer code, name, contact, tax ID, street, city, province, postal code and internal ID. The synthetic table has one match for `00123456789` (the first scan), two matches for `00555000111`, and none for other values. The adapter accepts only this exact rule and mapping and never evaluates supplied hook text. **Find customer** runs a parameterized exact query. One row fills and confirms the barcode and all nine mapped fields in one Jet transaction. Several rows open the chooser. The selected row is requeried and compared column by column, so a removed or changed row is rejected before anything is written. Zero matches, cancellation and stale choices leave entered values and the working copy unchanged. Unsaved drafts in unmapped fields survive a successful fill. Values persist through pause/resume like other confirmed fields. The original's per-image result table (`SalvaFileTabella`) is not reproduced. Run `python -m datavalidation_app.test_customer_lookup_legacy`.

## Manual job and batch picker

The **Apri Batch** picker supports switching fixture reviewers and choosing one active review profile. The selected profile scopes batch visibility and is checked again on open, including area, site, assignment, and own-batch access. **Scelta automatica** refreshes the selected job and process, then chooses the lowest priority number and batch ID among eligible ready and interrupted rows. A concurrent change during open uses the existing row-version rejection path. The original static REA record below anchors `CercaBatchDaLavorare` at IL 1268 and 1764, where the query orders by `PRIORITY, IDBATCH`. The standalone picker uses its existing eligibility checks.

At 14:22 in recording 1 the **Apri Batch** screen shows jobs on the left, batch metadata on the right, and separate refresh and open controls. Standalone DataValidation follows that manual selection flow in an Optimo-styled window. The picker lists jobs and processes with available work. The batch grid displays the stored ID, name, status, priority, document/record/image counts, reviewer, assignee, and insertion time. The configured interruption state displays **Resume batch**, including when it uses a job-specific SQL status name.

Retained DataValidation REA record `ev_2765eab74318a3bbd0367deaf7ddfd2f3047efb1a4e9fbe8f9f547444f2c469a` covers SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `CercaBatchDaLavorare` (`0x060002e0`) references the configured start and interrupted statuses at IL 1557 and 1478, the assignment predicate at IL 1464, and the destination line at IL 1652. The fixture implementation applies its active reviewer and profile permissions, assignment and site/line rules, the read-only source protection, and unlocked start/interrupted status checks. The existing review acquisition rechecks eligibility and the displayed row version before acquiring the batch. Acceptance runs with `python -m datavalidation_app.test_batch_picker_legacy`.

## Delivery-note job and configured error exit

The synthetic delivery-note job combines seven fields, five required fields, two lists, shared batch values, and two documents with one and two pages. **Find and fill** uses the fixture lookup to save the selected reference and box code together. **Mark lookup error** applies to this job's reference field when the typed four-digit value has no lookup match. It records the entered value with Jet status `-1`. A successful lookup replaces the marked value and confirms the reference. Pause publishes the current review to the configured interruption status. Completion requires all other required fields to be reviewed and publishes to `Process.EndErr` when a marked reference remains or `Process.EndCor` when the review is clean. The standalone error destination is terminal for this review and does not offer PDF export.

The supplied DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6` match retained REA record `ev_2765eab74318a3bbd0367deaf7ddfd2f3047efb1a4e9fbe8f9f547444f2c469a`. `CaricaStati` (`0x0600028c`) reads `EndErr` at IL 543 and stores `StatusEndErr` at 558. `CiSonoRecordForzati` (`0x06000301`) queries Jet for `STATUS = -1` at IL 8/13. The ordinary close overload (`0x060002b8`) checks for those rows at IL 2 and invokes copy-back at IL 9. Following the switch table from the checked method bytes, a zero copy-back result and false close flag reach IL 367, then load `StatusEndErr` at IL 291 and call `ChiudiBatch` at 296 when a forced row is present. Without such a row that path reads `StatusEndCor` at IL 228 and closes at 233. Video 3 around 18:00–21:00 shows the two configured outcome fields. The original trace is static. Reproduce the standalone job and lookup-error control with `python -m datavalidation_app.test_demo_review_legacy`.

## Saved review-field font size

Review preferences now include a local `field_font_size` with choices 10/12/14/16/18 points and default 12. Existing files without the key preserve fit/thumbnail/ruler options and use the default. Invalid values fall back independently. Apply uses the existing staged JSON save; Cancel leaves the file and active controls unchanged. Labels, entries and comboboxes in the verification editor receive the font directly, including dynamically recreated multi-field editors. It does not rebuild editors or write fields merely to resize them. Other already-open windows retain their current preference; fresh windows/app launches load the saved value.

Retained exact-build settings record `ev_b7186763a76707a9ed63712049cadcd696fbe9846b2b4b3ee39085eb3d8ae2` covers DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `MySettings.DataEntryFont` is at `0x06000089`/`0x0600008a`; the hash was rechecked. This implements only font size in standalone preferences, not the complete vendor font serialization/family/weight or window-layout behavior. No vendor runtime was executed.

Five preference unit tests cover actual Apply/Cancel dialogs, drafts, migration, invalid types, fresh-process settings loading and a new app window. `test_review_preferences_legacy` passed **74157138**: single-line notes and shared drafts survived resizing; working/published values and TIFF bytes were preserved; a new review window loaded 18 points on entries/dropdowns. Both document reviews completed and exported, PDF embedded RGB pixels/page mapping matched the scans, and changing the font then repeating export retained PDF hashes. Source 1001 matched. Ignored result: `.local/evidence/field-font-preferences.json`.


## Job-configured dependent dropdown

Exact-build REA record `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046` is documented with its executable identity under [Configured dropdown and batch date](#configured-dropdown-and-batch-date).

Standalone `new-dependent-list` configures **Document subtype** in the job's `Fields.List` as `DEPENDENT~PARENT_FIELD~Parent value|Choice 1|Choice 2~Other parent|Choice 3`. The fixture supports one required document-level child and an earlier required literal document list as its parent. Each parent value must have a group of literal child choices. The original loader calls `SostituisciValoriCampiInSQL` at IL 4 and 71 in `CaricaItemsCampoCombo` (`0x0600032c`). The standalone list uses the explicit groups in job metadata. It does not execute job SQL.

Selecting a parent choice refreshes the current document's child dropdown while keeping the change as a draft. The Jet bridge validates the child against the confirmed parent. If a confirmed parent change makes the stored child invalid, both the parent save and child reset commit in one Jet transaction. Pause or complete publishes the pair. Reopening reconstructs the choices from job definitions and the saved parent.

## Optional configured fields

Standalone DataValidation respects `FRequired` on supported list, date, text and number definitions. An optional blank can remain unconfirmed at completion. Entered values use the same field validation as required values. Confirming a blank clears a saved optional value in the working Jet copy. The primary reference and explicit missing-reference approval retain their existing rules. The fixture requires confirmation for any stored nonblank pending field. This behavior is verified by `test_optional_fields_legacy` on the standalone SQL/Jet path.

## Scan preview rotation

In the hash-checked DataValidation build (SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`), the right, 180° and left controls in `ForService.frmImageBrowser` (`0x060000fd`, `0x060000fe`, `0x060000ff`) reach `RotateImage`. See complete REA record `ev_5105b82eeed1537cbe4a12d9765cbe7bfd96d025a81cea0afcbf62c4fea58b5f`. In `ForService.frmMainDV`, `RotateImage` (`0x06000305`) reaches annotation rotation at IL 1183 and viewer rotation at IL 3725. `InizializzaLavorazione` (`0x0600029a`, IL 1586) reads the `SAVEROTATIONINDV` literal, and the captured build includes TIFF/PDF write paths. See record `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046`.

The prototype implements preview rotation and reset per physical TIFF frame in the open review window. OCR boxes are transformed from original pixel coordinates, and the reading ruler follows the new image bounds.

### Saved frame rotation

Fresh selected-type REA record `ev_5441224590212bb1493b2cee9fc2323a052dd77c53ecd590f478532e87703362` reverified the DataValidation SHA-256 and MVID above. `RotateImage` (`0x06000305`) reaches `RotateMultitiffPage` at IL 2860 and viewer `Rotate` at IL 3725. `RotateMultitiffPage` (`0x06000307`) calls `Rotate` at IL 208 and `TiffSaveMultiPageToFile` at IL 271. These are static findings from the indexed vendor build.

The standalone app keeps the scan bytes intact and stores clockwise quarter turns in `StandaloneScanRotation` in the working Jet copy. The key is the physical scan ID and zero-based frame index, so the stored rotation follows a reordered or regrouped page. **Save page rotation** requires an active fixture batch. Pause and completion publish the Jet row. Monitor's published preview and the PDF exporter use the published angle, and PDF rendering swaps the DPI axes for quarter turns. Reset and save clears the stored angle.

## Reading ruler

The supplied DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` was verified before and after a complete REA inspection of `ForService.frmImageBrowser`. MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, record `ev_5105b82eeed1537cbe4a12d9765cbe7bfd96d025a81cea0afcbf62c4fea58b5f`. The ruler toggle calls `AbilitazioneRighello` (`0x06000103`), which can add or remove the guide. The add path (`0x06000105`, IL 103) calls GdPicture's rectangle highlighter method. In the same build, `frmMainDV.SpostaRighello` (`0x060002aa`, IL 1109, record `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046`) repositions the ruler. The options trace below shows height and color controls in `ButtonOk_Click`.

The prototype uses a movable canvas overlay on TIFF previews. It remembers the chosen color and height in screen pixels between windows. The toggle starts off in a new window. The overlay is drawn independently of the TIFF and does not enter exports.

## Review preferences

Recording 1 at 39:20 shows image zoom and thumbnail layout settings. The supplied DataValidation build was hash-checked before and after a complete REA inspection of `ForService.frmOptions` and `ForService.My.MySettings` (SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, record `ev_c3d0ba5f7822081545c5cf3ae86f179ade1551b5e4fa58ed22ee0d0eb18e8763`). `InitializeComponent` (`0x060004e7`, IL 9413 and 9421) contains the image-width and image-height options. `ButtonOk_Click` (`0x0600052b`) reads the column and zoom controls. Settings expose `ThumbsCol` (`0x06000093`/ `0x06000094`) and `ImageFit` (`0x0600009f`/ `0x060000a0`). `AutoSaveSettings` (`0x06000078`, IL 98) calls `Save`.

The standalone implementation saves image fit and one to three thumbnail columns in ignored `.local/review-preferences.json`. Fit page and three columns are the defaults. Selecting a located OCR candidate scrolls the scaled preview to its highlight. These choices affect the review display. TIFFs and PDF page order remain independent of the display settings.

## Configured dropdown and batch date

Recording 1 at 13:00 and 16:00 shows a date and document type list. In the indexed DataValidation build, REA record `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046` binds the following to SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`.

- `CreaCampo` (`0x060002bd`) reads `List` at IL 3231. The reconstruction shows the literal list split on `~`. `VerificaData` (`0x06000319`) calls `TryParseExact` at IL 293 using the field format. `ScriviCampoSuDb` (`0x060002dc`, IL 315/416) reads `BatchField` and `DocField` before selecting a write path.
- The isolated `new-fields` profile uses those metadata concepts with synthetic choices and a `DD/MM/YYYY` date. The bridge supports required literal document lists and required batch dates using `DD/MM/YYYY` or `YYYY-MM-DD`. A document field has a Jet row per document. The standalone fixture stores the shared date once in Jet at `RecNum=0, IDDoc=0` and presents it for every document. Pause and completion publish the shared date with the document fields.

## Document dates and shared dropdowns

Fresh complete selected-type REA record `ev_5fba76a591346029978d2717ae6ebb00ec8bd7b388059b355a132da489d9aa46` rechecks `ForService.frmMainDV` in DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `CreaCampo` (`0x060002bd`) references `List` at IL 3231; `VerificaData` (`0x06000319`) calls `TryParseExact` at IL 293; `ScriviCampoSuDb` (`0x060002dc`) reads `BatchField`/`DocField` at IL 315/416. The executable hash matched before/after static inspection. Raw evidence stays under ignored `.local/evidence/field-scopes-rea-2026-12-09.json`. This trace identifies configurable type/scope concepts, not a new original-app runtime acceptance.

The replacement now accepts a required literal list or supported date format with exactly one of document/batch scope selected. Previously it restricted lists to documents and dates to batches. Existing format, maximum-length, literal-choice and script restrictions remain. The `new-field-scopes` profile adds required per-document `DOCUMENT_DATE` (`YYYY-MM-DD`) and shared `BATCH_CATEGORY` (Standard/Urgent) to `new-fields`. Document dates use separate Jet document rows; the shared dropdown uses the existing single `RecNum=0, IDDoc=0` batch row. UI labels identify shared fields. Confirmation, working/published separation, pause/reopen, completion and Monitor inspection reuse the existing paths. Optional fields, arbitrary text/numeric types, generic scripts and wider date-format support remain outside this slice.

## Required text with a configured maximum length

Complete selected-type REA record `ev_eb64c1528d0fab703ca35a9c3b448ebaf10e68f6ab3800adad9c1c2d53d398a1` binds `ForService.frmMainDV` to DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `CreaCampo` (`0x060002bd`) reads `MaxLength` at IL 7648 and calls `set_MaxLength` at IL 7663. At IL 5509 it also reads `Uppercase`. `VerificaValoreCampoCorrente` (`0x06000282`) reads `FRequired` at IL 3651, loads the required-field message at IL 2187, and references `FixedLength` at IL 6214, 6800, 6947 and 7092. `ScriviCampoSuDb` (`0x060002dc`) reads `BatchField` and `DocField` at IL 315 and 416. The target hash matched before and after static inspection. Run `python scripts/Trace-RequiredText.py` to reproduce the trace. The reconstructed `CreaCampo` shows the configured maximum assigned to the text box. These are static findings.

The standalone bridge supports required `CharType=S` text with exactly one scope and a configured maximum of 1 to 255 UTF-16 code units. Confirmation rejects blank, whitespace-only, multiline, control-character and over-limit values before a Jet write. It saves valid text in its original case. This required text path accepts definitions with empty pictures and lists, no length or case transformation, and the existing additional-field restrictions on sources and scripts. The synthetic `new-text-fields` fixture sets 24 for document notes and 16 for shared batch notes. These limits and the one-line input rule are standalone fixture choices.

## Required document numbers with configured decimals

The static `ForService.frmMainDV` trace in record `ev_eb64c1528d0fab703ca35a9c3b448ebaf10e68f6ab3800adad9c1c2d53d398a1` applies to DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `TextBox_KeyPress` (`0x060002a4`) loads `DecimalSeparator` at IL 3922 and 3966 and `Decimals` at IL 4074. `VerificaValoreCampoCorrente` (`0x06000282`) loads `N` at IL 3830 and includes calls to `IsNumeric` at IL 3029 and `ToDouble` at IL 6229. Reproduce the anchors with `python scripts/Trace-RequiredText.py --numeric`.

The isolated bridge supports a required `CharType=N` document field with a configurable maximum length and optional fractional digits. Zero precision accepts whole numbers. Positive precision allows a comma or period separator as configured. This slice accepts unsigned ASCII digits, requires digits on both sides of any decimal separator, and checks the full length including that separator. Its validation preserves the original accepted spelling in Jet, including leading or trailing zeroes. The synthetic job uses eight characters and up to two decimals with a comma. This is the standalone confirmation rule. Original runtime rounding, numeric masks, grouping, signs and normalization still need separate evidence.

A read-only survey of the 132 packaged application exports counted 285 numeric definitions. All recorded zero decimal places and a blank separator. Of 17 required document-scoped numbers and 72 required batch-scoped numbers, all had a source marker, and 16 and 68 respectively had a nonblank validation hook or script field. These are counts of supplied definitions. A redacted job and its expected accepted and rejected values would establish which source and validation behavior to cover next.

### Fixed-length and zero-padded numbers

Two redacted export rows establish the configurations. Export SHA-256 `9bab331ded52c2df153bb6846c88485aa8498101b2646691713d65ba897c059d`, field-array row 18 (one-based), sets required document scope, `CharType=N`, `Source=M`, `MaxLength=9`, `FixedLength=9`, and zero decimals. Its validation hooks are empty. Export SHA-256 `a60ae86d534feaa57d53b5f14ebde8b94cf924a2944b80ab8b75ae05d98a9ce7`, row 2, sets required shared batch scope, the same type and source marker, both lengths to three and zero decimals. Its preprocess hook is the same-field assignment `FIELD=PADL(FIELD,3,0)` with the field name redacted. Its postprocess hook calls `SETRIGHT`.

Fresh complete REA record `ev_5441224590212bb1493b2cee9fc2323a052dd77c53ecd590f478532e87703362` matches the DataValidation SHA-256 and MVID above. `VerificaValoreCampoCorrente` (`0x06000282`) references `PreProc` at IL 231, `PostProc` at IL 5740, `Source` at IL 6067, and `FixedLength` at IL 6214. `ValoreCalcolato` (`0x060002f9`) recognizes `PADL` at IL 15548 and calls `PadLeft` at IL 15917. `ElaboraScript` (`0x06000287`) references `SETRIGHT` at IL 8352. These are static observations. The export rows do not contain native accepted and rejected input captures.

The `new-numeric-codes` fixture demonstrates both numeric configurations. An operator can confirm `000000123` as a document number. Eight digits fail the fixed-length check. The shared field accepts one to three ASCII digits and stores `7` as `007`. Blank, negative, decimal and over-width entries fail before Jet writes. The prototype recognizes the exact same-field zero-padding expression for this path and implements it with string padding. Inspect job shows the configured fixed length, manual source marker and preprocessing flag.

### SETRIGHT numeric postprocessing

Field row 2 in export `a60ae86d534feaa57d53b5f14ebde8b94cf924a2944b80ab8b75ae05d98a9ce7` targets its own shared number. Field row 7 in export `b5d1c4786b448d28e7eb9439690043b2f476f409bc28e85793795a94126d6ecc` lists four other targets in the order of field-array rows 9, 10, 11 and 12. The order and scopes come from the export. The supplied database copies had identical hashes and an empty `Data` table. No matching before/after pair surfaced in the supplied logs or retained demo material.

The exact-build REA record above places `SETRIGHT` at IL 8352 of `ElaboraScript` (`0x06000287`). The target control text is read at IL 5439 immediately before the call to `ScriviCampoSuDb` (`0x060002dc`) at IL 5451. A compiled-method probe provided synthetic before/after data keyed to this build. It ran the literal commands `SETRIGHT(BATCH_NUMBER)~SETRIGHT(DOCUMENT_NUMBER)` against a disposable Jet copy, then reopened it. The command kept the existing target text and set the target control's confirmed color.

| Synthetic Jet row | Before | After |
| --- | --- | --- |
| Shared batch number, record 0 and document 0 | `111`, pending (1) | `007`, pending (1) |
| Current document number, record 2 and document 2 | `000000222`, pending (1) | `000000333`, confirmed (0) |

The standalone `new-setright` profile accepts tilde-separated literal targets that resolve uniquely to enabled, visible, fixed-length whole-number fields. It validates the supplied target text before saving, and commits the primary confirmation and target writes in one Jet transaction. A separately targeted shared row retains its current status. Ordinary confirmation of the shared field itself marks it confirmed and applies its existing padding. General vendor scripts and native UI acceptance remain open.

### Compact dates and year-only fields

The supplied export definitions include eight required shared `DDMMYY` fields and two required document `YYYY` fields with `Source=M` and empty validation hooks. Another 18 required shared `DDMMYY` fields have hooks. In the same exact-build REA record, `VerificaData` (`0x06000319`) loads `it-IT` at IL 229 and calls `TryParseExact` at IL 293. The standalone `new-compact-dates` profile uses that culture for the six-digit date and preserves the entered date and year as text. `290224` and `2024` are accepted. `290223`, `310424`, and year `0000` are rejected. Existing slash and ISO date masks retain their validation.

## Multi-page TIFF review

Video 1 at 26:00 shows pages grouped under a document. REA evidence `ev_2765eab74318a3bbd0367deaf7ddfd2f3047efb1a4e9fbe8f9f547444f2c469a` for DataValidation SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, anchors the original TIFF page controls. The previous and next handlers (`0x0600036b`, `0x0600036c`) call `GoToPreviousPage` (`0x0600035d`) and `GoToNextPage` (`0x0600035e`) at IL 2. Standalone DataValidation uses separate page controls for frames in a single TIFF and leaves document selection and field drafts in place.

The same REA record covers the thumbnail grid. `CreaMiniature` (`0x06000343`) calls `CreaMiniatura` at IL 154. `Miniatura_Click` (`0x06000342`) reaches `NomeImmagine` and `ApriImmagine` at IL 723 and 733, and `DisplayFromFile` at IL 3125. The standalone Thumbnails tab creates tiles from the frames of each document's TIFF. Clicking a tile opens its document and frame, and draft changes stay in memory until confirmation or the end of the review session.

`PopolaListaThumbnails` (`0x06000350`) selects distinct Jet `RecNum, IDDoc, ImageName` at IL 678 and 944, ordering by `RecNum`. It reads `IDDoc` and `RecNum` separately for document and page captions at IL 4314 and 4360. The standalone grouped fixture follows that relationship by grouping ordered scan records by `IDDoc`. It reserves `IDField=0` and `FieldName=PAGE` for supplemental scans, with the real field rows on the existing primary record. This fixture convention gives the document a single set of editable fields. The PDF exporter reads the same ordered scans and records all source hashes when a document has multiple files.

The same REA record traces thumbnail drag and drop through `Miniatura_MouseDown` (`0x06000345`), `Miniatura_DragEnter` (`0x06000346`), and `Miniatura_DragDrop` (`0x06000347`). The drop handler stages a record using `RecNum=-1` at IL 2103, shifts record numbers at IL 2512 and rewrites `RecNum` and `IDDoc` at IL 2672–2698. The standalone app supports reordering within one document. It stores the selected order in a separate table in the working Jet copy and publishes it with the confirmed fields. The PDF export log records the published order and the status update validates it.

The original drop handler also reads document field values and statuses at IL 1468 and includes a field update at IL 1868. In the standalone fixture, moving a page between documents publishes a batch-wide list of document memberships and page order. It uses scan record and TIFF-frame identities, keeps document field rows stable, and requires every source page to appear exactly once. A cross-document drop inserts before the target and keeps at least one page in each document. The PDF export log carries the grouping used for each output.

The thumbnail handler `Miniatura_Click` (`0x06000342`) calls `CreaNewDoc` (`0x0600033c`) at IL 2345. The split method loads `UPDATE Data SET IDDOC = IDDOC + 1 where recnum >=` at IL 319 (`0x7000ebd9`). The standalone split creates a boundary before the selected page. It inserts new pending field rows and updates page grouping in one Jet transaction. Stable document IDs preserve the source fields and drafts even when the displayed positions of later documents shift.

## Identity and evidence

- Version 3.4.9.76; x86, 32-bit required, CIL, .NET Framework 4.0.
- SHA-256: `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`.
- MVID: `d74808a9-03f2-4e3f-b101-c198aff91fa6`.
- Artifact record: `ev_4230238b1b53e3ca78100821f42a37eeebfd09762714d5156fc28b0f8f2ca0f7`.
- Complete members: `ev_f7328bfacc3b9e86a150dd78b7a1093016a7d5ee3c0ed7ad250fd68bfbee5dd2`.
- REA inventories 100 types, 1,631 methods, 27,052 direct static call sites, and 1,934 user-string literals. Parser coverage is complete and unresolved definition rows are empty. Runtime behavior and indirect calls remain separate questions.
- C# reconstruction exported locally under `.local/decompiled/DataValidation`; 79 `.cs` files were present at inspection. No reconstructed project was compiled. Flattened switch control flow and `ConfusedByAttribute` remain in the recovered artifacts; readable names do not imply unobfuscated method bodies.

## Activation path

`MyApplication.Main` (`0x06000006`) enters the VB Windows Forms application framework. `OnCreateMainForm` creates `frmMainDV`. During `frmMain_Load` (`0x060002be`), the program initializes the configured database connection, calls `SerialLeggiDalRegistro` (`0x06000275`), and loads the customer name.

Despite its name, `SerialLeggiDalRegistro` contains SQL that reads the `Clients` table for the current machine and retrieves `Serial`; it is not evidence of a Windows Registry implementation. `SerialScriviSuRegistro` (`0x06000274`) also contains SQL insert paths for Clients.

The login form's `FrmLogin_Shown` (`0x06000249`) and server-selection handler call `ForService.Utility.VerifyKey(customer, serial)`. The activation dialog's OK handler (`0x060001ea`) calls the same method and, on its accepted branch, persists the entered activation string through `SerialScriviSuRegistro`.

`Utility.dll` version 1.0.1.3 exposes `VerifyKey` (`0x06000019`) returning **Int64**, not Boolean. It calls `GenerateKey`, then `VerificaScadenza`. Decompiled logic derives the expected identity using processor ID, machine name, and customer name, and validates an encoded expiry date. Invalid/expired input returns `-1`; a valid future expiry returns days remaining. The dialog accepts a positive result. This interpretation is supported by REA CIL and local decompiler output; no private activation values or embedded key material are published here.

Relevant Utility evidence:

- SHA-256: `c067099afba5890a673c25b168db8517e645410c7fe7dccea4b223cb73ed25db`.
- Static members: `ev_88535655ce3381ab7862e8978596153722ac8a2aaad673f460fe51bac87ce228`.

## Isolated licensing candidate

`scripts/create_license_probe.py` creates `.local/candidates/license-probe/Utility.dll` from that exact input hash and REA method-byte identity. It replaces only the VerifyKey CIL body, returning `36500` as Int64. Original executables and DLLs stay unchanged. The candidate's SHA-256 is `dd0e2d6caa01ba137652cb01fd2e70d9592408c1646df23e93bab8c232adc653`.

Separate Windows PowerShell processes invoked the original and candidate method with empty, invalid, and null activation strings. All three original results were `-1`; all three candidate results were `36500` with return type `System.Int64`. REA reinspection found that VerifyKey was the only method with a changed IL digest; all other method-body digests and MVID were unchanged. Candidate Evidence ID: `ev_6486d7644358c558101b4b991b9b72634c7f7e8f63755d70426c097b8b0380f1`.

The first experimental candidate ended with padding after `ret` and the .NET Framework JIT rejected it as an invalid program. The corrected generator places padding before the final `ret`; the above runtime results refer to the corrected candidate. No failed candidate was installed into Core.

The subsequent fixture comparison also verifies application startup past the observed activation gate: the original shows frmLicenseDialog, while the candidate shows enabled user/password login controls without that activation dialog. See FIXTURE.md and fixture-startup-results.json. This does **not** establish removal of every licensing check or complete application acceptance: user authentication and GdPicture/component licensing are independent paths.

## Startup smoke result

The unpatched executable was launched from `.local/runtime/smoke` with copied configs whose database connection strings were blank and service URL was loopback. It rendered the Data Validation shell, then displayed:

> The ConnectionString property has not been initialized.

The supplied screenshot's stack identifies `SqlDataAdapter.Fill` -> `frmMainDV.SerialLeggiDalRegistro` -> `frmMainDV.frmMain_Load`. This corroborates the database dependency before login. The test process was closed. No user login, activation submission, or batch operation was performed. This config is deliberately unconfigured, not a database emulator or network sandbox.

## Workflow map and next acceptance slice

| Workflow | Code anchors | Current evidence |
|---|---|---|
| Choose/open a batch | `frmScegliBatch`, `ApriBatch` (`0x060002d6`), `ApriDBBatch` (`0x060002d0`) | One synthetic batch opened and reopened natively; two-document resume remains pending |
| Validate a field | `ConfermaCampo` (`0x060002a9`), `VerificaValoreCampoCorrente` (`0x06000282`), `EseguiSQLsuDB` (`0x0600027f`) | Native script-free round trip passed. The compiled field verifier also confirmed the scoped `SCRIPTSQL … EXISTS` rejection rule on the scripted fixture |
| Record/image navigation | Previous/next handlers (`0x0600030f`, `0x06000310`), `GoToPreviousImage` (`0x0600035a`), `GoToNextImage` (`0x0600035b`) | Exact-build REA call/field paths plus a prepared two-document fixture; native navigation not yet exercised |
| Interrupt/finish a batch | Pause handler (`0x060002e7`), `ChiudiBatch` (`0x060002d8`), `CopiaFiledatiSuServerEChiudiBatch` (`0x060002b9`) | One native DONE save/close passed. REA ties Pause to `StatusEndInt`/PAUSED; native interrupt/resume is pending |
| Repository integration | `Alfresco.AlfrescoWebService` and generated SOAP types | Client code/config only; endpoint not contacted |

The single-document native round trip has passed. An opt-in two-document fixture is now prepared for navigation and interrupt/resume acceptance; see the newest handoff. The packaged Jet templates alone do not supply the complete vendor database.

## Scripted field checks

REA record `ev_2765eab74318a3bbd0367deaf7ddfd2f3047efb1a4e9fbe8f9f547444f2c469a` binds the field method tokens to the hash and MVID above. The full field verifier reads `PreProc`, `OnCheck`, and `PostProc`. It can call the built-in command interpreter, `ElaboraScript` (`0x06000287`), and the compiled assembly runner, `RunScriptNet` (`0x06000259`). The SQL branch recognizes `SCRIPTSQL`, invokes `EseguiSQLsuDB`, and checks the `EXISTS` suffix.

For the tested `REFERENCE` configuration, the original compiled `SCRIPTSQL … EXISTS` path **rejects a matching row**. On an undisplayed form, `Test-LegacyScriptRule.ps1` demonstrated that the original executable rejected blocked `0000` and accepted `1234` and `5678`. The probe used read-only SQL and supplied its loopback connection in memory. The standalone adapter recognizes this fixed rule and binds the value as a SQL parameter. Both this rule and its data are synthetic.

The same REA record shows both `PreProc` and `PostProc` calling `ElaboraScript` from `VerificaValoreCampoCorrente`. In the tested message hooks, `PreProc` ran before the field format and SQL lookup checks. Its operator message remained visible on rejection. `PostProc` ran on acceptance and replaced that message. The original uppercased the message and matched the tested `REFERENCE="ABCD"` condition case-insensitively. The replacement supports this bounded message grammar. A field-assignment probe on an undisplayed form stalled, so transformation and general interpreter parity remain unverified.

`FourService.Script.dll` 1.4.0.3 has SHA-256 `39044f37b74457e2b571863de8e170f9a0437c36f6d1f8a6d2a586b0acbab92d`, MVID `2404d80b-17f8-4330-a4fc-3d5c9aad3c76`, and REA record `ev_c806fb194bf51eded083ce16558ad98b773c2bdbcf995c35ac00482bde4c11e4`. Its `InsertFieldsScripts` (`0x0600002a`) reads `PreProc` and `CompiledScript`, and `Compila` (`0x06000033`) compiles source. The supplied engine 1.0.6327.16398 is identified in `ev_23b5dc7b9992633fb3b24f02fe7cf9e61c702eb1a7149836a8ceafcd13725e82`. The executable references 1.0.6327.16335. The original compiled C#/VB script path has no runtime acceptance in this check.
## Paginazione

The supplied DataValidation **3.4.9.76**, SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`, is bound to REA record `ev_9fca690c4adb92a776e06947574a4adac2aa0f945d4ecd8410ac930c801cd536`. `ForService.frmMainDV.ToolStripPaginazione_Click` (`0x06000362`) selects the batch's working MDB or 4DB, closes the active connection, opens the editor modally, then reopens the connection and reloads the image, record and error tables.

Impaginatore **2.0.16.2**, SHA-256 `afdbacd03f28584767a8fb555c3ebcba2d5cc1ee2a84e1fb28b84ecaebddfc7d`, MVID `e1fcdab4-b9f4-48c3-9419-a348e6d7bcb7`, has retained FormMain evidence `ev_6e78d4d2d26a51b601e30c2d70e57593a8b957bdb97ff1596169a749466d4197` and Data/DragDropHandler evidence `ev_a4b4a3635d47d5d6452430e13e0532bec59233a7d4fa41270df3cde9cad814c9`. Document reorder (`0x06000052`/`0x06000053`, IL 19) updates mirrored group order. Page reorder (`0x06000054`/`0x06000055`, IL 20) and drops (`0x06000058`/`0x0600005a`, IL 14) update order or group assignment. `HandleSave` (`0x0600006e`, IL 86/218) reads page group ownership and calls `Data.SaveToMDB_ADODB` (`0x0600001e`). The reconstruction shows the Jet writer backing up the MDB, rebuilding rows in a temporary copy in page order with sequential record and group numbers, and copying the result over the working MDB. This trace is static.

In Optimo, **Tools → Organize pages…** stages document moves, page reorder and moves between existing documents. **Save order** writes the layout to the working copy using the existing Jet grouping transaction. Optimo retains stable document IDs for fields and drafts. **Cancel** discards the staged layout. The editor requires active review, and every document must keep a page. Pause or complete publishes the order that the PDF exporter reads.
