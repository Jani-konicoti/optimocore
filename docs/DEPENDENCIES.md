# Runtime and supporting artifacts

This is static inspection of the supplied Core files, plus one deliberately unconfigured DataValidation startup. Config values, server identities, logs, and customer data are excluded from Git.

## Runtime requirements established by metadata/code

Both applications are x86, 32-bit-required CIL programs targeting .NET Framework 4.0 and reference Windows Forms and Microsoft.VisualBasic 10.0. These are Windows desktop applications. The separate .NET 9 runtime on the analysis machine runs ILSpy; it does not change the target framework of either application.

| Component | Supplied identity | Use established by evidence |
|---|---|---|
| GdPicture.NET.9 | 9.4.0.3 | Image/document control and processing references in both executables |
| FourServiceLibraries | 1.4.9.6 | Shared FourService functionality referenced by both |
| FourService.Script | 1.4.0.3 | Script execution infrastructure references |
| FourService.Script.Engine | 1.0.6327.16398 | Monitor references this exact version; DataValidation references 1.0.6327.16335 |
| FourService.Script.Parameters | 1.0.0.5 reference | Script parameter types |
| Utility.dll | 1.0.1.3 | DataValidation activation and additional validation helpers |
| Impaginatore.exe | 2.0.16.2 | Managed assembly reference from DataValidation, despite its .exe extension |
| System.Data.SqlClient | Framework API | Master/configuration and batch SQL Server paths |
| System.Data.OracleClient | Framework reference | Alternative Oracle database paths; client availability not established |
| System.Data.OleDb | Framework API | Local Jet batch-data paths; 32-bit provider availability unverified |

The scripting-engine mismatch is observed assembly metadata, not a demonstrated load failure. No binding redirect or global dependency replacement was introduced.

The executables also ship `.licenses` resources and use licensed third-party controls. The Utility method probe does not establish GdPicture licensing behavior.

## DataValidation and Optimo module coverage

REA metadata record `ev_d3416a45df54abf31cbaaeb579f98446812ee765c21e69904213eb275b126ef9` lists 20 direct managed references for DataValidation **3.4.9.76**. Twelve are framework assemblies. The eight other direct references are listed below. This inventory establishes assembly identity and references. Configured job modules, native plug-ins and actual runtime loads require their own evidence.

| Original reference | Current status in Optimo |
|---|---|
| GdPicture.NET.9 9.4.0.3 | Optimo's viewer and PDF export use Pillow and ReportLab. The reference CodeReader comparison stages GdPicture 9 and 12 components. Original scanner and annotation behavior need their own traces. |
| Utility 1.0.1.3 | Optimo's field-review workflows use its local validators. The original assembly is retained as a reference artifact. |
| FourService.Script 1.4.0.3, Script.Parameters 1.0.0.5, Script.Engine 1.0.6327.16335 | Optimo implements selected evidenced field rules. All six local Engine copies found were the same **1.0.6327.16398** binary, so the exact DataValidation Engine build is still missing from the checked paths. |
| FourServiceLibraries 1.4.9.6 | The normal Optimo review and SQL/Jet bridge use their own code. The CodeReader package stages a different build of this library under the same assembly version. |
| FourService.DataEntryComboBox 1.0.0.0 | Optimo uses Tk review controls. Verify job-dependent selection, validation and keyboard behavior by workflow. |
| Impaginatore 2.0.16.2 | The replacement **Organize pages** editor stages and saves document and page order. Other original editor actions have separate acceptance work. |

