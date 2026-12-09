# Reference prefill from upstream OCR results

## OCR on barcode-grouped TIFF imports

The combined import first applies the [CodeReader and DocGenerator rule 02 mapping](BARCODE-RECOGNITION.md#disposable-rule-02-batch), then summarizes recognition within each document. One clear reference is prefilled and still requires confirmation. Conflicts and uncertain results stay blank for review. For a text results file, every TIFF in a document must explicitly declare the reference missing before the document can use **Approve as missing**.

Windows OCR keeps the copied TIFF identity, frame index and bounding box for each occurrence. A text result names a TIFF. If that TIFF has one frame, the candidate can jump to its page. Multi-frame text results stay associated with the TIFF, and no frame is assigned. If that TIFF is later split across documents, its text result is excluded from both candidate lists until the pages are recognized individually. The stored document reference is preserved when page groups change.

Jet holds the document summary and review status. Per-scan OCR data is saved beside Jet in `ocr-import-scans.json` as part of the staged import. Candidate pages are resolved against the current document grouping on read. A subsequent Windows OCR rerun uses its existing scan-based provenance and takes precedence for the candidate display.

## Original component evidence

The selected Core/OCRDataImport/4Service.OCRDataImport.exe is version 1.4.0.3, SHA-256 `fc1add42b245ae7de6febf1b3dbbb22071608820a2993b4138b6397a8aca5f03`, MVID `bf6e659f-5f3d-4922-b930-dfa2e6e4a978`. Core/OCRDataImport.New contains the same executable bytes. Backups were not selected as the target.

REA artifact `ev_a7791755e9b29ff7f68cc0dadb67537ef25f9c112b8831535ae573f4e0d9530e` and selected-type member record `ev_07cd4d21a6614501fdb02ae909a40a33628d8582bcce684991526b69a82dc742` cover `_4Service.OCRDataImport.frmMain` with complete selected-type coverage. Raw records and the CIL-backed C# reconstruction remain ignored under `.local/evidence/ocr-import-*.json` and `.local/decompiled/OCRDataImport`.

- `OCR_Data_Import` (`0x06000005`) reads Applications settings including FileOCR, FileOCRSeparator and FileOCRImageIndex. Calls to `CaricaListBox` occur at IL 1049 and 1194, and `CaricaCampiSuAccess` at IL 1464. The reconstruction sorts scan files and passes filename, IDDoc 1 and the current sequential record number to the writer. The selected path reads existing result files; it does not perform image recognition. That does not establish how upstream software produced those files.
- `CaricaListBox` (`0x0600000b`) calls StreamReader.ReadLine at IL 19 and 156, and String.Split at IL 234. The reconstruction skips empty lines and converts separator-delimited fields into a caret-delimited list.
- `CaricaCampiSuAccess` (`0x06000007`) uses ReadFileOCR (`0x70000505`) and one-based OCRFieldPosition (`0x700004b9`) to pick the value from the record's text row. An alternate scan-result path exists. It reads DefaultStatus (`0x7000054d`) and builds an INSERT into Data (`0x70000577`), executed at IL 1840. The inserted columns are RecNum, IDDoc, IDField, FieldName, FieldValue, Status, ImageName and X/Y/W/H. This insert does not write OCRValue or OCRStatus.
- `CaricaValoreIndiceScansione` (`0x06000006`) can override a value using a nonempty named scan index. Other template/position modes, scan-result precedence and index overrides are outside the replacement implementation.

These are static instruction anchors and reconstruction findings, not execution of the original importer or proof of its complete workflow.

## Upstream OCR_Standard producer

`Core/OCR_Sandard/OCR_Standard.exe` version 1.0.0.0 has SHA-256 `7164b7b067b8f735f70ab5d6bb8df96ff5b47f4187df382ec52e1e15ab0656f7` and MVID `829d5eed-63cd-44b6-8884-2f28cd6c71c2`. REA records `ev_00ab160a7718239596f69d5be53bbd83ff02718171f56090ea86386b1a477a1f` and `ev_79a0b170eca341b1f779a5cb20d5effd6ab2e959df05a98f02350904a0b004d1` identify the hash-checked copy. Raw evidence and the reconstruction are under ignored `.local/evidence/ocr-standard`.

- `frmMain_Load` (`0x06000032`) reads command arguments at IL 0 and calls `OCR` at IL 512. `inizializzaEv` (`0x06000034`) loads settings through SQL at IL 78 and configures EasyView's form path, loaded forms and analysis mode at IL 204, 326 and 407.
- `OCR` (`0x06000033`) enumerates top-level `*.tif` files and calls EasyView `Open`, `Analize`, `get_Result` and `get_FormName` at IL 445, 458, 471 and 485. Retry branches rotate and save TIFFs at IL 612 and 823 before another analysis. The original was inspected statically and was not run on those inputs.
- The reconstruction writes a batch-named `.ocr` file with literal `filename|template|result` lines. The string tokens for the extension and separator are `0x70000465` and `0x7000048b`. The loop extracts each filename at IL 968 and calls `LogToFile` at IL 1015. `LogToFile` (`0x06000035`) calls `File.AppendText` and `WriteLine` at IL 1 and 9.

The supplied runner delegates recognition to EasyView. Its OCR accuracy, configured template availability and a live producer-to-importer run remain unverified.

### EasyView availability on the isolated host

The supplied folder contains two managed wrappers. `AxInterop.EasyViewLib.dll` has SHA-256 `46daa396e48e69a63d0564b7604e6464edddba3bc4e1edbe7f6bc9e91114de36` and MVID `31ec3056-9c71-4ac7-abff-2b0cb7e1b60a`. REA member record `ev_9260361388ce0c13178f3a65ac191a5527bf98c4d9b7ad87907c554cc601471f` ties its constructor (`0x06000001`) to an `AxHost` constructor call at IL 6 and ActiveX CLSID `{A4439853-C2C4-11D0-9238-000000000000}` (literal `0x70000001`). Wrapper methods `0x060001fd` and `0x06000201` call the COM interface's `Analize` and `LoadForm`. The other wrapper, `Interop.EasyViewLib.dll`, has SHA-256 `a5155e0046f2f16a9c618ffd2cc6349ca28913c3b09ee44eb4aee4342e459219`, MVID `e780cf6e-868d-46a3-8924-777d52c1725e`, and an imported type library attribute in REA record `ev_c5f8f1b30adca77f5b5f17e983bd269425580c3331ed54c110dda2f635eced84`.

The CLSID is absent in both Windows registry views. The supplied Core inventory and its nested archive contained no matching runtime installer or template files. Archived parameter snapshots contain `EV_TEMPLATE_PATH`, `EV_TEMPLATES`, and `EV_ANALIZE_MODE`, which the reconstructed `inizializzaEv` uses to locate and load models. A basename and stem comparison found no matching files for the configured template values within the supplied inventory. The marked SQL fixture contains zero rows for those three keys. The original producer requires a registered 32-bit EasyView control and a compatible template with its path, name, and analysis mode configured locally.

## Standalone contract

Add `--ocr-results FILE` to `--import-tiff-folder FOLDER`. FILE is UTF-8, optional BOM, with no header and one `filename|recognized-reference` row per known TIFF. For example:

```text
01-clear.tif|1234
03-uncertain.tif|5678 or 5679
```

Filename matching is case-insensitive and independent of row order. An omitted TIFF has no result. Unknown or duplicate TIFF names, malformed rows and unsupported text fail before provisioning the batch. The bounded format intentionally differs from the original's positional configurable columns to prevent a missing result row from shifting values onto the wrong document. It is not a drop-in vendor result-file parser.

For an existing `OCR_Standard` output file, pass `--ocr-results FILE --ocr-results-format standard`. The adapter accepts UTF-8 `filename|template|result` lines and uses the complete result after the second pipe. The template is ignored for this single-reference fixture. A result such as `1234|5678` stays available as OCR provenance and leaves the reference blank for operator review.

A result containing exactly four ASCII digits prefills FieldValue. Missing or ambiguous text leaves FieldValue blank. Every field starts at Status 1, including clear prefills, and must be confirmed by the operator. Confirmation still uses the existing format rule. Passing that rule does not prove a number matches its scan. An incorrect but well-formed OCR reading remains a human review responsibility.

OCRValue retains the imported text and OCRStatus stays 1 for ordinary results as provenance; operator correction changes FieldValue and Status, preserving OCRValue. These two provenance columns are a standalone convention, not inferred writes by the original importer. Pause and completion use the existing Jet publication path. Import without --ocr-results continues to create blank pending fields. Multi-frame TIFFs share one document reference.

### Explicitly missing reference

Use `scan-02.tif||missing` only when an upstream process or a person has established that the reference is unavailable. This differs from an omitted/blank OCR result, which means recognition supplied no text and still permits manual correction from the scan. A missing flag cannot be inferred just from OCR failure. The app does not read the words on the image itself.

Explicitly missing references start blank and pending. The document list shows **Reference missing**, the entry is read-only, and ordinary confirmation is disabled. The bridge rejects attempted numeric confirmation, including a correctly formatted number.

Choose **Approve as missing** to mark the document **Reviewed - reference missing**, with its value still blank. No reason is requested or stored. Leaving a value blank without this action does not approve it. The backend accepts the action only for an explicitly marked missing reference whose stored value is blank, and only while the batch is acquired for review. Ordinary empty OCR results cannot use it.

The standalone convention uses OCRStatus 2/Status 1 for a pending missing reference and OCRStatus 3/Status 0 for an approved blank exception. OCRStatus 1 continues to identify ordinary OCR suggestions. Approval survives publication and reopen. Splitting an approved document copies the missing flag but resets the new document to pending, requiring its own approval. These are requested standalone rules, not recovered vendor status mappings.

All reviewed documents, including approved missing ones, allow DONE and PDF export. Each affected document entry in export-log.json includes `reference_missing: true`. The bridge checks that this flag matches the published Jet approval before recording or accepting an export retry. Ordinary entries omit it, preserving existing log compatibility. The PDF itself remains a faithful image of the scan.

`python -m datavalidation_app.test_missing_reference` checks blocked ordinary input, explicit approval without a reason, rejected approval of a normal reference, split review, pause/reopen persistence, DONE/EXPORTED, PDF/log publication, tampered exception flags and repeat export. Its local demo files are under `.local/missing-reference-demo`.

Run `python -m unittest datavalidation_app.test_ocr_import -v` for result-file checks, `python -m datavalidation_app.test_ocr_legacy` for the opt-in SQL/Jet/Tk persistence test, and `python -m datavalidation_app.test_legacy --import-tiffs` for the existing importer regression.

## Windows OCR during TIFF folder import

In DataValidation, check **Windows OCR** beside **Import TIFF Folder**, click the button, and choose the folder. The imported batch opens in a separate review window. The checkbox starts clear for manual entry.

```powershell
python -m datavalidation_app --import-tiff-folder "C:\path\to\scans" --windows-ocr
```

The standalone importer can use Windows OCR with an installed language from the current user's Windows profile. It reads each TIFF in one local recognition run, examines every page of a document, and collects distinct standalone four-digit numbers. One candidate prefills the reference. Zero or multiple candidates leave it blank. A TIFF that Windows OCR cannot read completely also stays blank. Jet records the detected candidates up to the field's storage limit, and all imported references start pending. The TIFF files are read without modification. An existing `--ocr-results` file is a separate import option.

This uses the same scan-to-result-to-review sequence as the original producer's REA trace. The Windows adapter reads the whole page and uses a four-digit rule, while EasyView uses configured form templates. The operator still needs to verify that the number belongs to the reference field.

The **OCR** column reports the original import outcome. The label comes from the saved Jet OCR text and the fixture's batch marker when OCR was requested. **Prefilled** means the import supplied a usable reference, **Missing** means it supplied no text or candidate, and **Ambiguous** means the saved result could not be used as a single reference. Operator corrections update the **Review** column separately. Older imports with no saved OCR text anywhere in the batch have an empty OCR column because they carry no evidence of an OCR run.

The **OCR filter** narrows the document list to one of those outcomes. **All** restores every document, including documents with a blank OCR label. Filtering keeps the current review pane and drafts in place. Select a matching row to open it.

For an editable **Ambiguous** document, **OCR candidates** lists distinct standalone four-digit values from the saved OCR result in detection order. Picking a candidate fills the reference entry for review. **Confirm reference** uses the usual validation and Jet save. The OCR text and outcome remain available as provenance after confirmation. Manual entry is still available when no candidate is usable.

New Windows OCR imports retain the source TIFF frame and word rectangle alongside the batch. The picker shows the current page number for each matched occurrence, opens that page, and outlines the word in the scan preview. The highlight scales with the preview. Locations follow the source frame when pages are reordered within the document. Text-only results and older imports without word locations still offer value selection.

When opening or moving through a completed batch, DataValidation opens the first page with an exact OCR match for the saved reference and highlights it. A reference with no located match keeps the usual page view. The candidate dropdown remains available for manually inspecting other locations. This applies to saved locations from import and rerun.

To locate candidates on an older isolated batch, open it and click **Rerun OCR**. DataValidation rereads the copied TIFFs with Windows OCR and replaces only the rerun results file after verifying the source scan hashes. Candidates are associated with their source frames and grouped into the current documents. Saved Jet values, confirmation statuses, and original OCR text stay intact. An editable batch can still confirm a chosen candidate. On a completed batch the picker opens the page and outlines the number while the reference remains read-only. A single rerun result shows **Detected**, since it awaits operator action to change any saved value.

The **OCR mismatch** review flag compares the saved reference with all recognized four-digit candidates, including candidates without page locations. Completed documents with an exact match or with no usable OCR candidates keep their regular **Confirmed** label. The flag preserves the Jet confirmation and OCR result. Choose **Mismatch** in **OCR filter** to show only flagged rows, or **All** to restore every row. The current review pane stays on the same document when the filter changes.

**Reopen batch** is available for an unlocked **DONE** batch with a mismatch. It takes a working Jet copy and opens a flagged document. Confirm the correction against the scan, then use **Complete batch** to publish the corrected copy. The flag is recalculated from the saved reference, and exported batches remain read-only.

When confirmation changes a previously confirmed reference that differs from its OCR candidates, DataValidation asks for a single-line reason of up to 255 characters. Canceling keeps the saved reference intact. **Correction history** shows the old and new values, the Windows account, and the UTC confirmation time. Select a row to read its reason. The field update and history entry are saved together in the working Jet copy and carried into the published batch. Confirming an unchanged value adds no entry. Older rows show **Not recorded** for details that were never captured.

Run `python -m datavalidation_app.test_ocr_legacy --windows-ocr --desktop` to exercise the desktop controls, real recognition, review, Jet publication and reopen on the isolated fixture.
