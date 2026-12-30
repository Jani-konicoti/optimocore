# Core executable investigation

REA investigation of the supplied **Monitor.exe** and **DataValidation.exe**, with resumable handoffs for three coworkers using their own accounts.

The investigation recovered managed member inventories and local C# reconstructions for both executables and traced DataValidation activation into Utility.dll. Monitor listing/filtering, reversible priority changes and audit exports have recorded test acceptance. DataValidation now passes one synthetic document round trip: image loading, invalid/valid field confirmation, save/close, native reopen and matching Monitor state. The document test uses a separate local database fork and the recorded isolated activation probe, not a vendor-issued license. See the latest handoff for exact scope and remaining work.

| Target | Assembly version | Architecture | Framework | Methods inventoried |
|---|---|---|---|---:|
| Monitor.exe | 3.4.9.73 | x86, 32-bit required | .NET Framework 4.0 | 2,604 |
| DataValidation.exe | 3.4.9.76 | x86, 32-bit required | .NET Framework 4.0 | 1,631 |
| Utility.dll | 1.0.1.3 | IL-only library | See evidence index | 41 |

Start with [the handoff](docs/HANDOFF.md), [the local fixture](docs/FIXTURE.md), [Monitor findings](docs/MONITOR.md), [DataValidation findings](docs/DATAVALIDATION.md), [dependencies](docs/DEPENDENCIES.md), and the [evidence index](docs/evidence-index.json).

## Standalone DataValidation for Windows

Launch the Italian reference layout on the synthetic correspondence job:

```powershell
python -m datavalidation_app --legacy-fixture new-customer-review --classic-review
```

**Inserimento** shows the scrollable fields beside the scan. **Miniature** shows a continuous page grid with red borders at document starts. **Visualizza** controls fit and rotation. **Strumenti** opens **Opzioni**, **Paginazione** and the sticky-note editor. The job picker and TIFF import modes also accept `--classic-review`.

To use the supplied build's toolbar artwork, extract it locally from the indexed `DataValidation.exe`. The script reads the executable's embedded PNG resources and writes the artwork under ignored `.local/runtime/classic-review-icons`.

```powershell
& "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File scripts/Export-ClassicReviewIcons.ps1
```

The review window uses **File** for **Open/Resume/Review batch**, **Choose job…**, **Reopen batch**, **Pause batch**, **Complete batch**, **Export PDFs**, and TIFF imports. **Tools** contains **Review preferences…**, **Windows OCR for imports**, **Rerun OCR**, and **Batch correction history**. Actions retain their existing eligibility checks and disabled states. A failed pause or export leaves feedback visible and its retry available when still eligible. These menu locations replace the inline batch/preference buttons described in older notes below; the batch picker and Monitor keep their own controls.

Use **View** to switch between **Scan** and **Thumbnails**, choose **Fit page**, **Fit width** or **Fit height**, zoom, or toggle the **Reading ruler**. The menu follows the selected tab and the toolbar's fit and ruler settings. Manual zoom leaves the three fit choices unchecked until you choose a fit again. Image actions require a loaded scan, and zoom actions disable at their limits.

**Thumbnails** fills the review workspace, hiding the form and queue while selected. Return to **Scan** or choose a thumbnail to restore the form without clearing drafts. A plain view switch retains the selected TIFF page and current order; choosing a tile opens that tile's page. The form side/divider preference, status strip and existing navigation shortcuts remain in use. Run `python -m unittest datavalidation_app.test_review_workspace -v` for view transitions and menu recovery checks.

Run `python -m datavalidation_app --batch-picker` or use **File → Choose job…** (**Scegli applicazione…** in classic review). The **Apri Batch** window lists **Lavorazioni** beside **Batches**. Start with the configured local reviewer or use **Cambia operatore…** and **Profilo**. Select a job and a batch, then press Enter or click **Apri (INVIO)** or **Riprendi (INVIO)**. **Scelta automatica** refreshes the job and opens its first eligible batch by ascending priority number and batch ID. Use **Aggiorna (F5)** to refresh or Escape to close. Add `--classic-review` to open the selected batch in the Italian review workspace.

Run `python -m datavalidation_app --legacy-fixture new-customer-review` and choose **File → Open batch** to try the customer correspondence review. Press **Enter** in a field to confirm it, or in **Lookup barcode** to find a customer. Use **Tab** to move between fields. **Tools → Review preferences** saves which side displays the form. The document arrows move between the two documents, and **File → Pause batch** publishes the confirmed values. Run `python -m datavalidation_app.test_customer_review_legacy` to verify the workflow.

Drag the divider between the customer review form and scan to resize the form. DataValidation saves the width locally when you release the divider and restores it the next time you open customer review. The width follows the form when you switch sides.

The review header shows the active job and batch. **Fit width** aligns scans to the top of the gray viewer.

The review status strip shows the current document, image, TIFF page, and displayed zoom. **Image** counts distinct scans in the current batch review order. **Page** counts frames within the current TIFF. Zoom reflects the rendered scan size and updates when the preview changes size.

The compact review toolbar groups document, scan file and TIFF page navigation separately. Hover over an icon or move keyboard focus to see its action name. **Previous scan file** and **Next scan file** follow batch review order, crossing document boundaries and opening the destination scan's first available frame. **Previous TIFF page** and **Next TIFF page** stay within the current scan and document. Boundary controls stay visible and disabled. **Split before this page** is below the scan.

