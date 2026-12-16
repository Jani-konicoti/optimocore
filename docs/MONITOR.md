# Monitor.exe findings

## Stored document, page and image counts

The shared list/export projection reads `dbo.Batches.NDoc AS documents`, `NPag AS pages` and `NImg AS images`. The grid labels them Documents, Pages and Images; filtered CSV includes the same three columns after SQL status. Values remain separate. Filtering, SQL pagination and Batch ID sort behavior are unchanged. Read-only export still reads all applied-filter matches, not just the page or selected row.

The exact-build reference is retained complete record `ev_7a7e2f047c04b862b1af509eb0c38996d0ea641456842eb86952ba7ca2142024` for Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `ToolStripButtonBatchEsporta_Click` (`0x06000437`) references the count fields at IL 9569/9587/9605. The binary hash was rechecked for this implementation. See the separate [batch recount command](#original-batch-recount-command) for its selection and write behavior.

`test_monitor_batch_export_legacy` compares each grid row across three pages in both sort directions and all CSV counts against a separate marked-fixture SQL connection in `Read-MonitorCounts.ps1`. Seeded count values deliberately differ. It preserves full read-only SQL/file fingerprints and removes its nine marked rows. On grouped clone **25797217**, a working split left stored counts `(2,3,3)` until pause, then published `(3,3,3)` and three Jet documents. TIFF hashes and page/image totals stayed unchanged; refreshed grid/CSV matched SQL without further writes. Source 1001 matched. Ignored result: `.local/evidence/monitor-counts.json`.

## Selected batch totals

Standalone Monitor sums the stored `NDoc`, `NPag`, and `NImg` values independently for the selected rows on the current page. The summary updates as selection changes and keeps the selection for rows still visible after a refresh. It uses the grid's loaded SQL values. Refresh the grid to pick up newer published counts. With no selected rows, the summary prompts for a selection. Explorer, history, and other single-batch actions require one selected row. Filtered CSV export still covers every matching row across all pages.

## Original batch recount command

**Conteggia totali batch** processes the rows selected in `DataGridViewMain`. It recounts one selected batch at a time from that row's batch data file and can write the results back to that batch. A fully selected grid would run the operation for all its selected rows. The handler obtains its worklist from the selection, independently of the grid's filter and sort settings.

Complete REA managed-member record `ev_b447855f79532a33bdd362ea1918ed9a34ea1bfed3ac4579b41931a463e475ed` covers `ForService.frmMainMonitor` on Monitor **3.4.9.73**, SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Reproduce with `inspect_managed_members` for the indexed executable and `type_names: ["ForService.frmMainMonitor"]`, then export the retained evidence. The retained handler has all 649 decoded instructions. The local record is `.local/evidence/monitor-totals-scope-430232b.rea.json`.

| Question | Build-local anchors |
| --- | --- |
| What establishes the worklist? | `ConteggiaTotaliBatchToolStripMenuItem_Click` (`0x060004d8`) calls `get_SelectedRows` at IL 46 and `get_Count` at 51, then subtracts one at 57. It indexes `SelectedRows` at IL 281 and again in the per-row paths, increments at IL 2099, and checks the loop bound at IL 2085. |
| What happens when selection is empty? | A count of zero leaves the inclusive upper bound at `-1`. The loop check at IL 2085 skips the recount and SQL update. The exit path still calls `UpdateRowVersion` (`0x06000411`) at IL 2062. The same handler behavior applies if the filters yield no rows and the grid has no selection. |
| What does it read and persist? | Within the row loop it checks `BatchLocked` (`0x060004ce`) at IL 475, checks `Data.mdb`/`Data.4db` availability, and branches to `ConteggiaTotali` (`0x060004d9`, IL 1023/1745) or `ConteggiaTotaliStandard` (`0x060004da`, IL 1519/1891). Its update path constructs `UPDATE BATCHES` at IL 1088 with the selected `IDBATCH` predicate at IL 1344, then calls `EseguiSQL` (`0x0600049a`) at IL 1413. `EseguiSQL` calls `ExecuteNonQuery` at IL 253. |
| What does the UI gate check? | The menu's `Visible` setter is called from `AbilitaFunzioni` (`0x0600045b`) at IL 2433. The reconstructed code associates visibility with `UtenteCorrente.Abilitazione == 9`. |

The update includes `nrec`, `nimg`, `ndoc`, `npag` and `tipologia1`. This specific path supplies `TotaleFileInseriti` to both `nimg` and `npag` at IL 1119/1163. The selection and empty-loop conclusions were checked against the REA CIL and the branch table in the hash-matched method bytes. The vendor executable was inspected statically. Native menu behavior, helper outcomes on every file variant and database effects still need isolated runtime evidence.


## Publishing a Document subtype change

**Edit Document subtype** is available in **Explore batch** on an unlocked disposable READY or PAUSED batch with the supported reference/type/subtype job. The selected document must have one confirmed, published Document type and a matching subtype row. The dropdown shows only choices declared for that type. The write reloads the job rules and the saved parent before accepting a choice, and uses the existing permissions, reviewer/site, row-version, lock, unpublished-work and staged-publication protections.

A changed subtype becomes pending review. Its parent, other fields and the batch status stay as saved. Monitor records one `MODIFICA CAMPO` audit entry naming the edited field. Confirm the subtype in DataValidation before completing and exporting the batch. Run `python -m datavalidation_app.test_monitor_document_subtype_legacy` to reproduce the fixture workflow.

## Publishing a Document type change

Complete selected-type REA record `ev_523f8a6b923ce01964fea79d0ffa37af689e96cf1c235006e2b2896884025eb8` covers `ForService.frmModificaBatch` in Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `CreaCampo` (`0x06000896`) references `List` at IL 3376 and calls `CaricaTendina` at IL 7142. `CaricaTendina` (`0x06000827`) reads `List` at IL 387 and calls `Split` at IL 1702 and 2379. `CambiaTipoDocumento` (`0x06000869`) calls `SalvaValoreCampo` at IL 424. The latter reaches `ScriviTuttiICampiSuDB` at IL 660 (`0x06000899`). Reproduce on the indexed build with the pinned REA CLI using `inspect-managed-members --type ForService.frmModificaBatch --json`. These are static observations of list editing and persistence. The standalone dependency mapping and its re-review semantics are fixture rules.

**Edit Document type** is enabled for the isolated reference/type/subtype job on an unlocked READY or PAUSED batch. The editor accepts one required literal parent and one supported declarative `DEPENDENT` child. The server rechecks the job definition, choice, permissions, reviewer/site authorization, row version, lock and unpublished work. A changed type becomes pending. An incompatible saved subtype is cleared and marked pending in the same staged Jet transaction. Compatible subtypes keep their saved values and statuses. A successful publication produces one `MODIFICA CAMPO` entry naming the document and field, with a subtype-reset marker when applicable. Publication uses the existing backup/rollback path. The workflow status is preserved through the edit.

Monitor shows the stored subtype status. DataValidation's review projection treats the subtype as pending until the edited parent is confirmed. After that confirmation, a compatible subtype resumes its prior confirmed state, while a cleared subtype requires a new selection.

## Publishing the shared batch note

Fresh complete selected-type REA record **ev_4a8a4a661ffa5cfd12afc0a1a014ae9f693decc3e50b278961b1a79cdafe6d61** covers `ForService.frmModificaBatch` on Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `SalvaValoreCampo` (`0x06000899`) calls `ScriviTuttiICampiSuDB` (`0x060008a2`) at IL 660; that method calls `ScriviCampoSuDB` (`0x060008a3`) at IL 296 and references BatchField at IL 448. The writer reads BatchField and DocField at IL 297/415 and includes FieldValue update fragments at IL 2637/2776/2930/3083. These anchors establish distinct scope concepts in the original writer; they do not establish the standalone row-zero storage convention or runtime parity. The original hash matched before and after static inspection; no vendor executable ran.

The standalone **Edit shared note** reuses the document-note permission, reviewer/site, lock, row-version and unpublished-work checks and staged publication. It accepts only the existing plain required `BATCH_NOTE` definition, with no source, format, list, case conversion, fixed length or hooks. The request uses document 0 and must match exactly one `RecNum=0, IDDoc=0` row and the configured field ID/name. Document-note requests retain positive document IDs; the server rejects scope/ID confusion. The one shared value becomes pending without changing any document field. It appears in each document's review through the existing shared-field mapping, so DataValidation must confirm it before completion.

Monitor preserves the selected document, displays the Shared batch fields tab after publishing, advances the SQL row version, and records one `MODIFICA CAMPO` event with `Batch / BATCH_NOTE` (no note contents). A no-op/cancel produces no write. Source 1001, DONE/EXPORTED and unsupported fields remain protected. Publication retains the existing backups; process interruption between Jet replacement and SQL commit can still require backup recovery. This does not add a distributed SQL/Jet transaction.

`test_monitor_shared_note_legacy` passed final batch **15303590** through EXPORTED: wrong scope/field/permission and invalid text, locks, post-unlock unpublished work, no-op/cancel, blocked replacement rollback, stale requests, shared Unicode text, preserved document selection and fields, one pending shared row, confirmation gating, fresh acquisition, completion, two PDFs and one audit. The first extended run **68177400** reached DONE but its test incorrectly expected null rather than the existing empty-object metadata for disabled edits; it is not the final acceptance batch. Source 1001 fingerprints matched on the final run.


## Publishing one document note

In Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`, REA record `ev_a7bafc3a8af290caee7f2d2ee181b362b89df131782bc87885ebf5c86cae1553` shows `VisualizzaProfilo` (`0x0600040e`) loading `MONITOREDITBATCHFIELD` and `MONITOREDITBATCHDATA` at IL 4428 and 5931. `ModificaBatch` (`0x06000445`) reads `EditBatchData` at IL 7. The separate editor record `ev_8f347c99b5b013837563576e573c29c6db6023d16b1dc6c8e286227333ea5ea2` identifies `frmModificaBatch.SalvaValoreCampo` (`0x06000899`). These are static coordinates for the original feature.

Standalone Monitor **Edit document note** supports one plain required `DOCUMENT_NOTE` on an unlocked disposable READY or PAUSED batch. The bridge checks the snapshot row version, Monitor data/field permissions, job area and any reviewer assignment or line restrictions. It rejects a working copy that differs from the published one. The editor uses the same one-line text validator as DataValidation. A successful edit publishes a staged Jet copy with one field pending review, advances the SQL row version, and records one `MODIFICA CAMPO` audit entry without copying the note into the audit. The batch's workflow status is preserved.

Publication uses the fixture's staged file replacement pattern and keeps the prior published MDB as a backup. An existing redundant working copy is retained as a separate backup so the next review starts from the new published copy. If publishing fails before the SQL transaction commits, the bridge restores the previous files. A process interruption across the file replacement and SQL commit can require the retained backup. Run `python -m datavalidation_app.test_monitor_edit_field_legacy` for fixture acceptance.

## Storici priority archive

Exact-build Monitor record `ev_1a5bb9feee2f07557d7e33118c607f7b1706649d68b5c82aaa006dfff5b08713` covers SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `DBCaricaComboApplicazioni` (`0x06000419`) includes custom archive sources. `DBCaricaComboCampiStoriciEsterni` (`0x06000415`) resolves the selected source. `ButtonRicercaStorico_Click` (`0x06000479`) loads the historical rows. The earlier native check exercised **REA Batch Priority Audit** and exported its two rows. [Native acceptance](HANDOFF.md#25-november-checkpoint--storici-priority-audit-job)

Standalone Monitor's **Storici** searches the existing `dbo.ReaBatchPriorityHistory` view inherited by the marked SQL/Jet fixture. The fixed query is scoped to `REA-BATCH-001` and `CAMBIA PRIORITA`. Both dates and the exact actor filter are optional. Dates are inclusive and apply to the recorded SQL time. The table and CSV show batch ID, activity, user, recorded time, and status. This source records status alongside the priority operation. It has no old or new priority columns. The CSV uses the standalone comma-delimited format with ISO timestamps, supports all displayed rows or a selection, and reuses the Sessions file protections. The two original fixture rows match the retained native CSV at its one-second timestamp precision.

## Sessions search and CSV

Existing REA record `ev_1a5bb9feee2f07557d7e33118c607f7b1706649d68b5c82aaa006dfff5b08713` covers Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Its `btnCercaSessioni_Click` (`0x060004b8`) reads process, user, start/end, line and duration from Operations. The earlier native checkpoint verifies finding sessions and exporting a selection in the isolated candidate. [Original Sessions checks](HANDOFF.md#25-november-checkpoint--sessions-csv-diagnosis-and-candidate)

Standalone **Sessions** reads `SESSIONE` entries from the marked fixture using inclusive SQL start dates and optional exact user/line filters. It exports the displayed results or selected rows to a new UTF-8 CSV. Start and end times use stored SQL time and durations use seconds. Export does not overwrite an existing CSV. Spreadsheet formula-like values are escaped. Fixture acceptance is available through `test_monitor_sessions_legacy`.

## Batch status history

Two complete static REA records cover Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Entry record `ev_72788275377ef12d9e37859e7cda09798244e05a3647539c405d77931e75d187` shows `frmModificaBatch.ButtonHistory_Click` (`0x06000829`) passing the batch name and working path at IL 12–17 and 71–76, then opening the dialog at IL 106. Reader record `ev_a7bafc3a8af290caee7f2d2ee181b362b89df131782bc87885ebf5c86cae1553` shows `frmHistory_Shown` (`0x06000409`) issuing `SELECT * FROM History;` at IL 55–60 and binding the result at IL 88. `EseguiOleSql` (`0x0600040a`) uses an OleDb adapter, fills the data at IL 310, and references the batch editor connection at IL 359–374 and 463–478. This is the native Jet batch history reader. Reproduce both records using the pinned REA CLI's `inspect-managed-members` on the exact-hash Monitor with `--type ForService.frmModificaBatch` and, separately, `--type ForService.frmHistory --type ForService.frmMainMonitor`.

Standalone **Batch history** projects the verified Jet columns `Operation`, `TimeStamp`, `Station` and `User` from the local `History` table in the selected batch's published `Data.mdb`. It opens Jet in read mode, displays newest timestamps first in stored Jet time, and rechecks the SQL row version before returning the snapshot. A batch with an empty table and a batch without a local table have distinct empty states. While a reviewer holds a batch, the view still reads the published copy. Test with `python -m datavalidation_app.test_monitor_batch_history_legacy`.

The same reader record shows the separate manual-status SQL audit. `CambiaStatoBatch` (`0x06000438`) calls `LogDB` with `MONITOR` and `CAMBIA STATO` at IL 4581–4593. `LogDB` (`0x060004b1`) reads `DateTime.Now` at IL 1 and includes `IDBatch`, `Activity`, `Status`, `UserName`, `TimeStampOp`, and `Notes` in its Operations insert at IL 779. The vendor history screen and its SQL audit writer were traced statically.

Standalone **Status history** uses the selected batch and application to read the fixture's `MONITOR` / `CAMBIA STATO` transitions from SQL Operations. It shows the stored actor, old status, destination decoded from the standalone writer's `OLD -> NEW` notes, and SQL timestamp without a timezone conversion. The result is newest first, with operation ID breaking timestamp ties. It can open while the batch is locked and needs no Jet files. The fixture test checks both directions of a status change, excludes a priority event and a second batch, and compares SQL and file fingerprints before and after viewing.

## Profile-filtered status destinations

Complete static REA record `ev_c94fdc7e713acd506ab41a1155241d2344b7faf7b7649898029488c8215296cf` covers `ForService.frmMainMonitor` and `ForService.frmCambiaStato` on Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. The original hash matched before and after inspection. `VisualizzaProfilo` (`0x0600040e`) loads `MONITORCHANGESTATUS` at IL 5761 and calls `DBCaricaComboStati` at IL 7207. `DBCaricaComboStati` (`0x06000417`) loads the application-scoped status query at IL 362. It loads the current user and profile power at IL 1757 and 1762, reads `MinPower` at IL 1774, compares power at IL 1785 and adds the allowed name to the dialog at IL 1853. The `frmCambiaStato_Shown` handler (`0x060003ff`) focuses the existing combo at IL 69 and sets its text at IL 101. The host fills the combo during profile setup.

In standalone Monitor, **Load allowed statuses** authenticates against the existing fixture status permissions before the server returns the selected job's authorized destinations. Listing and submitting use the same effective-profile lookup and destination predicate. Submission performs a fresh lookup in its own transaction and rechecks the selected row version, both lock fields and the published/working Jet hashes. The list request is read-only. A canceled dialog, same-status submission, or rejected write produces no status audit.

To reproduce the static record, use the pinned REA CLI with `inspect-managed-members` on the indexed `Monitor.exe`, selecting `--type ForService.frmMainMonitor --type ForService.frmCambiaStato --json`. Compare the input hash before and after inspection, confirm the selected-type MVID and coverage, and keep the raw record under `.local/evidence`.

## Manual batch status changes

Complete selected-type REA record `ev_f92c22d0283c0727046f67a5ed14209bf11c2b31a3d720bd65be3a094e77fa9c` covers `ForService.frmMainMonitor` and `ForService.frmCambiaStato` in Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. The inspected input hash matched the indexed build. `VisualizzaProfilo` (`0x0600040e`) loads `MONITORCHANGESTATUS` at IL 5761. `DBCaricaComboStati` (`0x06000417`) loads the application-scoped Status query at IL 362, reads `Name` at IL 1416–1833 and `MinPower` at IL 1774, and adds a destination only when the current profile power meets that minimum. `frmCambiaStato.ButtonOk_Click` (`0x060003fe`) writes the selected text to `frmMainMonitor.Nuovo_Stato` at IL 281.

`CambiaStatoBatch` (`0x06000438`) calls `BatchLocked` at IL 903 before showing the dialog. Its SQL Server path loads the per-batch update and row-version predicate at IL 3793–3832 and binds `@RowVersion` at IL 4183. A successful row writes `CAMBIA STATO` through `LogDB` at IL 4586–4593, using the selected row's prior status and the effective destination. Failed/missing row-version branches also log error notes under the same activity at IL 5169–5278. `BEFOREUPDATESTATUS` and `AFTERUPDATESTATUS` hooks appear at IL 3981–3986 and 5043–5048 and can alter the effective destination. The native method also contains multi-selection and non-SQL branches. These are static observations; the vendor executable was not run in this pass.

Standalone Monitor implements only the evidenced, bounded SQL-fixture slice: one unlocked disposable batch, one configured Status row whose `MinPower` does not exceed the authenticated profile's `Power`, and the displayed row version. It requires the fixture's existing dual user/profile status permission, protects source 1001, rejects a differing unpublished working MDB, commits the status and one old-to-new `CAMBIA STATO` audit together, and treats an identical destination as a no-op. It does not run vendor status hooks, apply the `plurima.cfg` note special case, or update multiple batches. The unpublished-copy check is a stricter fixture recovery guardrail, not a native-parity claim.

`python -m datavalidation_app.test_monitor_status_legacy` passed on final disposable batch **63678068**. It denied a profile without status permission and an unconfigured destination, rejected source 1001, rejected a stale selection after reviewer assignment, changed `READY` to `PAUSED` through the Tk dialog, and created exactly one audit event with `READY -> PAUSED`. The assigned reviewer acquired the batch and saved unpublished `1234`; status changes failed both while locked and after unlock while the working copy differed. Existing resume then recovered the working MDB; the reviewer published and completed `1234` / `5678` at `DONE`. The source 1001 fingerprint was unchanged.

## Site / line batch filter

Complete static record `ev_e842f63cb18a6f62d6f9e723686bd684dee43e3eebdba906716a8fe20b75f4a0` covers Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4` and MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `CaricaComboSedi` (`0x06000458`) reads `Lines.Description` at IL 129 and applies an area predicate at IL 347. It reaches the search toolbar's `ComboBoxSedi` at IL 1643. `SearchingBatch` (`0x0600041c`) reads that selector at IL 3735 and 4688, compares its text with empty text at IL 3745 and 4698, and includes equality predicates on `DestLine` at IL 1677, 2036, 4241 and 6305. The reconstructed control flow skips the site predicate for an empty toolbar selection. Reproduce these anchors with `python scripts/Trace-MonitorSiteFilter.py`.

Standalone Monitor lists the configured lines from the marked fixture catalog. **All sites / lines** omits the destination predicate. A selected line applies parameterized SQL equality to the stored `DestLine`. The standalone **Unassigned** choice filters for empty or NULL destinations. The site filter combines with the existing criteria and uses their paging and sorting path. The fixture listing continues to use its existing read scope. Routing, reviewer eligibility and recovery still use their existing checks.

## Site / line reassignment continuation

Complete selected-type REA record **ev_304120ad81fef674e2dc735698021b1b8f7a53d05193cde8b855be738c6f4e1d** covers `ForService.frmAssegnaBatch` and `ForService.frmMainMonitor`, Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Input hash matched before/after inspection. `CaricaComboSedi` (`0x06000458`) loads `Lines.Description` at IL 129, filters by `IDAREA` at IL 347 and reads the selected profile's `LINE` at IL 560. `CaricaComboUtenti` (`0x06000457`) filters profiles by `line` at IL 346. `VisualizzaProfilo` (`0x0600040e`) reads `MONITORASSIGNBATCHLINE` at IL 1946. `AssegnaSedeUtente` (`0x06000476`) includes `DESTLINE` at IL 2085 and the `DESTUSER` update at IL 2652, with `ASSEGNA BATCH` at IL 864. The dialog labels the destination Sede. There is no evidence here for a second independent site column.

The standalone **Assign site/line** control uses the current job area's Lines catalog, filters eligible active/datetime-valid DataValidation reviewers by profile Line, and commits DestLine/DestUser plus one ASSEGNA BATCH event together. The UI shows the stored destination. Server checks require both user and profile site/line permissions; a profile constrained to a line can route only to that line. Any reviewer change also requires the separate reviewer-assignment permission. Unknown destinations, wrong-line reviewers, stale row versions, locks and protected source 1001 are rejected. A no-op creates no audit event. Clearing is explicit. A site-level assignment without an individual assignee still requires a matching reviewer's credentials at acquire/reopen. Canonical usernames own the resulting review lock. Existing reviewer-only assignment respects the saved destination too.

These are fixture guardrails and stricter lock/stale checks, not claims of identical vendor access control: the original includes broader area/application mappings, ImageHighlighter eligibility and multi-selection. The isolated implementation supports one disposable batch and direct job-area membership. Authentication uses the current synthetic fixture schema only; production authentication and complete visual parity are separate.


## Reassigning a batch

Complete REA evidence `ev_6660c1ebf4fb03ec0e9a3dcca006dd1313e498ba572ac28d631ac7651cff8f1d` covers `ForService.frmAssegnaBatch` and `ForService.frmMainMonitor` in Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. `VisualizzaProfilo` (`0x0600040e`) loads `MONITORASSIGNBATCH` at IL 2948 and the separate line permission at IL 1946. `CaricaComboUtenti` (`0x06000457`) reads active users and dated profile memberships for eligible areas and sites. At IL 267 it includes DataValidation or ImageHighlighter profiles.

`AbilitaFunzioni` (`0x0600045b`, assignment button at IL 3046) enables the control when a row is selected and the operator has user or line assignment permission. `AssegnaSedeUtente` (`0x06000476`) checks each selected row with `CheckRowVersion` at IL 197, reads the assignment dialog at IL 1321, and constructs the `DestUser` update at IL 2652. The separate `DestLine` clause appears at IL 2085. It logs `ASSEGNA BATCH` at IL 864–919. The traced setter only filters its update by selected IDs. Its path and row-version helper contain no explicit lock predicate.

Standalone Monitor supports user assignment and clearing for an unlocked disposable batch. It verifies the acting user's current Monitor assignment permission and the target reviewer's active DataValidation profile for the job's area. It rechecks the row version and both lock fields in the update, and records one audit event in the same transaction. Changing the assignee preserves SQL status and both Jet copies. DataValidation requires the assigned fixture account to acquire or reopen the batch. Site/line routing is covered by the continuation below. Vendor ImageHighlighter-only routing remains outside this implementation.

## Priority changes on the isolated fixture

Fresh complete REA records bind the priority dialog and main form to Monitor SHA-256 `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4` and MVID `3f7e6564-3aac-4f67-ac54-6f8b82373506`. Dialog record `ev_1f90a82cb2bcac719da5f6d923c634803a9a64be93b133f2600a07a7c8b178dd` shows the values 0 through 9 in `frmCambiaPriorita.InitializeComponent` (`0x060003e6`, IL 2131–2204). Main-form record `ev_e48cdac7012493920855f069c28ceab9d41f9a71a8ebd48a89b39ca4cf9ab401` shows `MONITORBATCHCHANGEPRIORITY` in `VisualizzaProfilo` (`0x0600040e`, IL 4628). The priority handler (`0x0600043b`) loads `CAMBIA PRIORITA` at IL 932, calls `LogDB` at IL 942, and loads the batch update at IL 1058. The observed update filters by selected batch ID.

Standalone Monitor changes one selected, unlocked disposable batch. It checks the fixture username and password, active and dated profile membership, user and profile priority permissions, and the job's area. It also checks the displayed SQL row version. A real change and its `dbo.Operations` audit row commit together. A repeated identical value generates no audit row.

## Unlock and resume on the isolated fixture

In the same exact-build Monitor record, `VisualizzaProfilo` (`0x0600040e`) loads `MONITORBATCHUNLOCK` at IL 3905. `SbloccaBatch` (`0x06000462`) clears `LockUser`, `LockStation` and `ProcessorId` at IL 234 and logs `SBLOCCO BATCH` at IL 529–539. The SQL leaves status and the Jet files as they were.

DataValidation evidence `ev_5441224590212bb1493b2cee9fc2323a052dd77c53ecd590f478532e87703362` uses SHA-256 `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0` and MVID `d74808a9-03f2-4e3f-b101-c198aff91fa6`. `CercaBatchDaLavorare` (`0x060002e0`) builds its unlocked queue from `StatusStart` and `StatusEndInt` (IL 1268, 1464 and 1543). It does not make a cleared active status eligible on its own. The Open handler (`0x060002e1`, IL 1151 and 1163) calls the separate `RecuperoBatchLocali` routine. That routine enumerates station-local data files (IL 123), compares dates (IL 1283–1296), and can back up the older server data file and promote the newer local one (IL 1396 and 1488). `CopiaFileDatiInLocale` (`0x060002c5`, IL 622) can also request an application restart to recover a batch already worked on the station. These findings come from static inspection.

The standalone version provides an explicit **Resume batch** path after unlock. Monitor releases the lock and records the audit in one SQL transaction. DataValidation claims the unlocked active batch using its existing working MDB and rejects a missing or unreadable copy. The new SQL row version identifies the acquisition and blocks edits from the previous reviewer. The published file changes when the resumed reviewer pauses or completes. This recovery flow is specific to the standalone fixture.

## 9 December read-only job inspector

The standalone **Inspect job** action reads the selected fixture batch's application association and SQL field, process and status definitions. **Explore batch** continues to read saved values. The inspector accepts the protected source or an app-created batch, and opens without Jet. Field defaults and transition states are displayed as configured. An empty status catalog stays empty even when a process defines destination strings. Process parameters and field hooks are represented by presence flags. The inspector performs no acquire, write, unlock, permission inference or launch.

Selecting a numeric field shows the SQL `Decimals` and `DecimalSeparator` settings with its other definition metadata. The numeric workflow integration checks both the inspector rows and an unchanged fingerprint of the fixture SQL tables, source files and selected batch files across inspection.

The supplied executables were hash-checked before and after a pinned REA 6.10.1 selected-type trace. All three module IDs and declaring types matched. These anchors identify the reference reads and labels.

| Supplied build | SHA-256 and MVID | REA record and method anchors |
|---|---|---|
| Monitor 3.4.9.73 | `ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`, `3f7e6564-3aac-4f67-ac54-6f8b82373506` | `ev_28e43ca4668bbfe17ee46e331a46b60e32d55655322f00ab079a404585066c3d`. `ForService.frmModificaBatch.CaricaDefinizioniCampi` (`0x0600086a`, Fields at IL 173) and `CaricaStati` (`0x06000807`, Process at IL 275). |
| DataValidation 3.4.9.76 | `bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0`, `d74808a9-03f2-4e3f-b101-c198aff91fa6` | `ev_042ba0e0b9e3e59698fdbb3153a1d8510c1f947f3ea4cbbb62212eb0134cf046`. `ForService.frmMainDV.CaricaDefinizioniCampi` (`0x06000289`, Fields at IL 78) and `CaricaStati` (`0x0600028c`, Process at IL 1536 and alternate start at IL 994). |
| Configurator 3.4.9.37 | `7b639c578ccc9695feefb16c0540faff39f412c96d4e71e8725f48bfb079cdbf`, `ee4aea41-8278-420f-aafc-64505f150e09` | `ev_330e644359b70456cb7205e27b606745b13debd55f4ed890b252240b1a155b9c`. `Configurator.frmMainConfigurator.VisualizzaCampo` (`0x06000388`, BatchField/DocField at IL 2707/2889). `CaricaDatiProcesso` (`0x06000376`) exposes the interruption, successful/error completion, unexpected-exit and forced-exit controls. |

Raw REA records are retained under ignored `.local/evidence/rea-job-inspector-*.json`. The standalone check uses real fixture SQL and Tk actions. It does not execute vendor forms or prove vendor scheduling or profile permissions.

## 9 December read-only standalone batch explorer

The **Explore batch** action opens a published snapshot for the selected Monitor row. A document/page tree drives a saved-field table and TIFF-frame preview; a separate tab displays shared batch fields once. List/date values are displayed as stored, with configured type/format metadata and raw status codes. Fixture status 0 is labeled Confirmed and 1 Pending; other codes and NULL remain visible rather than being revalidated. Saved OCR occurrences navigate to their associated source frames and optionally draw the retained word rectangle. No OCR rerun or field correction happens in this view.

`monitor-batch` is a separate bridge action, dispatched before the validation/acquire path. [Read-MonitorBatch.ps1](../scripts/Read-MonitorBatch.ps1) uses normal parameterized SQL reads and Jet `Mode=Read` against published `Data.mdb`. It does not create batch folders, use update-lock hints, acquire/release a batch, execute field scripts, edit Jet, append history or create exports. It checks the SQL rowversion again after loading and asks for refresh if publication changed. Actively locked batches show an explicit published-snapshot warning and ignore working MDBs. Scope is the marked loopback fixture's source 1001 and app-created clones/imports; role/area rules for production remain unimplemented.

The read projection reuses the existing Jet page-order reader and OCR-sidecar application. [scan_pages.py](../datavalidation_app/scan_pages.py) supplies the common review/explorer TIFF-frame and saved-order mapping. Explicit split/regroup keys retain their source scan identities: copied split field rows do not create new OCR scan IDs. Missing TIFFs keep a selectable page and fields, while missing local published Jet files report a load error. Empty batches show an empty-state message. Monitor filters, pagination, sort and export-log actions remain available.

### Exact supplied-build trace

Fresh complete selected-type REA record **`ev_523f8a6b923ce01964fea79d0ffa37af689e96cf1c235006e2b2896884025eb8`** verifies `ForService.frmModificaBatch` against Monitor SHA-256 **`ac86a5241b0fdd4f13e4584f44d66a8693b40f2d684f5541baca9fb9c9c102d4`**, MVID **`3f7e6564-3aac-4f67-ac54-6f8b82373506`**. Declaring type and all three handoff tokens matched before interpretation; raw evidence is ignored at `.local/evidence/monitor-explorer-members-2026-12-09.json`.

| Method | CIL observation and boundary |
|---|---|
| `CaricaTREEListBoxImmagini` (`0x0600081b`) | Tree-node access at IL 799/1306; the `TipoDocumento` selection at IL 336 is a reference-job detail. **IL 1324 loads an `UPDATE Batches SET NDoc` statement** (`0x7001f80d`): invoking this native loader is not a safe read-only implementation. |
| `CaricaDocumento` (`0x06000822`) | Calls `ApriImmagine` (`0x06000824`) at IL 130 and `CaricaRecord` (`0x0600089c`) at IL 195. This separates the scan and stored-field parts of the view. |
| `CaricaDefinizioniCampi` (`0x0600086a`) | IL 173 loads the application-scoped Fields SELECT; IL 184 loads `ORDER BY IDDocument, Serial`. No job rules were inferred from labels. |
| `CaricaRecord` (`0x0600089c`) | IL 925 loads a SELECT of `FieldName, FieldValue, Status, OcrValue` by `recnum`. It also references record/document hook names, so the replacement displays stored data without invoking the vendor method or hooks. |
| `ApriImmagine` (`0x06000824`) | GdPicture file-image reads at IL 101/1162 establish the image-view branch; the standalone viewer uses Pillow on the saved TIFF/frame mapping. |

Reproduce with `python scripts/Trace-MonitorExplorer.py` after README tool/input setup, or pass `--reuse` with the retained complete local record. The script checks the indexed hash, MVID, declaring types, tokens and complete selected-type coverage, retains raw/derived evidence only under `.local/evidence`, and verifies the original executable remains unchanged. These are static observations, not native runtime acceptance.

### Acceptance and differences from the recording

Twenty-one SQL-free tests pass (the existing seventeen plus four explorer contracts). `python -m datavalidation_app.test_monitor_explorer_legacy` passed ten complete stored-data invariance cases on fresh grouped OCR batch **44885083**, new-fields batch **31787433**, and empty batch **30295430**. It checks source 1001, document/page navigation and TIFF pixels, barcode groups and multi-frame TIFFs, OCR source links/highlights, active locks with unpublished edits, reordered/regrouped/split pages, confirmed dropdown/shared-date values, DONE and EXPORTED, export-log/filter actions, missing TIFF/MDB feedback, and empty state. Every browsing boundary preserved all **24 SQL tables plus column schema**, every targeted local file (up to 28), and all **716 original input files**. Raw per-case fingerprints and scope are ignored in `.local/evidence/monitor-explorer-acceptance.json`.

The recording-3 39:00 reference in [DEMO-WORKFLOW.md](DEMO-WORKFLOW.md) is a vendor batch editor, while this slice exposes inspection only. The video build differs from the supplied Monitor build; this pass does not establish pixel parity, original job rules, wider field types, production permissions or full vendor parity. It intentionally adds no edit, unlock, assignment, status/priority change, or process-launch control. Local test batch IDs and ignored files do not travel through Git.

Separate native Computer Use inspection on EXPORTED **31787433** observed document 2's **5678 / Delivery note**, Confirmed (0), and matching scan, then the shared **29/02/2024** date/format/status. After closing the window, complete fingerprints still matched all 24 SQL tables/schema and 23 targeted local files. The local report is `.local/evidence/monitor-explorer-native.json`. This accepts the standalone visible state and navigation only.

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

Standalone **Export CSV** uses a single read-only SQL query with the grid's applied filters and Batch ID ordering. It reads all matches at export time and includes the visible columns. Changes typed into a filter entry take effect after Enter or Refresh. The file uses the same UTF-8 and spreadsheet formula handling as Sessions and Storici.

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
