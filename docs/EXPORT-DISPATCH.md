# Export dispatch: registration evidence and isolated outcomes

## Current boundary, 11 December 2026

The supplied Configurator statically identifies two ways to register a process with a scheduler or service. The matching deployed registration, dispatcher identity, job-specific exporter and paired runtime outcomes are still unavailable. The user confirmed no additional files are available. No vendor scheduler/exporter was executed. Do not infer automatic dispatch from the standalone PDF exporter or from a configured process's end-state names.

Run `python scripts/Trace-ExportDispatch.py --fixture` to reproduce the selected-type REA trace, supplied-file marker inventory and registration-table presence check on the marked loopback fixture. Without `--fixture`, the script does not query SQL. `--reuse PATH` revalidates a retained complete REA record against the current original hash, MVID, type, methods and coverage. Raw records and reports stay ignored under `.local/evidence`; the summary contains marker names and offsets rather than raw SQL or configured hosts.

## Exact-build static registration trace

Configurator SHA-256 **7b639c578ccc9695feefb16c0540faff39f412c96d4e71e8725f48bfb079cdbf**, MVID **ee4aea41-8278-420f-aafc-64505f150e09**, complete REA record **ev_64a4ab8e586d4d22c2c6085dac32f23abd077e44598ff1680b1095f22179bd8d**, declaring type **Configurator.frmMainConfigurator**. The original hash matched before and after static inspection.

| Registration path | Static anchors |
|---|---|
| Scheduler | `CaricaListaScheduler` (`0x06000419`) references Schedulers/Servers at IL 248 and SchedulerProcessMatch at IL 276. `cBoxScheduler_SelectedValueChanged` (`0x06000422`) writes the IDScheduler/IDProcess association at IL 516 and includes its delete path at IL 824. |
| Service | `CaricaListaScheduler` references ServicesProcessMatch at IL 100 and Services/Servers with SCHEDULER_EX at IL 1169. The selection-change handler writes IDService/IDProcess at IL 375 and includes its delete path at IL 973. |
| Process outcome configuration | `ButtonSalvaProcesso_Click` (`0x060003af`) includes Scheduled, EndCor, EndErr and EndFai in its persistence SQL at IL 3466. Separate literals occur at IL 6633, 6820, 6898 and 7000. This establishes configuration persistence, not the component that launches a process or commits a batch outcome. |

This checkout's inventory covered **212 EXE/DLL files** and **129 JSON files**. Only the hash-matched Configurator contains either literal association-table marker. No JSON file contains either marker, and no executable filename includes `Exporter`. All five registration/catalog tables (`SchedulerProcessMatch`, `ServicesProcessMatch`, `Schedulers`, `Services`, `Servers`) are absent in the isolated SQL fixture. These are scoped observations: marker/name absence cannot rule out indirect SQL, another naming convention or an unsupplied component. Older handoff counts describe other checkouts and are not this machine's inventory.

## Paired standalone export outcomes

`python -m datavalidation_app.test_monitor_status_site_legacy` creates a fresh disposable batch, routes it to an ephemeral site/reviewer, changes READY to PAUSED through the Tk action, and checks status plus Site/line criteria together. It verifies one CAMBIA STATO audit, reviewer-only access, pause/reopen persistence, then DONE and EXPORTED filtering. Each read-only browsing boundary fingerprints all SQL rows/schema and targeted files, including Explorer and export-log access. Source 1001 is fingerprinted before/after.

Final accepted batch **81483024** produced these outcomes:

| Standalone export attempt | Published output | Independently read SQL state |
|---|---|---|
| Injected failure on the second PDF write | No batch output folder | DONE, unlocked |
| Injected rejection at the record-export call after publication | Two PDFs and their log saved | DONE, unlocked |
| Retry without injection | Existing PDF/log hashes preserved | EXPORTED, unlocked |

Both saved Jet references remained 1234/5678. The report `.local/evidence/status-site-export-test.json` records timestamps, failure-injection labels, observed states and the explicit standalone scope. The second case simulates rejection at the adapter boundary; it is not evidence of a real SQL Server outage. None of these tests creates scheduler registration, executes an external process, or establishes vendor success/failure handling.

The requested independent status/recovery regression also passed on **43631806**, and the routing regression passed on **34457705**. All 28 existing unit tests passed.

## Evidence still required for original runtime acceptance

Obtain one redacted association row for the demonstrated export **IDProcess**, the linked scheduler or service plus its server registration, verified dispatcher/exporter builds, and a successful and unexpected-exit trace for that same process. Each trace must link the input batch/state, launch/arguments, process result and subsequent SQL status/lock update. Configured EndCor/EndErr/EndFai values alone cannot identify which component writes the outcome. Preserve references between redacted IDs without publishing credentials, hosts or customer paths.

Until those inputs exist, automatic vendor dispatch remains unverified. Keep manual export, reviewer authorization, row-version checks and unpublished Jet recovery unchanged.
