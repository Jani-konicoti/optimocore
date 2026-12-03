# Monitor.exe findings

## 2 December standalone batch list and status-filter trace

Fresh REA selected-type record `ev_f5082b18c9fce9a50f8c2828d1842f3785a227d586b3601c8140985a0ffe5a96` has complete selected-type coverage for `ForService.frmMainMonitor`. It is bound to Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Complete raw evidence is ignored at `.local/evidence/monitor-status-list-2026-12-02.json`. Video 1's batch grid/status selector is the workflow reference (the local visual map identifies 06:00–07:00 and 42:00).

- `DBCaricaComboStati` (`0x06000417`) loads application-scoped STATUS definitions. REA anchors at IL 362/480 load the queries (string tokens `0x70009a74` and `0x70009b26`). The CIL-backed reconstruction fills the status list using Name, including a blank choice; the status-change dropdown separately uses MinPower.
- `SearchingBatch` (`0x0600041c`) loads `SELECT ` and ` FROM batches WITH (NOLOCK) ` at IL 2762/2773 (`0x7000b0f1`, `0x7000b101`). At IL 4109/7788 it loads the equality-filter fragments (`0x7000b2c7`, `0x7000b5a9`). The reconstruction ties these to trimmed `ComboBoxStati.Text` and combines application/other filters. At IL 8991 (`0x7000b64f`) a branch excludes three NASCOSTO variants. The row-version query is anchored at IL 9299 (`0x7000b75e`). `CercaBatch` (`0x0600041d`) orchestrates searching. These are static observations, not a new native vendor acceptance claim.

The standalone replacement adds a read-only SQL Monitor tab and `--monitor` entrypoint. Its fixed query projects IDBatch, Name, Customer, Job and Status. Optional, parameterized equality predicates combine the selected filters. Each filter offers an all-values choice. Options come from current SQL batches, with EXPORTED always offered even when empty. The UI shows stored SQL status values.

REA record `ev_b8ef6bbf95fa453fcfad3e4292f924afeb9a058aae0dd3aca6c47db85947042c` on the same SHA-256 and MVID anchors the separate job and customer equality fragments in `SearchingBatch` (`0x0600041c`). IL offsets 2403 and 2441 load tokens `0x7000b059` and `0x7000b073`. The customer branch reads `ComboBoxClienti` at IL 2447 (`0x06000567`). Other branches load equality fragments at IL 5961 and 9110 (`0x7000b445`, `0x7000b6f0`). Standalone **Client** and **Job** are independent selectors over the marked fixture's batch columns. They also accept typed exact values.

The same REA record anchors the batch ID contains search in `SearchingBatch` (`0x0600041c`). IL offsets 6658 and 8739 load the opening `IDBatch LIKE '%` fragments (`0x7000b503`, `0x7000b5f1`). Offsets 6669 and 8750 load the closing wildcard fragment (`0x7000af1d`). Standalone Monitor combines a parameterized `CHARINDEX` predicate with the other filters. This preserves substring matching and treats typed characters such as `%` literally.

The same record anchors date range SQL in `SearchingBatch` (`0x0600041c`). IL offsets 4051 and 5559 load the `ExportDate BETWEEN` and `InsDate BETWEEN` fragments (`0x7000b209`, `0x7000b3e3`). Both paths load an end-of-day suffix at IL offsets 4077 and 5585 (`0x7000b29b`). Standalone Monitor uses the stored UTC export date for the EXPORTED view and the stored insertion date for other views. It compares SQL calendar dates against both inclusive bounds and accepts either bound alone.

REA search-dialog record `ev_eee06774f23a94a39c8e03b75b3c15dae99b0945205ea4b773fc79bfbca7c3ca` covers the same Monitor SHA-256 and MVID. In `ForService.frmCercaBatch.Button1_Click` (`0x06000391`), offsets 113, 166, 447 and 464 load empty text for the date controls, and offset 587 clears the batch ID field via the following `set_Text` call. The standalone **Clear Filters** button resets all six visible filters and immediately reloads the unfiltered list.

The original Monitor's `frmMain_Load` (`0x06000413`) loads `MAXNUMBEROFBATCHESPERPAGE` at IL 1466 (`0x70008eda`). `SearchingBatch` (`0x0600041c`) reads `MaxNumBatchPerPagina` at IL 9335 and calls `set_PageSize` at IL 9350. `InitializeComponent` (`0x060004f1`) loads the page-size label at IL 26970 (`0x7001973f`), and `MaxNumBatchPerPagina_Leave` (`0x060004e6`) calls `CercaBatch` at IL 36. Standalone Monitor offers preset page sizes with 25 as the default and reruns the current search on page one after a size change. SQL applies all filters before paging, orders by unique batch ID, and fetches one extra row to determine whether Next is available.