**Thumbnails** groups pages by document. In an active SQL/Jet review, right-click a thumbnail for **Split before this page** or **Merge with previous document**. The menu applies to the clicked page and disables unavailable actions. Pause or complete the batch to publish.

In an active isolated SQL/Jet review, choose **Merge with previous document** below the scan to append the current document's pages to the previous one. Confirm the prompt, then review the combined document. The previous document keeps its fields and page order. The appended document's unsaved document fields are cleared, and the current page stays selected. Use **File → Pause batch** or **File → Complete batch** to publish the grouping. Run `python -m datavalidation_app.test_merge_document_legacy` to verify merge, recovery and PDF export.

Choose **Delete document** below the scan to mark the current document deleted in the working copy. It stays in the list as **Deleted** and is skipped for completion and PDF export. **Restore document** applies each field's configured review status while preserving saved values and any pending or approved missing reference. Run `python -m datavalidation_app.test_delete_document_legacy`.

Use **First frame** or **Last frame** to jump to the lowest or highest TIFF frame number available in the current document for the displayed scan. **F5** and **F8** do the same when the scan viewer has focus. The frame actions stay within that TIFF when the document contains several scan files.

Use **First needing correction** in the document toolbar to jump to the first pending document in review order. The action preserves drafts and is disabled when every document has been reviewed.

**Last edited** returns to the most recent document on which you saved a correction during the current review. It preserves drafts when moving between documents. Draft typing, canceled lookups, and invalid input leave the target alone.

Choose **Fit page** in the selector, or use the **Fit width** and **Fit height** icons. These options use the same saved review preferences as the dialog. **Zoom in** and **Zoom out** change the display in 1.25× steps for the current review window. Selecting a fit restores automatic sizing. Larger previews can be scrolled, and located OCR candidates scroll their highlight into view. Run `python -m datavalidation_app.test_tiff_frame_navigation_legacy` to verify file navigation, TIFF scope and zoom together on the fixture.

In **Review preferences**, choose **Field font size (points)**: 10, 12, 14, 16 or 18 (default 12). It applies to review-field labels, text entries and dropdowns without clearing drafts. The local setting loads when you reopen the app. Existing settings files retain their other options. Run `python -m unittest datavalidation_app.test_review_preferences` and `python -m datavalidation_app.test_review_preferences_legacy` to verify persistence and isolated SQL/Jet review/export.

Turn on **Ruler** in the review toolbar to add a movable horizontal guide. Click or drag on a TIFF preview or use **Up** and **Down** when the preview has focus. Set the guide color and height in **Review preferences**.

Use the **Rotate left**, **Rotate 180°**, and **Rotate right** toolbar icons to turn the selected frame. The rotation menu provides **Reset rotation** and **Save page rotation**. OCR highlights follow the preview. In an open isolated SQL/Jet batch, save the page rotation and pause or complete to publish it for review, Monitor and PDF export. The published orientation follows the frame if you move it to another document. The TIFF pixels stay intact.

From the repository root, run `python -m datavalidation_app` with Python and Tkinter. Open batch 1001 and confirm each document's four-digit reference. The app saves confirmations, remembers where you left off when pausing, and enables completion after both documents are confirmed. Pillow and the two locally prepared fixture TIFFs enable scan previews. The app can also display built-in synthetic reference sheets on a clean checkout.

The default mode uses its own SQLite database at `.local/standalone-validation/workspace.sqlite`. It runs independently of the proprietary executable. Run `python -m unittest datavalidation_app.test_store -v` to check the SQLite workflow.

With the isolated SQL/Jet fixture running, use **Import TIFF Folder** in the batch queue to pick a folder and open the new batch in a review window. Check **Windows OCR** before choosing the folder to prefill clear references. The current workspace stays open.

Use **Import TIFF Files** to select individual `.tif`/`.tiff` documents. Both import actions validate the whole selection before creating a batch, copy the inputs, preserve multi-page TIFFs and open a separate review window. Files are ordered by filename; each file is initially one document. Invalid files reject the selection without creating a partial batch. Import feedback shows failures with retry guidance or the created batch ID. Import runs in the background; the import controls are disabled until it finishes.

The same selected-file workflow is available as `python -m datavalidation_app --import-tiff-files "C:\scans\one.tif" "C:\scans\two.tiff"`. Add `--windows-ocr` or `--ocr-results FILE` as for folder import. The GUI currently offers manual entry or Windows OCR; existing-results files are a CLI option. This is local TIFF import into the isolated fixture, not a server upload or automatic document-boundary detector.
Use **Import TIFFs by Barcode** to choose a TIFF folder and its existing CodeReader results. Supply one UTF-8 `filename|barcode` row per TIFF in filename order. A changed nonempty barcode starts a document at that TIFF, and a blank barcode keeps the TIFF in the current document. Only column 2 controls the split. References start blank for review unless you enable OCR.

Check **Windows OCR** before choosing **Import TIFFs by Barcode** to prefill a reference when the grouped pages agree. Conflicting candidates stay pending with links to their source pages. On the CLI, run `python -m datavalidation_app --import-tiff-folder "C:\path\to\scans" --barcode-results "C:\path\to\4ServiceBarcodeRecognition.txt" --windows-ocr`. You can replace `--windows-ocr` with `--ocr-results FILE` to use existing recognition output.

