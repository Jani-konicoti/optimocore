# Reference prefill from upstream OCR results

## Original component evidence

The selected Core/OCRDataImport/4Service.OCRDataImport.exe is version 1.4.0.3, SHA-256 `fc1add42b245ae7de6febf1b3dbbb22071608820a2993b4138b6397a8aca5f03`, MVID `bf6e659f-5f3d-4922-b930-dfa2e6e4a978`. Core/OCRDataImport.New contains the same executable bytes. Backups were not selected as the target.

REA artifact `ev_a7791755e9b29ff7f68cc0dadb67537ef25f9c112b8831535ae573f4e0d9530e` and selected-type member record `ev_07cd4d21a6614501fdb02ae909a40a33628d8582bcce684991526b69a82dc742` cover `_4Service.OCRDataImport.frmMain` with complete selected-type coverage. Raw records and the CIL-backed C# reconstruction remain ignored under `.local/evidence/ocr-import-*.json` and `.local/decompiled/OCRDataImport`.

- `OCR_Data_Import` (`0x06000005`) reads Applications settings including FileOCR, FileOCRSeparator and FileOCRImageIndex. Calls to `CaricaListBox` occur at IL 1049 and 1194, and `CaricaCampiSuAccess` at IL 1464. The reconstruction sorts scan files and passes filename, IDDoc 1 and the current sequential record number to the writer. The selected path reads existing result files; it does not perform image recognition. That does not establish how upstream software produced those files.
- `CaricaListBox` (`0x0600000b`) calls StreamReader.ReadLine at IL 19 and 156, and String.Split at IL 234. The reconstruction skips empty lines and converts separator-delimited fields into a caret-delimited list.
- `CaricaCampiSuAccess` (`0x06000007`) uses ReadFileOCR (`0x70000505`) and one-based OCRFieldPosition (`0x700004b9`) to pick the value from the record's text row. An alternate scan-result path exists. It reads DefaultStatus (`0x7000054d`) and builds an INSERT into Data (`0x70000577`), executed at IL 1840. The inserted columns are RecNum, IDDoc, IDField, FieldName, FieldValue, Status, ImageName and X/Y/W/H. This insert does not write OCRValue or OCRStatus.
- `CaricaValoreIndiceScansione` (`0x06000006`) can override a value using a nonempty named scan index. Other template/position modes, scan-result precedence and index overrides are outside the replacement implementation.

These are static instruction anchors and reconstruction findings, not execution of the original importer or proof of its complete workflow.

## Standalone contract

Add `--ocr-results FILE` to `--import-tiff-folder FOLDER`. FILE is UTF-8, optional BOM, with no header and one `filename|recognized-reference` row per known TIFF. For example:

```text
01-clear.tif|1234
03-uncertain.tif|5678 or 5679
```

Filename matching is case-insensitive and independent of row order. An omitted TIFF has no result. Unknown or duplicate TIFF names, malformed rows and unsupported text fail before provisioning the batch. The bounded format intentionally differs from the original's positional configurable columns to prevent a missing result row from shifting values onto the wrong document. It is not a drop-in vendor result-file parser.

A result containing exactly four ASCII digits prefills FieldValue. Missing or ambiguous text leaves FieldValue blank. Every field starts at Status 1, including clear prefills, and must be confirmed by the operator. Confirmation still uses the existing format rule. Passing that rule does not prove a number matches its scan. An incorrect but well-formed OCR reading remains a human review responsibility.

OCRValue retains the imported text and OCRStatus stays 1 for ordinary results as provenance; operator correction changes FieldValue and Status, preserving OCRValue. These two provenance columns are a standalone convention, not inferred writes by the original importer. Pause and completion use the existing Jet publication path. Import without --ocr-results continues to create blank pending fields. Multi-frame TIFFs share one document reference.

### Explicitly missing reference

Use `scan-02.tif||missing` only when an upstream process or a person has established that the reference is unavailable. This differs from an omitted/blank OCR result, which means recognition supplied no text and still permits manual correction from the scan. A missing flag cannot be inferred just from OCR failure. The app does not read the words on the image itself.

Explicitly missing references stay blank and pending. The document list shows **Reference missing**, the entry is read-only, and confirmation is disabled. The bridge rejects any attempted confirmation, including a correctly formatted number. Completion and export remain blocked until the missing document is resolved. Pause the batch for resolution; this checkpoint offers no override or invented replacement value. A verified corrected input can be imported as a new batch without the missing flag.

The standalone convention uses OCRStatus 2 for an explicit missing reference, OCRStatus 1 for ordinary OCR suggestions, and Status 1 for both pending cases. The flag survives Jet publication, reopen and document splitting. This is requested replacement behavior, not a recovered vendor status mapping. Previously imported batches are not retroactively classified; import a fresh batch with the explicit missing row to exercise the block.

`python -m datavalidation_app.test_missing_reference` checks disabled UI controls, backend rejection of blank/valid/invalid input, blocked completion, split inheritance and pause/reopen persistence. Its local demo files are under `.local/missing-reference-demo`.

Run `python -m unittest datavalidation_app.test_ocr_import -v` for result-file checks, `python -m datavalidation_app.test_ocr_legacy` for the opt-in SQL/Jet/Tk persistence test, and `python -m datavalidation_app.test_legacy --import-tiffs` for the existing importer regression.

No image recognition engine is installed or invoked by this feature. Connecting an actual OCR stage, field location, confidence thresholds and automated acceptance require a separate evidenced workflow and representative input/expected-output documents.