The two **FourServiceLibraries 1.4.9.6** copies are distinct. The original DataValidation runtime copy has SHA-256 `b32ca81e620fa04df81e356b56a64c6b7c1ee649bcdf952cccd0a833ca52aecb`, MVID `6e5a3452-46ab-4813-9ac4-62eca9196daf`, and evidence `ev_c1067b3bb90d4f745c4a249d736837e8fc29db5eb4bfd0cd358941d516b9d018`. The CodeReader copy has SHA-256 `68c11683d8ccfc496df9333b80255546cac68279334bb0cd1b17f722430080ef`, MVID `487f4dda-5fba-4b54-a79d-08245e88ddba`, and evidence `ev_c0f4321c1f445740b27dcdb9b5a5343bfdca0e9bfc43a15460e853df795f3164`. Use the matching build for each comparison.

### CodeReader replacement and reference build

The normal **Recognize Barcodes and Import TIFFs** path uses ZXing-C++. [Read-CodeReader.ps1](../scripts/Read-CodeReader.ps1) runs the original CodeReader.NEW **2.0.0.1** for fixture comparisons. For SHA-256 `affde7db88b7c174eb2e23fe7adf2c48ac4f5b8862f22375dccd98be77cbe827` and MVID `84d0bf1a-9578-471b-ad7a-3ca27a1bfb34`, REA record `ev_974f1b176ef93666508f315a03efb3f087364dde8c79bb8c8778788c993db0a9` anchors the decoder boundary. `DetectCodes` (`0x06000009`) starts work per image and invokes the ordered writer (`0x0600000c`, IL 273). `BarCodeReader.Read` (`0x06000035`) calls GdPicture's 1D scan at IL 47 and reads each value at IL 86. `FourService.Validator.IsValid` (`0x06000021`) walks the configured checks and calls the regex matcher at IL 33, evidenced in `ev_ea4d9987be1c6ac1a648e90f17fc951392bbda7128f97529304aff1a659bb572`.

The paired fixture replay compares both decoders on the same TIFF frames, then verifies grouping, source-frame navigation, pending corrections, separate confirmations, pause/reopen and PDF page order. A representative redacted job and its expected output are still needed to extend acceptance beyond the synthetic cases.

## Configuration structure

DataValidation's config contains 29 named settings, including `ConnectionString` through `ConnectionString9`, `ProcessName`, `EmptyDB`, `NetPC`, `Oracle`, and `DataValidation_Alfresco_AlfrescoWebService`, plus UI preferences. Monitor's config contains 17 named settings, including ten ConnectionString variants, `Oracle`, sorting/field/color preferences, and other user settings. Both declare startup runtime v4.0.

Decompiler output shows selectable connection settings split on `|`, with the first segment used as the database connection string. Do not treat the display suffix as a separate server credential. No config values are included here.

## Database boundary

`Empty.mdb`, `Empty.4db`, and `Empty - Copy.4db` are each 843,776 bytes and begin with the `Standard Jet DB` header. This establishes Jet format, not that their schema/data are complete, safe, or sufficient to boot the system. The `.4db` suffix alone is not a proprietary-engine signature.

DataValidation reads `Clients.Serial` during startup and obtains customer configuration through other master-database calls. Batch data paths separately use Jet/OleDb. A copy of an empty batch template is therefore not a replacement for the configured master database, application definitions, users, profiles, status definitions, and scripts.

No `sqlcmd`, `sqllocaldb`, or MSSQL Windows service was initially found. After the user authorized creating a database, Docker Desktop was started and a pinned SQL Server 2022 Developer image was pulled for the project-specific synthetic fixture. Config/Clients/Users startup paths now run locally; see FIXTURE.md. No production database was used.

## Suggested fixture acceptance

Use a disposable database backup when available. If constructing a fixture, derive its tables/columns and required seed rows from recovered SQL and schema definitions; label inferred schema and test each startup query against it before treating it as faithful. Do not substitute SQLite for SqlClient and claim original-application compatibility.

The first acceptance slice should establish: master database opens, test customer and machine configuration resolve, original/candidate licensing differs as expected, a test user logs in, and a single synthetic batch/document can be opened and saved. Run the same fixture for both executables; keep external mail, SOAP, file shares, scanning devices, and process launch disabled until separately exercised.