Run `python -m datavalidation_app.test_barcode_ocr_legacy` on the marked fixture to verify the workflow from TIFF intake to PDF export. It uses supplied barcode results for grouping, Windows OCR for references, the job's four-digit reference rule, and File actions for completion and export. The check verifies the PDFs against the grouped TIFF frames and reads the confirmed values back through Monitor.

Use **File → Import TIFFs for Barcode Review** for the configured barcode job, or run `python -m datavalidation_app --import-tiff-folder <folder> --barcode-results <results.txt> --barcode-fields`. The ordered `filename|barcode` rows use a 12- or 20-digit barcode, or a blank value for an unmarked scan. The first barcode of each document prefills **Complete barcode** and stays pending. If the group starts without a barcode, read it from the scan and enter it yourself. Confirm **Complete barcode** to fill **Derived barcode**, then review and confirm the derived value separately. Pause publishes pending values for reopen. Run `python -m datavalidation_app.test_barcode_intake_legacy` for the disposable end-to-end check.

Install the replacement reader in the app's Python environment with `python -m pip install zxing-cpp==3.2.2`. Use **File → Recognize Barcodes and Import TIFFs** or run `python -m datavalidation_app --import-tiff-folder <folder> --barcode-fields`. The reader scans every TIFF frame for Code 39 and Code 128. An unreadable opening barcode needs manual entry. If one TIFF yields different valid values, DataValidation keeps it together in a separate document, leaves **Complete barcode** blank, and flags **Check scan**. Select a **Barcode candidate** to open its source page and fill the complete-barcode entry. Confirm it and the derived value separately. Source links survive pause and reopen. Older imports and saved results without frame data retain manual review. [Fixture tests and original comparison](docs/BARCODE-RECOGNITION.md#standalone-barcode-review-intake).

Use **Tools → Unresolved documents…** to see which documents still need review and why: missing references or barcodes, conflicting reads, and fields awaiting confirmation. Select a row and press Enter or **Open document**. **Previous/Next unresolved document**, available in both Tools and the queue, skip resolved documents without wrapping. Navigation preserves field drafts. The queue updates after confirmation and is rebuilt from saved review state after reopen. Deleted documents, approved missing references and blank optional fields do not create pending issues. This is a replacement triage view of existing review states; it does not recognize additional text or validate unsaved drafts. Existing confirmation, publication and export rules still apply.

Use **Tools → Sticky note…** to save a review note for the current TIFF frame. Open a saved note and choose **Delete note**, then confirm, to remove only that frame's note. Cancel keeps it. Pause or Complete publishes saved notes and deletions with the batch. Click the **Sticky note** marker to read it after reopen. PDFs keep the source page images while notes stay in batch review.

Use **Tools → Rectangular highlight** and drag on the scan to mark one yellow area per TIFF frame. Drawing again replaces it, **Escape** cancels, and **Erase highlight** removes it. The highlight follows zoom and rotation. Pause or complete to publish it. Scans and exported PDFs stay unmarked. Run `python -m datavalidation_app.test_highlight_legacy`.

To write a CodeReader-format results file for another workflow, run `python -m datavalidation_app.barcode_import <folder>` in a folder without an existing results file. It reads the first frame of each top-level `.tif` file and writes `4ServiceBarcodeRecognition.txt`.

Run `python -m datavalidation_app --legacy-fixture new-fields` to try a synthetic job with a **Document type** dropdown and a shared **Batch date** in `DD/MM/YYYY` format. Confirm a type for each document and the date once for the batch. Pause to publish your confirmed values, then reopen the printed batch ID with `--legacy-fixture`. Run `python -m datavalidation_app.test_job_fields` to verify the workflow on a fresh isolated batch.

Run `python -m datavalidation_app --legacy-fixture new-field-scopes` to try dates per document and a dropdown shared across the batch, alongside the existing reference, document type and shared batch date. **Document date** uses `YYYY-MM-DD`; **Batch category (shared batch)** offers Standard/Urgent. Each document keeps its own date, while confirming the category updates the one shared field seen from every document. All required fields must be confirmed before completion. Test with `python -m datavalidation_app.test_field_scopes_legacy`.

Run `python -m datavalidation_app --legacy-fixture new-optional-fields` to try optional text, list, date and number fields alongside a required reference. Leave optional fields blank or confirm a value using the field's configured rules. To clear a saved optional value, empty it (or select the blank list choice) and confirm. Pause or complete to publish. Test with `python -m datavalidation_app.test_optional_fields_legacy`.

Run `python -m datavalidation_app --legacy-fixture new-dependent-list` to try **Document type** and **Document subtype**. Changing the type immediately updates the subtype choices for that document. Confirm the type before saving a subtype. Saving a type that makes the previous subtype invalid clears that subtype and requires a new confirmation. Test with `python -m datavalidation_app.test_dependent_list_legacy`.

Run `python -m datavalidation_app --legacy-fixture new-text-fields` to try required text alongside the reference, document type and shared batch date. Enter a separate **Document note** of up to 24 characters for each document and one shared **Batch note** of up to 16 characters. Both accept nonblank, single-line text. Pause or complete to publish the fields. Run `python -m datavalidation_app.test_text_fields_legacy` to verify validation, persistence and export on a disposable batch.

Run `python -m datavalidation_app --legacy-fixture new-numeric-fields` to review a required **Document amount** on each scan. The fixture accepts up to eight characters and up to two decimal places with a comma, such as `00123,40`. Confirm each reference and amount, then pause or complete to publish. Run `python -m datavalidation_app.test_numeric_fields_legacy` to verify validation, reopen and export on a disposable batch.

