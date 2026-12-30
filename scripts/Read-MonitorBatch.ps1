# Read-only projections of the marked fixture's published data and SQL job definitions.
# Loaded by Invoke-LegacyBatch.ps1; its connection/transaction and read helpers are reused.
function Convert-MonitorFields($Rows, $Definitions) {
    $serial = @{}
    for ($index=0; $index -lt $Definitions.Count; $index++) { $serial[[int]$Definitions[$index].IDField] = $index }
    foreach ($row in ($Rows | Sort-Object @{Expression={
        if ($serial.ContainsKey([int]$_.IDField)) { $serial[[int]$_.IDField] } else { [int]::MaxValue }
    }},IDField)) {
        $definition = @($Definitions | Where-Object IDField -eq $row.IDField) | Select-Object -First 1
        @{
            id=[int]$row.IDField; name=[string]$row.FieldName
            label=$(if ($definition.Label -isnot [DBNull] -and $definition.Label) { [string]$definition.Label } else { [string]$row.FieldName })
            value=$(if ($row.FieldValue -is [DBNull]) { $null } else { [string]$row.FieldValue })
            status=$(if ($row.Status -is [DBNull]) { $null } else { [int]$row.Status })
            batch_field=[bool]($row.IDDoc -eq 0 -and $row.RecNum -eq 0)
            field_type=[string]$definition.CharType; picture=[string]$definition.Picture
            options=$(if ($definition.CharType -ceq 'L' -and $definition.List -cnotlike 'DEPENDENT~*') {
                @(([string]$definition.List).Split('~'))
            } else { @() })
            ocr_value=$(if ($row.OCRValue -is [DBNull]) { $null } else { [string]$row.OCRValue })
            ocr_status=$(if ($row.OCRStatus -is [DBNull]) { $null } else { [int]$row.OCRStatus })
        }
    }
}

