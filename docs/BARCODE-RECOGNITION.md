# Barcode recognition and document boundaries

## What REA established

| Exact artifact | SHA-256 | MVID | REA member record |
| --- | --- | --- | --- |
| FourServiceLibraries.dll | `b32ca81e620fa04df81e356b56a64c6b7c1ee649bcdf952cccd0a833ca52aecb` | `6e5a3452-46ab-4813-9ac4-62eca9196daf` | `ev_f11c7f11a2c5fc055dbfcbaf41297265851d129746e292f47c4aa73e994720ba` |
| Impaginatore.exe | `afdbacd03f28584767a8fb555c3ebcba2d5cc1ee2a84e1fb28b84ecaebddfc7d` | `e1fcdab4-b9f4-48c3-9419-a348e6d7bcb7` | `ev_6e78d4d2d26a51b601e30c2d70e57593a8b957bdb97ff1596169a749466d4197` |
| DataValidation.exe | `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` | `d74808a9-03f2-4e3f-b101-c198aff91fa6` | `ev_7433488d5cd165e1b1c75f5fb2af378ccbb552da68dafd02425006eeb6e8a640` |
| Monitor.exe | `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4` | `3f7e6564-3aac-4f67-ac54-6f8b82373506` | `ev_1a5bb9feee2f07557d7e33118c607f7b1706649d68b5c82aaa006dfff5b08713` |

- **Decode barcode contents.** `FourService.BarcodeReading.ReadBarCodes` (`0x06000047`) takes an image path and a format list. It calls ZXing's `GenericMultipleBarcodeReader.decodeMultiple` at IL 530, stores result-point coordinates and appends decoded text at IL 907–912. The separate getters expose content (`0x06000044`) and points (`0x06000045`). The selected type's call edges do not connect these outputs to a document split.
- **Find barcode-bearing pages in the pagination editor.** `Impaginatore.FormMain.toolStripButtonFindBarcodes_Click` (`0x06000084`) calls `findBarcodes` (`0x06000085`), whose worker (`0x06000086`) traverses existing documents and pages and calls `HasImageBarcode_GD` (`0x060000af`) at IL 227. That helper loads the image, calls GdPicture's 1D scan and reads its barcode count. The results set the page's `hasBarcode` flag and refresh both lists. The drawing method (`0x0600006a`) reads that flag and accesses the barcode icon. The traced command shows detection and marking of pages in existing groups.
- **Save grouping separately.** The editor's save button (`0x0600006d`) calls `HandleSave` (`0x0600006e`), which reads list items and their group assignments and calls `SaveToMDB_ADODB`. The barcode search call path above has no corresponding save call or group assignment.
- **Entry points from Monitor and DataValidation.** Monitor's startup (`0x0600040d`) calls `RecuperaImpaginatore` (`0x0600048b`), which loads the `Impaginatore` literal. The **Impagina** menu (`0x060004aa`) passes the selected batch to `ImpaginaBatch` (`0x060004ac`). DataValidation loads `DIST_BARCODE` in `CreaNewDoc` (`0x0600033c`), where the retained C# reconstruction references the field control. This field reference alone gives no decoding or boundary rule.

## Reproduction and remaining evidence

The two new selected-type inspections completed without coverage issues using the locally pinned REA 6.10.1. Raw records remain under ignored `.local/evidence`. Reproduce with `inspect-managed-members --type FourService.BarcodeReading` on the indexed library and `inspect-managed-members --type Impaginatore.FormMain --type Impaginatore.ImageProcessing` on the indexed pagination executable. Use new evidence output paths if retaining another run.

The existing [demonstration notes](DEMO-WORKFLOW.md) show barcode-related fields, groups that span multiple pages, and configured external stages. They do not establish when a barcode creates a boundary or how a separator page is retained. The local checkout did not contain executable files under the expected BarcodeRecognition/RiconoscitoreBarcode or CodeReader names. That is a bounded local inventory result. Next, obtain the exact configured stage binaries and a redacted job rule with one expected input/output page mapping, then trace the decoder output into the function that writes the document IDs. This pass was static and did not run a recognizer or alter fixture data.