Use `python -m datavalidation_app --legacy-fixture new-numeric-codes` for nine-digit document numbers and a shared batch number that pads `7` to `007`. Use `python -m datavalidation_app --legacy-fixture new-compact-dates` for a four-digit year on each document and a shared `DDMMYY` date such as `290224`. Monitor's **Inspect job** shows the configured formats.

Use `python -m datavalidation_app --legacy-fixture new-barcode-fields` for the demo-inspired complete/derived barcode job. Confirm the 12- or 20-digit complete barcode shown on each synthetic scan; the related barcode fills automatically and stays pending for review if changed. Confirm the derived barcode and reference, then pause/reopen or complete and export. Leading zeros are preserved. Only this exact configured conditional rule is supported, not arbitrary scripts. Test with `python -m datavalidation_app.test_barcode_fields_legacy`. See [compatibility milestones](docs/PARITY.md) for the larger path toward matching the demonstrated workflows.

Use `python -m datavalidation_app --legacy-fixture new-setright` to review related numeric fields together. Enter a nine-digit document number and a three-digit batch number before confirming the document number. That saves both values and leaves batch confirmation pending. Confirming the batch number can also save the current document's number. Pause or complete to publish the working values.


The document list shows **Prefilled**, **Missing**, or **Ambiguous** in its **OCR** column. The **Review** column tracks operator confirmation separately, so the OCR label remains visible after a correction.

Use **OCR filter** above the document list to show one outcome, or choose **All** to restore the full list. Changing the filter keeps the current document and its unfinished edits in the review pane.

While reviewing an **Ambiguous** document, use **OCR candidates** to fill the reference field from a detected four-digit value. Check it against the scan and click **Confirm reference** to save it.
New Windows OCR imports show the page beside each located candidate. Selecting one opens that TIFF page and outlines the detected number.

Under **Review batch**, DataValidation opens the first page where OCR found the saved reference and highlights the match. Use **OCR candidates** to inspect other locations while keeping the confirmed reference in the entry.

In completed batches, the **Review** column shows **OCR mismatch** when OCR produced candidates and none matches the saved reference. Choose **Mismatch** in **OCR filter** to show just those documents. Choose **All** to restore the full list.

For an unlocked **DONE** batch with a mismatch, choose **Reopen batch**, check the scan, then confirm the corrected reference and complete the batch again. Completion publishes the correction to Jet.

Enter a reason when confirming an OCR correction. **Correction history** shows the previous and new references, the Windows account, and the UTC confirmation time. Select a history row to read its reason. Completion publishes the history with the correction.

Choose **Batch correction history** below the document list to see recorded corrections for every document in the open batch, including documents hidden by the OCR filter. Select an entry to read its reason. The view reads the batch already on screen and works after completion and reopen. Run `python -m datavalidation_app.test_ocr_legacy --batch-history` to check this on a disposable batch.

For an older isolated batch, open it and click **Rerun OCR**. Windows OCR refreshes candidates and page highlights while preserving saved Jet references. A single result from a rerun is labeled **Detected**. On completed batches, picking a candidate previews its location and keeps the confirmed reference in the entry.

Run `python -m datavalidation_app --import-tiff-folder "C:\path\to\scans"` to copy the TIFFs in a local folder into a new isolated SQL/Jet batch and open it in DataValidation. Files are imported in filename order, each file becomes one document, and a multi-page TIFF keeps its pages together. Reference fields start blank for manual entry. Use the printed batch ID with `--legacy-fixture` to reopen it.

Add `--windows-ocr` to read the TIFF pages with the local Windows recognizer. If it detects exactly one distinct four-digit number in a document, the reference is prefilled for operator confirmation. If no candidate is detected or several candidates are detected, the field stays blank. The current Windows account needs an OCR language installed.

If an upstream OCR stage has already recognized the reference text, add `--ocr-results "C:\path\to\results.txt"`. Use UTF-8 rows such as `scan-01.tif|1234`, without a header. Clear four-digit results prefill the matching document; missing or ambiguous results leave it blank. All results stay pending for operator confirmation. This imports recognized text and does not run image OCR. See [OCR import evidence and format](docs/OCR-IMPORT.md) for mapping, provenance and limitations.

If a reference is known to be unavailable, use `scan-02.tif||missing` in that results file. The document shows **Reference missing** and rejects any entered number. Choose **Approve as missing** to review it with the value left blank, without a reason field. This allows completion and export once every document is reviewed; the export log records `reference_missing: true`. Approval is explicit: leaving a field blank alone does not review it. An ordinary blank OCR result still allows manual correction. The missing flag is explicit metadata, not automatic interpretation of the scan.

For an existing `OCR_Standard` output file, pass `--ocr-results "C:\path\to\batch.ocr" --ocr-results-format standard`. This reads `filename|template|result` lines and prefills only a single four-digit result.

Use **Prev page** and **Next page** in the review toolbar to browse its document. The **Thumbnails** tab shows pages from both multi-frame TIFFs and separate TIFF files assigned to the same document. Select any thumbnail to open that page. Unconfirmed edits stay in memory while you browse the open batch. Confirm a field to save it. Run `python -m datavalidation_app --legacy-fixture new-grouped` to open a grouped fixture. Tests use `python -m datavalidation_app.test_legacy --grouped` for separate TIFFs and `--pages` for a multi-frame TIFF.