REA record `ev_b8ef6bbf95fa453fcfad3e4292f924afeb9a058aae0dd3aca6c47db85947042c` identifies header-driven sorting in `DataGridViewMain_ColumnHeaderMouseClick` (`0x06000477`). It reads the clicked column at IL 511, applies `set_Sort` at IL 542 and loads ASC and DESC from `0x70013333` and `0x70013379`. Standalone Monitor applies the selected Batch ID direction to the complete filtered SQL result before pagination. The initial order is ascending.

The fixture Monitor lists rows from the marked isolated database, including source 1001, with read-only controls. Vendor role/area scoping and hidden-status exclusions remain outside the fixture contract. SQL uses normal reads. The export log viewer loads the batch's local JSON, and the PDF selector opens generated filenames within its export directory. Missing or unreadable exports show a message. EXPORTED and the JSON/PDF export contract are standalone fixture behavior.

## Identity and evidence

- Version 3.4.9.73; x86, 32-bit required, CIL, .NET Framework 4.0.
- SHA-256: `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`.
- MVID: `3f7e6564-3aac-4f67-ac54-6f8b82373506`.
- Artifact record: `ev_e11b4320d2a0c030b6d241b77b5fbc69f4c13a76b1277a6ad3fb8a65402332a6`.
- Complete members: `ev_4e51ab46f0132b3de6f7c3e625f039f23c824038af9a8e09fab2b7f3b0dd498c`.
- REA inventories 86 types, 2,604 methods, 51,577 direct static call sites, and 3,560 user-string literals. Metadata/member coverage is complete under the parser's contract; unresolved definition rows are empty. This is not complete behavioral coverage or resolved indirect calls.
- C# reconstruction exported locally under `.local/decompiled/Monitor`; 64 `.cs` files were present at inspection. No reconstructed project was compiled.

## Startup and feature map

The entry token is `0x06000006`, `ForService.My.MyApplication.Main`. Its `OnCreateMainForm` selects `frmMainMonitor` through the Visual Basic application framework. `frmMain_Load` is `0x06000413`; `frmLogin.Login` is a separate user-authentication path. Original login credentials were neither submitted nor changed.

Static metadata, call sites, resources, and decompiler output support this feature map:

| Area | Code anchors | Evidence boundary |
|---|---|---|
| Batch search and listing | `SearchingBatch`, `CercaBatch` (`0x0600041d`), `frmCercaBatch`, `frmFilter` | UI handlers and static calls; no live search performed |
| Status, priority, assignment | `CambiaStatoBatch` (`0x06000438`), `frmCambiaPriorita`, `frmAssegnaBatch` | SQL/update code present; database effects untested |
| Export | `ExportaBatch` (`0x06000449`), `EsportaGrigliaInExcel`, `EsportaGrigliaInCsv`, `EsportaTabulato` | Several export paths exist; output parity untested |
| Locking and duplication | `SbloccaBatch` (`0x06000462`), `BatchLocked`, `DuplicaBatch` (`0x060004e9`) | SQL references BATCHES; duplication also references Applications |
| Document/image work | `frmModificaBatch`, `frmModificaBatchImmagine`, `frmImportImage`, `frmImageCrop`, `frmScan` | Forms/resources and managed image-processing calls present |
| Operations and reporting | `frmProcessiServer`, `frmLaunciaProcesso`, `frmProduttivita`, `frmStatistiche`, `frmHistory` | Existence and code paths established; services/data untested |

The main form has 833 declared methods, including generated control accessors. Method counts should not be interpreted as a count of product features.

## Dependencies and gaps

The main form contains SQL Server, Oracle, and OleDb code. Packaged `.4db` templates have Jet database headers, so their extension does not establish a custom storage engine. Document processing also uses GdPicture.NET.9 and FourService libraries; see DEPENDENCIES.md.

No `frmLicenseDialog` appears in the complete Monitor type inventory. That bounded observation does not establish that Monitor or its third-party components require no license.

Monitor was subsequently launched against the synthetic local fixture and displayed its shell and login dialog without an application error. See FIXTURE.md and fixture-startup-results.json. No user login was submitted and no batch mutation, export, scanning, external process, mail delivery, or reporting workflow has been accepted. Next useful runtime slice: extend the fixture for profiles/batches, log in with a synthetic user, open the batch list, apply one filter, and compare the displayed rows with the fixture. Then test one reversible status change and its history.