function Read-MonitorBatchHeader([string]$BatchId) {
    # Normal SQL reads: specifically no UPDLOCK/HOLDLOCK, UPDATE, history or export calls.
    $batches = @(Read-Rows (New-Command @'
SELECT IDBatch,Name,Status,Path,IDApplication,Note,NDoc,NPag,NImg,Priority,COALESCE(DestUser,N'') AS DestUser,COALESCE(DestLine,N'') AS DestLine,
       LockUser,LockStation,sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) AS snapshot_version
FROM dbo.Batches WHERE IDBatch=@id
'@ @{id=$BatchId}))
    if ($batches.Count -ne 1) { throw [ArgumentException]::new('The selected batch was not found. Refresh Monitor.') }
    $batch = $batches[0]
    $source = $BatchId -eq '1001' -and $batch.IDApplication -eq 2
    if (-not $source -and ($batch.Note -notin $marker,$importMarker,$ocrImportMarker -or
                          $batch.IDApplication -notin 2,([int]$BatchId))) {
        throw [ArgumentException]::new('Monitor inspection supports source 1001 and app-created isolated fixture batches only.')
    }
    $directory = if ($source) { $sourceDir } else { Join-Path $copies $BatchId }
    if ([string]$batch.Path.TrimEnd('\') -cne $directory) {
        throw [ArgumentException]::new('The batch does not point to its expected isolated fixture folder.')
    }
    return @{batch=$batch; directory=$directory}
}

function Read-MonitorBatchLocks([bool]$ByReviewer) {
    $login = Get-ValidationQueueCredentials $null
    $entries = @(Read-Rows (New-Command @'
SELECT b.IDBatch AS id, b.Name AS name, b.Customer AS client, b.Job AS job,
       b.Status AS status, COALESCE(b.LockStation,N'') AS station, COALESCE(b.LockUser,N'') AS reviewer
FROM dbo.Batches b
JOIN dbo.Applications a ON a.IDApplication=b.IDApplication AND a.Active=1
WHERE ((@byReviewer=1 AND b.LockUser<>N'') OR (@byReviewer=0 AND b.LockStation<>N''))
  AND ((b.IDBatch=N'1001' AND b.IDApplication=2)
       OR (b.Note IN (@clone,@import,@ocrImport) AND b.IDApplication IN (2,TRY_CONVERT(int,b.IDBatch))))
  AND EXISTS (SELECT 1 FROM dbo.Process pr WHERE pr.IDApplication=a.IDApplication)
  AND EXISTS (
      SELECT 1 FROM dbo.Users u
      JOIN dbo.UsersUsersProfilesMatch m ON m.IDUser=u.IDUser
      JOIN dbo.UserProfiles p ON p.IDUserProfile=m.IDProfile
      WHERE u.UserName=@username AND u.Active=1 AND p.Active=1
        AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
        AND u.Monitor=1 AND p.Monitor=1
        AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
        AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
        AND (p.IDArea=a.IDArea OR EXISTS (
            SELECT 1 FROM dbo.AreasApplicationsMatch ap
            WHERE ap.IDApplication=a.IDApplication AND ap.IDArea=p.IDArea))
        AND (COALESCE(p.Line,N'')=N'' OR p.Line=b.DestLine)
  )
ORDER BY CASE WHEN @byReviewer=1 THEN b.LockUser ELSE b.LockStation END,b.IDBatch
'@ @{byReviewer=$ByReviewer; username=$login.username; password=$login.password; clone=$marker; import=$importMarker; ocrImport=$ocrImportMarker}))
    return @{entries=$entries}
}

function Read-MonitorSessions($Request) {
    $from = $through = [datetime]::MinValue
    $culture = [Globalization.CultureInfo]::InvariantCulture
    $style = [Globalization.DateTimeStyles]::None
    if (-not [datetime]::TryParseExact([string]$Request.date_from,'yyyy-MM-dd',$culture,$style,[ref]$from) -or
        -not [datetime]::TryParseExact([string]$Request.date_to,'yyyy-MM-dd',$culture,$style,[ref]$through) -or
        $from.Year -lt 1753 -or $through -lt $from) {
        throw [ArgumentException]::new('Enter a valid From and Through date in YYYY-MM-DD order.')
    }
    foreach ($filter in @($Request.username,$Request.line)) {
        if ($filter -isnot [string] -or $filter.Length -gt 128 -or $filter -match '[\x00-\x1F\x7F]') {
            throw [ArgumentException]::new('Enter a user and line of up to 128 characters each, or leave them blank.')
        }
    }
    $entries = @(Read-Rows (New-Command @'
SELECT COALESCE(ProcessName,N'') AS process, COALESCE(UserName,N'') AS actor,
       CONVERT(varchar(33),StartTime,126) AS started,
       COALESCE(CONVERT(varchar(33),EndTime,126),'') AS ended,
       COALESCE(Line,N'') AS line, COALESCE(CONVERT(varchar(16),Duration),'') AS seconds
FROM dbo.Operations
WHERE Activity=N'SESSIONE' AND StartTime>=@from AND CONVERT(date,StartTime)<=@through
  AND (@username=N'' OR UserName=@username) AND (@line=N'' OR Line=@line)
ORDER BY StartTime, IDOperation
'@ @{from=$from; through=$through; username=$Request.username; line=$Request.line}))
    return @{entries=$entries}
}

function Read-MonitorStorici($Request) {
    $from = [datetime]::new(1753,1,1)
    $through = [datetime]::new(9999,12,31)
    $culture = [Globalization.CultureInfo]::InvariantCulture
    $style = [Globalization.DateTimeStyles]::None
    if (($Request.date_from -ne '' -and -not [datetime]::TryParseExact(
            [string]$Request.date_from,'yyyy-MM-dd',$culture,$style,[ref]$from)) -or
        ($Request.date_to -ne '' -and -not [datetime]::TryParseExact(
            [string]$Request.date_to,'yyyy-MM-dd',$culture,$style,[ref]$through)) -or
        $from.Year -lt 1753 -or $through -lt $from) {
        throw [ArgumentException]::new('Enter valid From and Through dates in YYYY-MM-DD order, or leave them blank.')
    }
    if ($Request.username -isnot [string] -or $Request.username.Length -gt 128 -or
        $Request.username -match '[\x00-\x1F\x7F]') {
        throw [ArgumentException]::new('Enter a user of up to 128 characters, or leave it blank.')
    }
    $view = New-Command "SELECT OBJECT_ID(N'dbo.ReaBatchPriorityHistory',N'V')"
    try {
        if ($view.ExecuteScalar() -is [DBNull]) {
            throw [ArgumentException]::new('The REA Batch Priority Audit archive is unavailable in this fixture.')
        }
    } finally { $view.Dispose() }
    $entries = @(Read-Rows (New-Command @'
SELECT IDBatch AS batch_id, Activity AS activity, COALESCE(UserName,N'') AS actor,
       CONVERT(varchar(33),TimeStampOp,126) AS timestamp, COALESCE(Status,N'') AS status
FROM dbo.ReaBatchPriorityHistory
WHERE IDBatch=N'REA-BATCH-001' AND Activity=N'CAMBIA PRIORITA' AND TimeStampOp>=@from
  AND CONVERT(date,TimeStampOp)<=@through AND (@username=N'' OR UserName=@username)
ORDER BY TimeStampOp, UserName, Status
'@ @{from=$from; through=$through; username=$Request.username}))
    return @{entries=$entries}
}

function Read-MonitorStatusHistory([string]$BatchId) {
    $selection = Read-MonitorBatchHeader $BatchId
    $rows = @(Read-Rows (New-Command @'
SELECT UserName, Status, Notes, CONVERT(varchar(33),TimeStampOp,126) AS RecordedAt
FROM dbo.Operations
WHERE IDBatch=@id AND IDApplication=@app AND ProcessName=N'MONITOR' AND Activity=N'CAMBIA STATO'
ORDER BY TimeStampOp DESC, IDOperation DESC
'@ @{id=$BatchId; app=[int]$selection.batch.IDApplication}))
    $entries = @(foreach ($row in $rows) {
        $old = [string]$row.Status
        $prefix = "$old -> "
        $notes = [string]$row.Notes
        # The standalone writer prefixes successful transitions with their exact old status.
        if ($notes.StartsWith($prefix, [StringComparison]::Ordinal) -and $notes.Length -gt $prefix.Length) {
            @{actor=[string]$row.UserName; old_status=$old; new_status=$notes.Substring($prefix.Length)
              timestamp=[string]$row.RecordedAt}
        }
    })
    return @{entries=$entries}
}

function Read-MonitorJob([string]$BatchId) {
    $selection = Read-MonitorBatchHeader $BatchId
    $app = @{app=[int]$selection.batch.IDApplication}
    $jobs = @(Read-Rows (New-Command @'
SELECT IDApplication AS id, Name AS name, Description AS description, Active AS active
FROM dbo.Applications WHERE IDApplication=@app
'@ $app))
    if ($jobs.Count -ne 1) { throw [ArgumentException]::new('The selected batch has no available job definition.') }
    $fields = @(Read-Rows (New-Command @'
SELECT IDField AS id, IDDocument AS document_type, Serial AS serial, Name AS name, Label AS label,
       Description AS description, CharType AS field_type, Picture AS picture, MaxLength AS max_length,
       CASE WHEN CharType=N'N' THEN FixedLength END AS fixed_length,
       CONVERT(bit,CASE WHEN CharType=N'N' AND Source=N'M' THEN 1 ELSE 0 END) AS manual_number,
       CONVERT(bit,CASE WHEN CharType=N'N' AND DATALENGTH(PreProc)>0 THEN 1 ELSE 0 END) AS has_numeric_preprocessor,
       CASE WHEN CharType=N'N' THEN Decimals END AS decimals,
       CASE WHEN CharType=N'N' THEN DecimalSeparator END AS decimal_separator,
       DocField AS document_field, BatchField AS batch_field, FRequired AS required, FEnabled AS enabled,
       FVisible AS visible, DefaultValue AS default_value, DefaultStatus AS default_status,
       CASE WHEN CharType=N'L' THEN [List] ELSE N'' END AS list,
       CONVERT(bit,CASE WHEN DATALENGTH(Source)>0 OR DATALENGTH(PreProc)>0 OR DATALENGTH(OnCheck)>0
                         OR DATALENGTH(PostProc)>0 OR DATALENGTH(CompiledScript)>0 THEN 1 ELSE 0 END) AS has_rule
FROM dbo.Fields WHERE IDApplication=@app ORDER BY Serial,IDField
'@ $app))
    $processes = @(Read-Rows (New-Command @'
SELECT IDProcess AS id, ProcessName AS name, Description AS description, ProcessType AS process_type,
       [Start] AS [start], Start0 AS alternate_start, Exe AS running, EndInt AS interrupted,
       EndErr AS completed_with_errors, EndCor AS completed, EndFai AS unexpected_exit, EndFor AS forced_exit,
       CONVERT(bit,CASE WHEN DATALENGTH(Parameters)>0 THEN 1 ELSE 0 END) AS has_parameters
FROM dbo.Process WHERE IDApplication=@app ORDER BY ProcessName,IDProcess
'@ $app))
    $statuses = @(Read-Rows (New-Command @'
SELECT Name AS name, MinPower AS min_power, Color AS color
FROM dbo.Status WHERE IDApplication=@app ORDER BY Name,MinPower,Color
'@ $app))
    return @{batch_id=$BatchId; job=$jobs[0]; fields=$fields; processes=$processes; statuses=$statuses}
}

function Get-MonitorPublishedPath([string]$Directory) {
    if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
        throw [ArgumentException]::new('The published batch folder is missing on this machine.')
    }
    Assert-LocalItem $directory
    $published = Join-Path $directory 'Data.mdb'
    if (-not (Test-Path -LiteralPath $published -PathType Leaf)) {
        throw [ArgumentException]::new('The published Data.mdb is missing on this machine.')
    }
    Assert-LocalItem $published
    return $published
}

function Assert-MonitorSnapshotVersion([string]$BatchId, [string]$ExpectedVersion) {
    $version = New-Command 'SELECT sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) FROM dbo.Batches WHERE IDBatch=@id' @{id=$BatchId}
    try {
        if ([string]$version.ExecuteScalar() -cne $ExpectedVersion) {
            throw [ArgumentException]::new('The published batch changed while loading. Refresh its snapshot.')
        }
    } finally { $version.Dispose() }
}

function Read-MonitorBatchHistory([string]$BatchId) {
    $selection = Read-MonitorBatchHeader $BatchId
    $published = Get-MonitorPublishedPath $selection.directory
    $jet = Open-Jet $published $false
    try {
        # A linked table can read from a different database; only allow the local Jet table.
        $available = [bool]@($jet.GetSchema('Tables').Rows | Where-Object {
            $_.TABLE_NAME -eq 'History' -and $_.TABLE_TYPE -eq 'TABLE'
        }).Count
        $entries = @(if ($available) {
            $command = $jet.CreateCommand()
            $command.CommandText = 'SELECT [Operation], [TimeStamp], [Station], [User] FROM [History] ORDER BY [TimeStamp] DESC'
            foreach ($row in (Read-Rows $command)) {
                $stamp = if ($row.TimeStamp -is [datetime]) {
                    $row.TimeStamp.ToString('yyyy-MM-dd HH:mm:ss.FFFFFFF', [Globalization.CultureInfo]::InvariantCulture)
                } else { '' }
                @{operation=[string]$row.Operation; timestamp=$stamp; station=[string]$row.Station; actor=[string]$row.User}
            }
        })
    } finally { $jet.Dispose() }
    Assert-MonitorSnapshotVersion $BatchId $selection.batch.snapshot_version
    return @{available=$available; entries=$entries}
}

function Read-MonitorBatch([string]$BatchId, [switch]$IncludeScanAnnotations) {
    $selection = Read-MonitorBatchHeader $BatchId
    $batch = $selection.batch
    $directory = $selection.directory
    $published = Get-MonitorPublishedPath $directory
    $definitions = @(Read-Rows (New-Command @'
SELECT IDField,Name,Label,CharType,Picture,[List],BatchField,DocField,Serial
FROM dbo.Fields WHERE IDApplication=@app ORDER BY Serial,IDField
'@ @{app=[int]$batch.IDApplication}))
    $rows = @(Read-Documents $published)
    $orders = Read-PageOrders $published
    $rotations = @(Read-ScanRotations $published)
    if ($IncludeScanAnnotations) {
        $scanNotes = @(Read-ScanNotes $published)
        $scanHighlights = @(Read-ScanHighlights $published)
    }
    $scanPaths = @{}
    foreach ($row in $rows) {
        if ($row.RecNum -le 0 -or -not $row.ImageName -or $row.ImageName -is [DBNull]) { continue }
        $name = [string]$row.ImageName
        if ($name -cne [IO.Path]::GetFileName($name) -or $name -match '[:/\\]' -or
            [IO.Path]::GetExtension($name) -notin '.tif','.tiff') {
            throw [ArgumentException]::new('A saved scan name is outside the supported local TIFF mapping.')
        }
        $path = Join-Path $directory $name
        # A missing TIFF is reported by the preview, without hiding fields or other pages.
        if (Test-Path -LiteralPath $path) { Assert-LocalItem $path }
        $key = [string]$row.RecNum
        if ($scanPaths.ContainsKey($key) -and $scanPaths[$key] -cne $path) {
            throw [ArgumentException]::new('A stored scan ID maps to more than one TIFF.')
        }
        # Split field rows copy an existing ImageName into a new RecNum. They do not
        # create a new source TIFF or a new key in the saved OCR sidecars.
        if ($scanPaths.Values -ccontains $path) { continue }
        $scanPaths[$key] = $path
    }
    $groups = @(if ($orders[0]) { $orders[0].Split(';') })
    $ids = @(if ($groups.Count) { $groups | ForEach-Object { [int]($_ -split '=',2)[0] } }
             else { $rows | Where-Object IDDoc -gt 0 | ForEach-Object { [int]$_.IDDoc } | Sort-Object -Unique })
    $documentType = Get-MonitorDocumentTypeRule $batch
    $documents = @(for ($index=0; $index -lt $ids.Count; $index++) {
        $documentId = $ids[$index]
        $documentRows = @($rows | Where-Object IDDoc -eq $documentId)
        $values = @($documentRows | Where-Object IDField -ne 0)
        $items = @(Convert-MonitorFields $values $definitions)
        $subtypes = @(if ($documentType) { Get-MonitorSubtypeChoices $documentType $documentRows })
        $scanIds = @($documentRows | Where-Object { $scanPaths.ContainsKey([string]$_.RecNum) } |
                     ForEach-Object { [int]$_.RecNum } | Select-Object -Unique)
        $group = $null
        $pages = $null
        if ($groups.Count) {
            $group = @(($groups[$index] -split '=',2)[1].Split(','))
            $pages = @(foreach ($key in $group) {
                if ($key -notmatch '^([1-9][0-9]*):([0-9]+)$' -or -not $scanPaths.ContainsKey($Matches[1])) {
                    throw [ArgumentException]::new('The saved page grouping references an unavailable scan ID.')
                }
                @{image=$scanPaths[$Matches[1]]; frame=[int]$Matches[2]}
            })
            $images = @($pages.image | Select-Object -Unique)
        } else {
            $images = @($scanIds | ForEach-Object { $scanPaths[[string]$_] })
        }
        $document = @{position=($index+1); document=$documentId; fields=$items; images=$images
          deleted=($values.Status -contains 99)
          editable_document_subtype=$(if ($subtypes.Count) {
              @{id=[int]$documentType.child.IDField; options=$subtypes}
          })
          image=$(if ($images.Count) { $images[0] } else { $null }); pages=$pages
          page_group=$group; page_order=$(if (-not $groups.Count) { $orders[$documentId] } else { $null })
          page_rotations=(Get-DocumentRotations $rotations $scanPaths $images $group)
          scan_ids=$scanIds}
        if ($IncludeScanAnnotations) {
            $document.scan_notes = Get-DocumentScanNotes $scanNotes $scanPaths $images $group
            $document.scan_highlights = Get-DocumentScanHighlights $scanHighlights $scanPaths $images $group
        }
        $document
    })
    $ocr = @{}
    foreach ($entry in @{ocr_rerun='ocr-rerun.json'; ocr_import='ocr-import-scans.json'}.GetEnumerator()) {
        $path = Join-Path $directory $entry.Value
        $ocr[$entry.Key] = if (Test-Path -LiteralPath $path -PathType Leaf) {
            Assert-LocalItem $path
            [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
        } else { '' }
    }
    $note = Get-MonitorNoteField $batch
    $batchNote = Get-MonitorNoteField $batch $true
    Assert-MonitorSnapshotVersion $BatchId $batch.snapshot_version
    return @{batch=@{id=$BatchId; name=[string]$batch.Name; sql_state=[string]$batch.Status
                     locked=[bool]($batch.LockUser -or $batch.LockStation); published=$true
                     editable_note=$(if ($note) { @{id=[int]$note.IDField; max_length=[int]$note.MaxLength} })
                     editable_batch_note=$(if ($batchNote) { @{id=[int]$batchNote.IDField; max_length=[int]$batchNote.MaxLength} })
                     editable_document_type=$(if ($documentType) {
                         @{id=[int]$documentType.parent.IDField; options=$documentType.options}
                     })
                     declared_documents=[int]$batch.NDoc; row_version=[string]$batch.snapshot_version}
             documents=$documents; scan_paths=$scanPaths
             batch_fields=@(Convert-MonitorFields @($rows | Where-Object { $_.IDDoc -eq 0 -and $_.IDField -ne 0 }) $definitions)
             ocr_rerun=$ocr.ocr_rerun; ocr_import=$ocr.ocr_import}
}