While reviewing a legacy batch, drag a thumbnail to reorder pages or drop it onto another document's thumbnail to move it before that page. Each document keeps at least one page and retains its field edits. Pause or complete to publish the grouping for reopen and PDF export. Run `python -m datavalidation_app.test_legacy --regroup` to test a cross-document move on a disposable fixture.

To split a document, select the thumbnail where the new document should start and click **Split before this page**. The selected page and the remaining pages form a new document immediately after the original. The new document receives a copy of the fields for separate confirmation. Run `python -m datavalidation_app.test_legacy --split` to test the split, Jet publication and separate PDFs.

To use the legacy backend, start the marked SQL document fixture with the two-document batch prepared and install Pillow in the Python environment if needed for TIFF previews. Run `python -m datavalidation_app --legacy-fixture new` to clone batch 1001, or `python -m datavalidation_app --legacy-fixture BATCH_ID` to reopen one of these clones. The command prints the clone ID. It stores the working and published Jet files under ignored `.local/legacy-validation/BATCH_ID`. Confirmation writes the working copy. Pausing or completing publishes the copy and releases the SQL lock.

The legacy backend uses Windows PowerShell with 32-bit Jet 4.0 and is restricted to app-created clones in the marked loopback fixture. New clones initialise their copied fields to pending ABCD/WXYZ values without resetting source batch 1001. Provisioning supports both identity and explicit-ID application/process tables. It supports the two-document, single-reference fixture contract. Run `python -m datavalidation_app.test_legacy` to exercise the desktop workflow on a new disposable clone.

The desktop app keeps one serialized 32-bit fixture worker running to avoid restarting PowerShell for every action. The first request initializes the worker; later requests reuse it while opening and validating a fresh SQL transaction each time. Interrupted writes are not replayed automatically. Restart an older app window to load this optimization. The script still accepts one-shot stdin requests for existing test tools.


Run `python -m datavalidation_app --legacy-fixture new-workflow` to try a process with a separate ID and custom SQL statuses. On creation you can set `--process-name`, `--process-id` (an unused positive SQL process ID), and `--statuses` (four quoted names in start, active, paused, and done order). To reopen a batch, supply the same name if you changed it. The optional ID checks that the name resolved to the expected row. Run `python -m datavalidation_app.test_legacy --workflow` to exercise the custom lifecycle.

Run `python -m datavalidation_app --legacy-fixture new-demo-review` to open a disposable delivery-note job with seven fields and two documents across three pages. Enter `12` in **Reference** and choose **Find and fill** to see the two matches and fill the box code. To exercise the error exit, enter `9999` and choose **Mark lookup error**. Confirm the other required fields, then choose **Complete with errors** to publish the review to the job's configured **Reference exception review** status. To complete normally, replace the marked reference with a valid lookup match before finishing. Run `python -m datavalidation_app.test_demo_review_legacy` to verify both destinations.

In `python -m datavalidation_app --legacy-fixture new-customer-review`, enter `00123456789` in **Lookup barcode** and choose **Find customer** to fill and save the nine customer fields from the synthetic lookup table. `00555000111` has two matches and opens the chooser. Other values have no match and keep what you typed. Run `python -m datavalidation_app.test_customer_lookup_legacy` for zero, one and multiple matches, cancellation, stale choices and pause/resume.

Run `python -m datavalidation_app --legacy-fixture new-scripted` to try the scripted reference lookup. Its `Fields.OnCheck` rule uses the legacy `SCRIPTSQL … EXISTS` form. For this field, a matching row blocks confirmation. The fixture seeds `0000` as the blocked reference. The app uses a parameterized lookup on its established fixture connection. Run `python -m datavalidation_app.test_legacy --scripted` for an automated round trip. Other scripts, compiled C#/VB, vendor profiles, other batch schemas, and production connections are outside the supported scope.

Run `python -m datavalidation_app --legacy-fixture new-hooks` to try `PreProc` and `PostProc` on the same lookup workflow. The adapter supports literal `SETMESSAGE` and the verified `IF(REFERENCE="ABCD";SETMESSAGE("…");SETMESSAGE("…"))` form. Enter `ABCD` to see the pre-check message with the format error, `0000` to see it with the blocking lookup error, or `1234` to see the post-check message and save successfully. Run `python -m datavalidation_app.test_legacy --hooks` for the automated round trip. Field assignment, general command execution, and compiled scripts remain unsupported.

Run `python -m datavalidation_app --legacy-fixture new-picker` to try the lookup result picker. Search `99` for no match, `56` for a single match, or `12` for two choices. Use Enter or double-click to confirm a selected row. Escape cancels. The chosen code is written to the working Jet file and published when you pause or complete the batch. Run `python -m datavalidation_app.test_legacy --picker` to test all three cases.

Run `python -m datavalidation_app --legacy-fixture new-multi` to try two fields per document. The four-digit reference and the three-digit box code each have their own confirmation. The fixture uses box codes `101` and `202` for documents 1 and 2. A document remains pending until both fields are confirmed. Run `python -m datavalidation_app.test_legacy --multi` to test saving all four fields through pause, resume, and completion.

Run `python -m datavalidation_app --legacy-fixture new-fill` to try filling both fields from a lookup row. Enter `12` and use **Find and fill**. Choosing reference `1256` fills and saves box code `306` with it. Searching `56` selects the only match and saves both fields directly. The two fields are written together in the working Jet database and published on pause or completion. Run `python -m datavalidation_app.test_legacy --fill` for the automated fixture test.

After completing an isolated legacy batch, choose **Export PDFs** or run `python -m datavalidation_app --export-pdf BATCH_ID`. Use the same process options if the batch uses a custom process. The export reads the published Jet document-to-scan mapping and saves one PDF per document and `export-log.json` under `.local/legacy-pdf/BATCH_ID`. Each TIFF frame becomes a PDF page. SQL moves the unlocked batch to `EXPORTED` only after verifying the complete saved set against the log. A retry verifies existing output and preserves it. Older PDF-only directories lack the export log needed for this transition. PDF creation requires Pillow and ReportLab (`python -m pip install Pillow reportlab` if needed). The fixture test also requires pypdf and runs with `python -m datavalidation_app.test_legacy --pdf`.

Choose one or more unlocked batches and open **Statistiche** from the toolbar, **Batch**, or the batch context menu. The read-only report shows published document, scan-file, TIFF-frame and review-field counts for that selection. It checks the configured fixture account's statistics permissions and rejects stale or locked selections. **Esporta CSV…** saves the displayed snapshot, including the selected batch IDs and all report columns, to a new local file. Run `python -m datavalidation_app.test_monitor_statistics_legacy`. See [statistics scope and original REA evidence](docs/MONITOR.md#read-only-selected-batch-statistics).

Monitor is a separate application for supervisors. Start it with `python -m monitor_app`; it runs beside DataValidation in its own window and process, as in the supplied recordings. DataValidation has no Monitor tab. Use **Aggiorna** in Monitor to see batch changes saved by DataValidation. The **Batches** tab keeps SQL status, priority, and the three counts visible at 900×620. The **Note** column is available by scrolling right. Pick a filter or press **Enter** or **Refresh** after typing. **Explore batch**, **Export CSV**, **Refresh**, and **Clear filters** are on the toolbar. Use **Batch** for job details, history, export logs, and eligible batch changes. **Sessions** and **Storici** have their own tabs and keep search results when you switch tabs. **Tools** provides shortcuts to those tabs and ZIP intake.

**Batch → Open export log** opens the selected batch's `.local/legacy-pdf/BATCH_ID/export-log.json` in a read-only viewer. Choose a file under **Exported PDFs** and click **Open PDF**. Monitor uses the Windows PDF association and falls back to a system-registered Chrome or Edge if Windows reports no PDF association. Missing or invalid exports show an error. The SQLite-only demo stays independent of SQL.

**Batch → Log di elaborazione** shows CodeReader and ReleaseProcess logs in the selected batch's folder, read-only. Use **File** to switch logs. Both the log viewer and **Apri cartella** check open-folder permission for the user and profile. Run `python -m datavalidation_app.test_monitor_processing_log_legacy` to check both actions on the fixture. [Source and access rules](docs/MONITOR.md#processing-log).

Select a row and choose **Explore batch**, press **Enter**, or double-click it to inspect its published snapshot. The explorer shows the document/page tree, saved document values and status codes, shared batch fields, and a scan preview. **Saved OCR locations** navigates to the original TIFF/frame and outlines a located word. Grouped, reordered and split pages use the same saved mapping as review. An actively locked batch is explicitly labeled: only published `Data.mdb` values are shown, never unpublished working edits. **Refresh published snapshot** rereads without acquiring, releasing or changing the batch. Missing scans keep their fields visible; a missing local Jet database produces actionable feedback. This is limited to source 1001 and app-created batches in the marked fixture.

Published deleted documents are labeled **Deleted** in **Explore batch**. Their saved fields and scans remain visible. Restore the document in DataValidation and publish it before editing its document fields in Monitor.

On an unlocked disposable **READY** or **PAUSED** batch with a supported plain document note, select a document in **Explore batch** and choose **Edit document note**. Sign in with fixture batch-data and field-edit permissions. Publishing changes only the selected note and marks it pending review. Locked batches, stale snapshots, and unpublished working edits block publication. Test with `python -m datavalidation_app.test_monitor_edit_field_legacy`.

The same explorer offers **Edit shared note** for the supported required `BATCH_NOTE`. It edits the single batch-level row, leaves document fields unchanged, and marks that shared note pending for re-review. The current document stays selected and the Shared batch fields tab shows the result. READY/PAUSED, permission, assignment, lock, row-version and unpublished-copy checks are identical to document-note editing. Start a fresh case with `python -m datavalidation_app --legacy-fixture new-text-fields`; test with `python -m datavalidation_app.test_monitor_shared_note_legacy`. Confirmation in DataValidation is required before the edited batch can finish and export.

For a disposable `new-dependent-list` job, select a document in **Explore batch** and choose **Edit Document type**. The dropdown uses the job's configured choices. Publishing a changed type marks it pending review. An incompatible saved subtype is cleared and marked pending in the same publication. A compatible subtype keeps its saved value and status. Confirm the type and any pending subtype in DataValidation before completing the batch. Run `python -m datavalidation_app.test_monitor_document_type_legacy` to verify the workflow.

For a document with a confirmed, published type, choose **Edit Document subtype** in **Explore batch**. The dropdown shows only that type's configured subtypes. Publish the new subtype, then confirm it in DataValidation before completing and exporting. Test with `python -m datavalidation_app.test_monitor_document_subtype_legacy`.


Choose **Inspect job** on a selected fixture batch to see its SQL field definitions, processes, configured transitions and status definitions in a separate read-only window. Select a field or process to see its settings. The status tab shows the selected job's actual status rows, including an empty state for cloned jobs without their own status catalog. The inspector is available while the batch is locked or its published Jet file is unavailable. Run `python -m datavalidation_app.test_monitor_job_legacy` to check both synthetic profiles and verify browsing invariance.

Selecting a numeric field in **Inspect job** also shows its configured decimal places and separator. Use **Explore batch** to review the confirmed values for each document.

Run `python -m unittest datavalidation_app.test_monitor_explorer -v` for SQL-free contracts, and `python -m datavalidation_app.test_monitor_explorer_legacy` for disposable SQL/Jet/Tk acceptance. The latter creates its own grouped OCR, new-fields and empty batches; before/after browsing it compares every SQL table and column schema, all batch files (including working/published Jet, history, TIFFs and exports), and input hashes. Use Python 3.12+; the prepared Windows environment is `.local/venv/Scripts/python.exe`.

Use **Batch ID contains** to search for a full or partial ID. Press **Enter** or **Refresh** to apply the search together with the other filters. Clear the field to remove the ID search.

Enter either or both dates in **From** and **Through** as `YYYY-MM-DD`. Both endpoints are inclusive. When **EXPORTED** is selected, the range uses the UTC export date. Other status selections use the stored insertion date. The date column shows the date used by the filter.

Use **Site / line** to match a configured destination against the batch's stored site or line. **Unassigned** shows batches without a destination and **All sites / lines** removes the destination filter. The selection combines with the other filters and stays selected during paging and sorting.

Click **Clear Filters** to reset Status, Client, Job, Batch ID, Site / line and both dates, and reload the batch list.

Use **Previous** and **Next** below the list to move through the filtered results. **Rows per page** offers 2, 10, 25, 50 or 100, with 25 as the default. Changing the size returns to the first page and keeps the active filters. Refresh and filter changes also return to the first page.

Select batches on the current page to see their stored document, page, and image totals below the grid. Use Ctrl-click to select individual rows or Shift-click to select a range. Choose one batch to use its explorer, history, or batch actions.

Use **Export CSV** to save all batches that match the applied filters, in the current **Batch ID** sort order. The file includes the grid's columns, including **Export date** when filtering for EXPORTED and **Insertion date** otherwise. Run `python -m datavalidation_app.test_monitor_batch_export_legacy` to verify the export on the local fixture.

Monitor's **Documents**, **Pages** and **Images** columns show the separate stored SQL values `NDoc`, `NPag` and `NImg`, and are included in the filtered CSV. They are not inferred from one another or from thumbnail counts. A document split changes the published document total on pause or completion; it does not add scans or change page/image totals. Use the horizontal scrollbar if necessary to see all columns.

Click the **Batch ID** column header to switch between ascending and descending order. The arrow shows the current direction. Changing the order returns to page one and keeps the active filters and page size.

Select an unlocked disposable batch and choose **Change priority** to set a priority from 0 through 9. Use the isolated fixture account with an active profile that permits priority changes for the job's area. Monitor refreshes the grid after saving and records the change in the fixture audit. Source batch `1001` remains available for inspection.

Choose **Change status** on one unlocked disposable batch, enter your fixture credentials and select **Load allowed statuses**. The list shows job destinations whose minimum power is within your authorized profile's power. Choose one and select **Change status** to submit. The server rechecks credentials, permission, profile power, row version, review locks and unpublished work before saving. A successful change records the old and new values under `CAMBIA STATO`. Resume and publish an unpublished batch before changing its status. Source batch `1001` is protected. Run `python -m datavalidation_app.test_monitor_status_power_legacy` and `python -m datavalidation_app.test_monitor_status_legacy` to verify the dialog and recovery.

For a locked disposable batch in active validation, choose **Unlock batch** and sign in with an authorized fixture account. Open it in DataValidation and choose **Resume batch** to continue from the existing working copy. Pause or complete the batch to publish those edits. `python -m datavalidation_app.test_monitor_unlock_legacy` verifies lock release, resume, and Jet publication.

For an unlocked disposable batch, choose **Assign reviewer** in Monitor. Select an active DataValidation reviewer or **Unassigned**, then enter the credentials of a fixture account with assignment permission. The saved assignee appears in the grid. DataValidation requires the assigned account when it acquires the batch. Run `python -m datavalidation_app.test_monitor_assignment_legacy` to verify the workflow.

For site/line routing, choose **Assign site/line** on an unlocked disposable batch. The destination comes from the job area's configured `Lines`; the reviewer choices update with the destination. You can leave the reviewer unassigned or clear the destination. Saving requires site/line permission, and changing the reviewer additionally requires reviewer-assignment permission. The **Site / line** column shows the stored destination. A routed batch requires an eligible reviewer for that destination to open or resume in DataValidation, even when no individual reviewer is assigned. Run `python -m datavalidation_app.test_monitor_routing_legacy` for the disposable setup, permission/lock/audit and pause/reopen checks. The original labels this destination **Sede** and stores it in `DestLine`; this is one routing destination, not a new independent site field.

Monitor is scoped to the synthetic fixture. `python -m datavalidation_app.test_monitor_priority_legacy` verifies the priority action, permission and lock checks, and audit. `python -m datavalidation_app.test_monitor_legacy` checks a new disposable clone through DONE, PDF export and EXPORTED. `python -m datavalidation_app.test_monitor_legacy --filter-batch BATCH_ID` checks Status, Client, Job, batch ID and date range on an existing exported fixture batch. `python -m unittest datavalidation_app.test_monitor -v` checks missing, malformed and mismatched logs and path handling without SQL.

For the already-prepared local setup, `powershell -NoProfile -File scripts/Start-Local.ps1` checks the local fixture and opens both test programs.

Select a row in Monitor and choose **Batch history** to see operation, recorded time, station and user from the published Jet `Data.mdb`. The view is read-only and stays on the last published copy while a reviewer holds the batch. **Status history** shows the separate SQL log of manual status changes. Test Jet history with `python -m datavalidation_app.test_monitor_batch_history_legacy`.

Choose **Sessions** in Monitor, enter inclusive **From** and **Through** dates in `YYYY-MM-DD`, and optionally enter an exact user or site/line. **Search** shows the process, user, SQL start/end times, site/line and duration in seconds. Select rows to export that selection, or leave the table unselected to export all displayed results. Test with `python -m datavalidation_app.test_monitor_sessions_legacy`.

Choose **Storici** to search the fixture's **REA Batch Priority Audit** archive. Leave dates blank for all dates, or enter inclusive bounds and an optional exact user. Export all displayed results or select specific rows for CSV. Test with `python -m datavalidation_app.test_monitor_storici_legacy`.

### Watched ZIP intake

With the isolated SQL/Jet fixture running, start `python -m datavalidation_app --watch-zip-folder "C:\path\to\drop"`. Drop a ZIP containing TIFFs into the existing folder. For large copies, use a temporary extension and rename to `.zip` when the copy finishes. Each ZIP produces a `READY` batch, with one document per TIFF and references pending review. Use the printed batch ID with `--legacy-fixture` or find it in Monitor. Press **Ctrl+C** to stop watching.

The watcher leaves incoming files in place. It identifies archives by their SHA-256, so identical ZIP bytes resolve to the same batch across names and restarts. TIFFs are read in archive path order, including nested folders. Other entries are ignored. This intake accepts up to 2,048 TIFFs and 2 GiB of archive or expanded TIFF data per ZIP. Run `python -m datavalidation_app.test_zip_intake_legacy` to verify the isolated workflow.

In Monitor, open **ZIP intake** and click **Refresh** to see the latest status reported for each observed archive. **Waiting** means intake has seen the file and is checking that it has stopped changing. **Imported** includes the batch ID. **Failed** shows the error, and selecting the row shows the full message. The list retains the last outcome if the file is removed and shows entries observed by the updated watcher. Run `python -m datavalidation_app.test_monitor_zip_intake_legacy` to check the view against the isolated fixture.

## Reproduce on Windows

Requirements: Python 3.12+, Git, Windows PowerShell/.NET Framework, and a compatible .NET runtime for optional ILSpy export. The initial machine has .NET 9.0.11; ILSpy runs with major-version roll-forward. No SDK was installed, no global Node was upgraded, and no account credentials were shared.

Clone this repository, obtain the input ZIP privately, and run from the repository root:

```powershell
python scripts/prepare_input.py 'C:\path\wetransfer_4s-core_2026-11-23_0938.zip'
python scripts/bootstrap_tools.py
python scripts/analyze.py
python scripts/create_license_probe.py
powershell -NoProfile -File scripts/Test-LicenseProbe.ps1 -Mode Baseline
powershell -NoProfile -File scripts/Test-LicenseProbe.ps1 -Mode Candidate
powershell -NoProfile -File scripts/Export-Reconstruction.ps1
```

The shared dependency reconstruction used for Config schema analysis can be exported with the same ILSpy command against `.local/input/4s core/Core/FourServiceLibraries.dll`, writing only under `.local/decompiled/FourServiceLibraries`.

REA is pinned to 6.10.1, portable Node to 24.22.3, and ILSpy command line to 9.1.0.7988. Tools and input remain inside `.local`. `python scripts/analyze.py --reuse` validates and indexes existing complete records instead of repeating the analysis. Fresh local paths may produce different Evidence IDs; preserve the artifact hashes and MVIDs when comparing investigations.

Expected method-test result: the three deliberately invalid activation inputs return `-1` for the original and `36500` as `System.Int64` for the candidate. The candidate is `.local/candidates/license-probe/Utility.dll`. It has **not** been installed into the original Core folder. These tests establish the licensing method's behavior; the separate fixture startup comparison establishes that the candidate passes the observed activation gate to user login.

`prepare_smoke.py` creates an unpatched application copy with blank database settings and a loopback service endpoint. The observed DataValidation startup error was `The ConnectionString property has not been initialized`, in `SerialLeggiDalRegistro` called by `frmMain_Load`. This test intentionally cannot exercise a configured database. Do not describe it as successful application activation.

## Sharing

The ZIP, original executables, recovered source, connection strings, logs, database files, and patched DLL are ignored by Git. Coworkers reproduce those locally from the same privately supplied archive; only scripts and sanitized evidence summaries belong in this repository. A push shares a checkpoint, not a transfer of an account's remaining token allowance.

## Scheduler/export evidence and combined status/site regression

See [dispatch evidence and outcome boundaries](docs/EXPORT-DISPATCH.md). Run `python -m datavalidation_app.test_monitor_status_site_legacy` for a fresh isolated status/site/reviewer round trip and labeled export failure/retry evidence. Run `python scripts/Trace-ExportDispatch.py --fixture` to recheck the original Configurator registration paths and local fixture table presence. Original automatic dispatch still needs matching registration and runtime traces; standalone success/failure injection is not vendor runtime evidence.
