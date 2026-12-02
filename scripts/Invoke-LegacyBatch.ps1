$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')

function Read-Rows($Command) {
    $reader = $Command.ExecuteReader()
    try {
        while ($reader.Read()) {
            $row = [ordered]@{}
            for ($i = 0; $i -lt $reader.FieldCount; $i++) { $row[$reader.GetName($i)] = $reader.GetValue($i) }
            $row
        }
    } finally { $reader.Dispose(); $Command.Dispose() }
}

function New-Command($Sql, $Arguments = @{}) {
    $cmd = $connection.CreateCommand()
    $cmd.Transaction = $transaction
    $cmd.CommandText = $Sql
    foreach ($key in $Arguments.Keys) { $null = $cmd.Parameters.AddWithValue("@$key", $Arguments[$key]) }
    $cmd
}

function Open-Jet($Path, [bool]$Writable) {
    $builder = New-Object System.Data.OleDb.OleDbConnectionStringBuilder
    $builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
    $builder['Data Source'] = [string]$Path
    if (-not $Writable) { $builder['Mode'] = 'Read' }
    $jet = New-Object System.Data.OleDb.OleDbConnection $builder.ConnectionString
    try { $jet.Open(); $jet } catch { $jet.Dispose(); throw }
}

function Read-Documents($Path) {
    $jet = Open-Jet $Path $false
    try {
        $cmd = $jet.CreateCommand()
        $cmd.CommandText = 'SELECT RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName FROM [Data] ORDER BY RecNum,IDDoc'
        Read-Rows $cmd
    } finally { $jet.Dispose() }
}

function Assert-LocalItem($Path) {
    if ((Get-Item -LiteralPath $Path).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw [ArgumentException]::new('The fixture cannot use linked files or directories.')
    }
}

function Read-MessageHook([string]$ScriptText) {
    if (-not $ScriptText.Trim()) { return }
    $message = '"([A-Za-z0-9 .:!?-]{1,100})"'
    $standalone = [regex]::Match($ScriptText.Trim(), '\A(?i:SETMESSAGE)\(' + $message + '\)\z')
    if ($standalone.Success) { return @{match=$standalone.Groups[1].Value} }
    $conditional = [regex]::Match($ScriptText.Trim(),
        '\A(?i:IF\(REFERENCE)="([A-Z][A-Z0-9]{3})";(?i:SETMESSAGE)\(' + $message +
        '\);(?i:SETMESSAGE)\(' + $message + '\)\)\z')
    if ($conditional.Success) {
        return @{equals=$conditional.Groups[1].Value; match=$conditional.Groups[2].Value; other=$conditional.Groups[3].Value}
    }
    throw [ArgumentException]::new('Only literal SETMESSAGE and the isolated REFERENCE message condition are supported for field hooks.')
}

function Get-HookMessage($Hook, [string]$Value) {
    if (-not $Hook) { return '' }
    if ($Hook.ContainsKey('equals') -and $Value -ine $Hook['equals']) {
        return $Hook['other'].ToUpperInvariant()
    }
    return $Hook['match'].ToUpperInvariant()
}

function Assert-WorkflowStatuses($Statuses) {
    if ($Statuses.Count -ne 4 -or $Statuses -contains 'EXPORTED' -or @($Statuses | Where-Object {
        [string]::IsNullOrWhiteSpace($_) -or $_.Length -gt 128 -or $_ -cne $_.Trim()
    }).Count -or
        @($Statuses | ForEach-Object { $_.ToUpperInvariant() } | Select-Object -Unique).Count -ne 4) {
        throw [ArgumentException]::new('Provide four distinct, nonempty validation status names. EXPORTED is reserved for PDF export.')
    }
}

function New-ClonedDefinition([int]$Application, [string]$DataPath, $Workflow, [bool]$WithScript, [bool]$WithHooks, [bool]$WithPicker, [bool]$WithMultipleFields) {
    $pre = ''
    $post = ''
    $withFill = $WithPicker -and $WithMultipleFields
    $onCheck = if ($withFill) { $fillRule } elseif ($WithPicker) { $pickerRule } elseif ($WithScript) { $lookupRule } else { '' }
    if ($withFill) { $post = $fillMapping }
    if ($WithHooks) {
        $pre = 'IF(REFERENCE="ABCD";SETMESSAGE("Review the OCR reference.");SETMESSAGE("Checking reference."))'
        $post = 'SETMESSAGE("Reference check passed.")'
    }
    $cmd = New-Command @'
IF @withFill = 1 AND OBJECT_ID(N'dbo.ReaStandaloneFillResults', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneFillResults
        (Code char(4) NOT NULL PRIMARY KEY, BoxCode char(3) NOT NULL, Description nvarchar(80) NOT NULL);
    INSERT dbo.ReaStandaloneFillResults (Code,BoxCode,Description) VALUES
        ('1234','101',N'Standard reference'), ('1256','306',N'Alternate reference'),
        ('5678','202',N'Second document reference'), ('7777','BAD',N'Invalid fixture box code');
END;
IF @withPicker = 1 AND @withFill = 0 AND OBJECT_ID(N'dbo.ReaStandaloneLookupResults', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneLookupResults (Code char(4) NOT NULL PRIMARY KEY, Description nvarchar(80) NOT NULL);
    INSERT dbo.ReaStandaloneLookupResults (Code,Description) VALUES
        ('1234',N'Standard reference'), ('1256',N'Alternate reference'), ('5678',N'Second document reference');
END;
IF @withScript = 1 AND OBJECT_ID(N'dbo.ReaStandaloneBlockedReferenceCodes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneBlockedReferenceCodes (Code char(4) NOT NULL PRIMARY KEY);
    INSERT dbo.ReaStandaloneBlockedReferenceCodes (Code) VALUES ('0000');
END;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications ON;
INSERT dbo.Applications (IDApplication,IDArea,Active,Name,Description,Customer)
SELECT @app,IDArea,Active,N'Optimo validation fixture',N'Synthetic reference review',Customer
FROM dbo.Applications WHERE IDApplication=2;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications OFF;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Process'),'IDProcess','IsIdentity')=1 SET IDENTITY_INSERT dbo.Process ON;
INSERT dbo.Process (IDProcess,IDApplication,ProcessName,Description,ProcessType,[Start],Start0,Exe,EndInt,EndErr,EndCor,EndFai,EndFor,Parameters)
SELECT @process,@app,@processName,Description,ProcessType,@ready,@ready,@active,@paused,EndErr,@done,EndFai,EndFor,Parameters
FROM dbo.Process WHERE IDApplication=2 AND ProcessName=@sourceProcess;
IF @@ROWCOUNT <> 1 THROW 50000, 'Expected one source process.', 1;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Process'),'IDProcess','IsIdentity')=1 SET IDENTITY_INSERT dbo.Process OFF;
INSERT dbo.Fields (IDApplication,IDDocument,Serial,Name,Label,Description,CharType,Picture,FEnabled,FVisible,FRequired,MaxLength,Source,OnCheck,PreProc,PostProc)
OUTPUT INSERTED.IDField, INSERTED.Name
SELECT @app,IDDocument,Serial,Name,Label,Description,CharType,Picture,FEnabled,FVisible,FRequired,MaxLength,Source,@oncheck,@pre,@post
FROM dbo.Fields WHERE IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'BOX_CODE',N'Box code',N'Three-digit synthetic box code',N'R',N'^[0-9]{3}$',1,1,1,3,N'',N'',N'',N''
FROM dbo.Fields WHERE @withMultipleFields=1 AND IDApplication=2 AND Name=N'REFERENCE';
'@ @{
        app=$Application; oncheck=$onCheck; pre=$pre; post=$post; process=$Workflow.id;
        withPicker=$WithPicker; withFill=$withFill; withScript=$WithScript; withMultipleFields=$WithMultipleFields;
        processName=$processName; sourceProcess=$defaultProcess; ready=$Workflow.ready;
        active=$Workflow.active; paused=$Workflow.paused; done=$Workflow.done
    }
    $fieldIds = @(Read-Rows $cmd)
    if ($fieldIds.Count -ne (1 + [int]$WithMultipleFields)) { throw 'Unexpected cloned field definitions.' }
    $jet = Open-Jet $DataPath $true
    try {
        $tx = $jet.BeginTransaction()
        try {
            $cmd = $jet.CreateCommand()
            $cmd.Transaction = $tx
            $cmd.CommandText = "UPDATE [Data] SET IDField=? WHERE FieldName='REFERENCE'"
            $reference = $fieldIds | Where-Object Name -CEQ 'REFERENCE'
            $null = $cmd.Parameters.AddWithValue('field',[int]$reference.IDField)
            if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected to map both copied records to their new SQL field.' }
            if ($WithMultipleFields) {
                $box = $fieldIds | Where-Object Name -CEQ 'BOX_CODE'
                $cmd.Parameters.Clear()
                $cmd.CommandText = "INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName,OCRValue,OCRStatus) SELECT RecNum,IDDoc,?,'BOX_CODE','BAD',1,ImageName,'BAD',1 FROM [Data] WHERE FieldName='REFERENCE'"
                $null = $cmd.Parameters.AddWithValue('field',[int]$box.IDField)
                if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected one box field per copied document.' }
            }
            $tx.Commit()
        } finally { $tx.Dispose() }
    } finally { $jet.Dispose() }
}

function Get-ExportFileHash([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
        finally { $sha.Dispose() }
    } finally { $stream.Dispose() }
}

function Record-Export($Batch, $Phase, $Documents) {
    if ($Phase -notin 'DONE','EXPORTED' -or $Batch.LockUser -or $Batch.LockStation -or
        ($Documents | Where-Object status -ne 0)) {
        throw [ArgumentException]::new('Complete and unlock the batch before recording export.')
    }
    $pdfRoot = Join-Path $local 'legacy-pdf'
    $folder = Join-Path $pdfRoot $id
    $logPath = Join-Path $folder 'export-log.json'
    if (-not (Test-Path -LiteralPath $logPath -PathType Leaf)) {
        throw [ArgumentException]::new('The published PDF set and export log are required before recording export.')
    }
    Assert-LocalItem $pdfRoot
    Assert-LocalItem $folder
    Assert-LocalItem $logPath
    $log = Get-Content -LiteralPath $logPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($log.version -ne 1 -or [string]$log.batch_id -cne $id -or $log.event -cne 'pdfs_saved' -or
        @($log.documents).Count -ne $Documents.Count -or
        @(Get-ChildItem -LiteralPath $folder -Force).Count -ne ($Documents.Count + 1)) {
        throw [ArgumentException]::new('The export log does not describe the complete batch.')
    }
    foreach ($document in $Documents) {
        $name = 'document-{0:D4}.pdf' -f [int]$document.position
        $entries = @($log.documents | Where-Object document -eq $document.document)
        $pdfPath = Join-Path $folder $name
        if ($entries.Count -ne 1 -or $entries[0].pdf -cne $name -or
            $entries[0].source -cne [IO.Path]::GetFileName($document.image) -or $entries[0].pages -lt 1 -or
            -not (Test-Path -LiteralPath $pdfPath -PathType Leaf)) {
            throw [ArgumentException]::new('The export log is missing an expected document PDF.')
        }
        Assert-LocalItem $pdfPath
        if ((Get-ExportFileHash $pdfPath) -ne $entries[0].pdf_sha256 -or
            (Get-ExportFileHash $document.image) -ne $entries[0].source_sha256) {
            throw [ArgumentException]::new('A published PDF or its source scan does not match the export log.')
        }
        $stream = [IO.File]::OpenRead($pdfPath)
        try {
            $header = New-Object byte[] 5
            if ($stream.Read($header,0,5) -ne 5 -or [Text.Encoding]::ASCII.GetString($header) -cne '%PDF-') {
                throw [ArgumentException]::new('A published document does not have a PDF header.')
            }
        } finally { $stream.Dispose() }
    }
    if ($Phase -eq 'DONE') {
        $cmd = New-Command "UPDATE dbo.Batches SET Status=N'EXPORTED',ExportDate=GETUTCDATE(),ExportUser=@owner,ExportStation=@station WHERE IDBatch=@id AND Status=@done AND LockUser=N'' AND LockStation=N''" @{id=$id; done=$Batch.EndCor; owner=$operator; station=$station}
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not record exactly one exported batch.' }
    }
    return @{state='EXPORTED'}
}

function Invoke-Batch($Request) {
    if ($Request.action -eq 'monitor-list') {
        $status = if ($null -eq $Request.status) { $null } else { [string]$Request.status }
        if ($null -ne $status -and ([string]::IsNullOrWhiteSpace($status) -or $status.Length -gt 128)) {
            throw [ArgumentException]::new('Choose a status from the Monitor list.')
        }
        $rows = @(Read-Rows (New-Command @'
SELECT IDBatch AS id,Name AS name,Status AS sql_status
FROM dbo.Batches WHERE (@status IS NULL OR Status=@status)
ORDER BY IDBatch
'@ @{status=$(if ($null -eq $status) { [DBNull]::Value } else { $status })}))
        $states = @(Read-Rows (New-Command 'SELECT DISTINCT Status AS name FROM dbo.Batches WHERE Status IS NOT NULL ORDER BY Status'))
        return @{batches=$rows; statuses=@($states | ForEach-Object { $_.name })}
    }
    if ($Request.action -in 'create','create-scripted','create-hooks','create-workflow','create-picker','create-multi','create-fill') {
        $states = @('READY','IN_VALIDATION','PAUSED','DONE')
        if ($Request.action -eq 'create-workflow') {
            $states = @($Request.statuses | ForEach-Object { [string]$_ })
            Assert-WorkflowStatuses $states
        }
        $newProcessId = if ($Request.action -eq 'create-workflow') {
            if ($processId) { $processId } else { [int]$id + 100000000 }
        } else { [int]$id }
        $source = @(Read-Rows (New-Command "SELECT Path,Status,LockUser,LockStation,NDoc,NPag,NImg FROM dbo.Batches WITH (UPDLOCK,HOLDLOCK) WHERE IDBatch=N'1001' AND IDApplication=2"))
        if ($source.Count -ne 1 -or $source[0].Status -ne 'READY' -or $source[0].LockUser -or $source[0].LockStation -or $source[0].NDoc -ne 2 -or $source[0].NPag -ne 2 -or $source[0].NImg -ne 2 -or $source[0].Path.TrimEnd('\') -ne $sourceDir) {
            throw [ArgumentException]::new('Batch 1001 must be the ready, unlocked two-document fixture.')
        }
        Assert-LocalItem $sourceDir
        foreach ($name in 'Data.mdb', 'reference.tif', 'reference-2.tif') {
            Assert-LocalItem (Join-Path $sourceDir $name)
        }
        $null = New-Item -ItemType Directory -Path $directory
        foreach ($name in 'Data.mdb', 'reference.tif', 'reference-2.tif') {
            Copy-Item -LiteralPath (Join-Path $sourceDir $name) -Destination $directory
        }
        # New demonstration clones start pending even when the source retains
        # an earlier accepted edit. Only this newly copied Jet file is changed.
        $cloneData = Join-Path $directory 'Data.mdb'
        $cloneRows = @(Read-Documents $cloneData)
        if ($cloneRows.Count -ne 2 -or ($cloneRows.RecNum -join ',') -ne '1,2' -or
            ($cloneRows.IDDoc -join ',') -ne '1,2' -or @($cloneRows | Where-Object FieldName -cne 'REFERENCE').Count) {
            throw [ArgumentException]::new('Expected two reference records in the demonstration source.')
        }
        $jet = Open-Jet $cloneData $true
        try {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = "UPDATE [Data] SET FieldValue=IIF(RecNum=1,'ABCD','WXYZ'),Status=1 WHERE FieldName='REFERENCE'"
            if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected two pending demonstration records.' }
            $cmd.Dispose()
        } finally { $jet.Dispose() }
        $application = 2
        if ($Request.action -ne 'create') {
            $application = [int]$id
            $workflow = @{id=[int]$newProcessId; ready=$states[0]; active=$states[1]; paused=$states[2]; done=$states[3]}
            New-ClonedDefinition $application (Join-Path $directory 'Data.mdb') $workflow ($Request.action -in 'create-scripted','create-hooks') ($Request.action -eq 'create-hooks') ($Request.action -in 'create-picker','create-fill') ($Request.action -in 'create-multi','create-fill')
        }
        $cmd = New-Command @'
INSERT dbo.Batches (IDBatch,IDApplication,Customer,Job,Name,Status,Path,NDoc,NPag,NImg,Note,DestUser)
SELECT @id,@app,Customer,Job,@name,@ready,@path,NDoc,NPag,NImg,@note,DestUser
FROM dbo.Batches WHERE IDBatch=N'1001' AND IDApplication=2
'@ @{id=$id; app=$application; ready=$states[0]; name='Reference review'; path="$directory\"; note=$marker}
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Batch clone insert failed.' }
        return @{ id = [int]$id }
    }

    $batch = @(Read-Rows (New-Command @'
SELECT b.Name,b.Status,b.Path,b.LockUser,b.LockStation,b.NDoc,b.NPag,b.NImg,b.IDApplication,
       p.IDProcess,p.[Start] AS StartStatus,p.Exe,p.EndInt,p.EndCor
FROM dbo.Batches b WITH (UPDLOCK,HOLDLOCK)
JOIN dbo.Process p ON p.IDApplication=b.IDApplication AND p.ProcessName=@processName
WHERE b.IDBatch=@id AND b.IDApplication IN (2,@app) AND b.Note=@note
'@ @{id=$id; app=[int]$id; note=$marker; processName=$processName}))
    if ($batch.Count -ne 1 -or $batch[0].Path.TrimEnd('\') -ne $directory) {
        throw [ArgumentException]::new('Expected an app-created fixture batch and one matching named process.')
    }
    $batch = $batch[0]
    if ($processId -and $batch.IDProcess -ne $processId) {
        throw [ArgumentException]::new('The named process does not match the configured process ID.')
    }
    Assert-WorkflowStatuses @($batch.StartStatus,$batch.Exe,$batch.EndInt,$batch.EndCor)
    $phase = if ($batch.Status -eq $batch.StartStatus) { 'READY' }
             elseif ($batch.Status -eq $batch.Exe) { 'IN_VALIDATION' }
             elseif ($batch.Status -eq $batch.EndInt) { 'PAUSED' }
             elseif ($batch.Status -eq $batch.EndCor) { 'DONE' }
             elseif ($batch.Status -eq 'EXPORTED') { 'EXPORTED' }
    if (-not $phase) { throw [ArgumentException]::new('The batch status does not belong to the selected validation process.') }
    Assert-LocalItem $directory
    $server = Join-Path $directory 'Data.mdb'
    $work = Join-Path $directory "$id.mdb"
    Assert-LocalItem $server
    if (Test-Path -LiteralPath $work) { Assert-LocalItem $work }
    $owned = $batch.Status -eq $batch.Exe -and $batch.LockUser -eq $operator -and $batch.LockStation -eq $station
    if ($Request.action -notin 'read','published','open','record-export' -and -not $owned) {
        throw [ArgumentException]::new('Open the batch before making changes.')
    }
    $data = if ($owned -and $Request.action -ne 'published') { $work } else { $server }
    $fields = @(Read-Rows (New-Command "SELECT IDField,Name,Label,Picture,CharType,Source,OnCheck,PreProc,PostProc,MaxLength,COALESCE(DATALENGTH(CompiledScript),0) AS CompiledSize FROM dbo.Fields WHERE IDApplication=@app AND FEnabled=1 AND FVisible=1 ORDER BY Serial,IDField" @{app=[int]$batch.IDApplication}))
    if ($fields.Count -notin 1,2 -or $fields[0].Name -cne 'REFERENCE' -or $fields[0].Picture -cne '^[0-9]{4}$' -or $fields[0].CharType -ne 'R' -or $fields[0].MaxLength -ne 4 -or $fields[0].Source -or $fields[0].CompiledSize) {
        throw [ArgumentException]::new('This batch requires a field definition or script the app does not support.')
    }
    $multi = $fields.Count -eq 2
    $fill = $fields[0].OnCheck -ceq $fillRule
    if ($fill -and (-not $multi -or $fields[0].PostProc -cne $fillMapping -or $fields[0].PreProc)) {
        throw [ArgumentException]::new('The lookup is missing its supported field mapping.')
    }
    if ($multi) {
        $box = $fields[1]
        if ($batch.IDApplication -eq 2 -or $box.Name -cne 'BOX_CODE' -or $box.Picture -cne '^[0-9]{3}$' -or
            $box.CharType -ne 'R' -or $box.MaxLength -ne 3 -or $box.Source -or $box.CompiledSize -or
            $box.OnCheck -or $box.PreProc -or $box.PostProc -or ($fields[0].OnCheck -and -not $fill)) {
            throw [ArgumentException]::new('This batch requires an unsupported second field definition.')
        }
    }
    $scripted = $fields[0].OnCheck -ceq $lookupRule
    $picker = $fields[0].OnCheck -ceq $pickerRule
    if (($fields[0].OnCheck -and ($batch.IDApplication -eq 2 -or (-not $scripted -and -not $picker -and -not $fill))) -or
        (-not $scripted -and -not $fill -and ($fields[0].PreProc -or $fields[0].PostProc))) {
        throw [ArgumentException]::new('The field has an unsupported lookup rule or message hook.')
    }
    $pre = Read-MessageHook ([string]$fields[0].PreProc)
    $post = if (-not $fill) { Read-MessageHook ([string]$fields[0].PostProc) }
    $rows = @(Read-Documents $data)
    if ($batch.NDoc -ne 2 -or $batch.NPag -ne 2 -or $batch.NImg -ne 2 -or $rows.Count -ne (2 * $fields.Count)) {
        throw [ArgumentException]::new('Expected the two numbered fixture documents.')
    }
    $documents = @(foreach ($position in 1,2) {
        $expectedImage = if ($position -eq 1) { 'reference.tif' } else { 'reference-2.tif' }
        $image = Join-Path $directory $expectedImage
        Assert-LocalItem $image
        $items = @(foreach ($field in $fields) {
            $entries = @($rows | Where-Object { $_.RecNum -eq $position -and $_.IDDoc -eq $position -and $_.IDField -eq $field.IDField })
            if ($entries.Count -ne 1 -or $entries[0].FieldName -cne $field.Name -or $entries[0].Status -notin 0,1 -or $entries[0].ImageName -cne $expectedImage) {
                throw [ArgumentException]::new('The Jet data does not match the expected document, field or image.')
            }
            @{id=[int]$field.IDField; name=$field.Name; label=$field.Label; digits=[int]$field.MaxLength;
                value=[string]$entries[0].FieldValue; status=[int]$entries[0].Status}
        })
        $status = if ($items | Where-Object status -ne 0) { 1 } else { 0 }
        @{position=$position; document=$position; value=$items[0].value; status=$status; image=$image; fields=$items}
    })
    switch ($Request.action) {
        'record-export' { return (Record-Export $batch $phase $documents) }
        { $_ -in 'read','published' } {
            $confirmed = @($documents | Where-Object status -eq 0).Count
            $next = $documents | Where-Object status -ne 0 | Select-Object -First 1
            if (-not $next) { $next = $documents[-1] }
            return @{batch=@{id=[int]$id; name=$batch.Name; state=$phase; sql_state=$batch.Status; application_id=$batch.IDApplication;
                process_id=$batch.IDProcess; position=$next.position; total=$documents.Count; confirmed=$confirmed;
                locked=[bool]($batch.LockUser -or $batch.LockStation); editable=$owned; scripted=$scripted;
                hooks=[bool]($pre -or $post); picker=$picker; lookup_fill=$fill}; documents=$documents}
        }
        'open' {
            if ($owned) { return @{} }
            if ($batch.Status -notin @($batch.StartStatus,$batch.EndInt) -or $batch.LockUser -or $batch.LockStation) {
                throw [ArgumentException]::new('This batch is unavailable or locked.')
            }
            Copy-Item -LiteralPath $server -Destination $work -Force
            $parameters = @{state=$batch.Exe; owner=$operator; station=$station; id=$id}
            $cmd = New-Command 'UPDATE dbo.Batches SET Status=@state,LockUser=@owner,LockStation=@station WHERE IDBatch=@id' $parameters
            $null = $cmd.ExecuteNonQuery()
            return @{}
        }
        'confirm' {
            $value = [string]$Request.value
            $message = Get-HookMessage $pre $value
            $row = $documents | Where-Object position -eq ([int]$Request.position)
            if (-not $row) { throw [ArgumentException]::new('Document position is invalid.') }
            if ($multi -and $null -eq $Request.field_id) {
                throw [ArgumentException]::new('Choose a field to confirm.')
            }
            $targetId = if ($null -eq $Request.field_id) { $fields[0].IDField } else { [int]$Request.field_id }
            $target = $row.fields | Where-Object id -eq $targetId
            if (-not $target) { throw [ArgumentException]::new('That field is not available on this document.') }
            $fillsRow = $fill -and $target.name -ceq 'REFERENCE'
            if ($picker -or $fillsRow) {
                if (-not [regex]::IsMatch($value, '\A[0-9]{1,4}\z')) {
                    return @{error='Enter one to four digits to search for a reference.'; field_message=$message}
                }
                $lookupSql = if ($fillsRow) {
                    'SELECT Code AS code, BoxCode AS box_code, Description AS description FROM dbo.ReaStandaloneFillResults WHERE Code LIKE @prefix ORDER BY Code'
                } else {
                    'SELECT Code AS code, Description AS description FROM dbo.ReaStandaloneLookupResults WHERE Code LIKE @prefix ORDER BY Code'
                }
                $choices = @(Read-Rows (New-Command $lookupSql @{prefix=($value + '%')}))
                if (-not $choices.Count) {
                    return @{error='No matching references. Check the digits and try again.'; field_message=$message}
                }
                if ($Request.selection) {
                    $selected = $choices | Where-Object code -ceq ([string]$Request.selection)
                    if (-not $selected) {
                        return @{error='That result is no longer available. Search again.'; field_message=$message}
                    }
                    if ($fillsRow -and $Request.selection_box -cne $selected.box_code) {
                        return @{error='That result changed. Search again to review the new box code.'; field_message=$message}
                    }
                } elseif ($choices.Count -gt 1) {
                    return @{choices=$choices}
                } else {
                    $selected = $choices[0]
                }
                $value = [string]$selected.code
            }
            if (-not [regex]::IsMatch($value, '\A[0-9]{' + $target.digits + '}\z')) {
                $errorText = if ($target.name -eq 'BOX_CODE') { 'Box code must contain exactly three digits (0–9).' }
                             else { 'Reference must contain exactly four digits (0–9).' }
                return @{error=$errorText; field_message=$message}
            }
            if ($scripted) {
                $check = New-Command 'SELECT 1 FROM dbo.ReaStandaloneBlockedReferenceCodes WHERE Code=@code' @{code=[string]$Request.value}
                if ($check.ExecuteScalar() -eq 1) {
                    return @{error='Reference is blocked by the SQL lookup rule.'; field_message=$message}
                }
            }
            if ($post) { $message = Get-HookMessage $post $value }
            $updates = @(@{id=$target.id; value=$value})
            if ($fillsRow) {
                $boxField = $row.fields | Where-Object name -CEQ 'BOX_CODE'
                $boxValue = [string]$selected.box_code
                if (-not [regex]::IsMatch($boxValue, '\A[0-9]{3}\z')) {
                    return @{error='The lookup row has an invalid box code. No fields were saved.'; field_message=$message}
                }
                $updates += @{id=$boxField.id; value=$boxValue}
            }
            $jet = Open-Jet $work $true
            try {
                $cmd = $jet.CreateCommand()
                $cmd.CommandText = 'UPDATE [Data] SET FieldValue=?,Status=0,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=?'
                $valueParameter = $cmd.Parameters.AddWithValue('value',$value)
                $null = $cmd.Parameters.AddWithValue('user',$operator)
                $null = $cmd.Parameters.AddWithValue('rec',[int]$row.position)
                $null = $cmd.Parameters.AddWithValue('doc',[int]$row.document)
                $idParameter = $cmd.Parameters.AddWithValue('field',[int]$target.id)
                $jetTx = $jet.BeginTransaction()
                $cmd.Transaction = $jetTx
                try {
                    foreach ($update in $updates) {
                        $valueParameter.Value = $update.value
                        $idParameter.Value = [int]$update.id
                        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Jet update did not match exactly one field.' }
                    }
                    $jetTx.Commit()
                } finally { $jetTx.Dispose() }
            } finally { $jet.Dispose() }
            return @{field_message=$message}
        }
        { $_ -in 'pause','finish' } {
            if ($_ -eq 'finish' -and ($documents | Where-Object status -ne 0)) {
                throw [ArgumentException]::new('Confirm every document before completing the batch.')
            }
            $state = if ($_ -eq 'pause') { $batch.EndInt } else { $batch.EndCor }
            $publication = [Guid]::NewGuid().ToString('N')
            $staged = Join-Path $directory "$publication.pending"
            Copy-Item -LiteralPath $work -Destination $staged
            [IO.File]::Replace($staged, $server, (Join-Path $directory "$publication.backup.mdb"))
            $parameters = @{state=$state; owner=$operator; station=$station; id=$id}
            $cmd = New-Command "UPDATE dbo.Batches SET Status=@state,LockUser=N'',LockStation=N'',ModDate=GETDATE(),ModUser=@owner,ModStation=@station WHERE IDBatch=@id" $parameters
            $null = $cmd.ExecuteNonQuery()
            return @{}
        }
        default { throw [ArgumentException]::new('Unknown legacy batch operation.') }
    }
}

try {
    if ([Environment]::Is64BitProcess) { throw 'Jet requires 32-bit PowerShell.' }
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $id = [string]$request.id
    if (($request.action -ne 'monitor-list' -and $id -notmatch '^[1-9][0-9]{7}$') -or $request.action -notin 'monitor-list','create','create-scripted','create-hooks','create-workflow','create-picker','create-multi','create-fill','read','published','open','confirm','pause','finish','record-export') {
        throw [ArgumentException]::new('Invalid legacy fixture request.')
    }
    $defaultProcess = 'REA Validation'
    $processName = if ($null -eq $request.process_name) { $defaultProcess } else { [string]$request.process_name }
    $processId = 0
    if ([string]::IsNullOrWhiteSpace($processName) -or $processName.Length -gt 128 -or
        ($null -ne $request.process_id -and (-not [int]::TryParse([string]$request.process_id,[ref]$processId) -or $processId -le 0))) {
        throw [ArgumentException]::new('Provide a nonempty process name and an optional positive process ID.')
    }
    $root = Split-Path -Parent $PSScriptRoot
    $local = Join-Path $root '.local'
    Assert-LocalItem $local
    Assert-LocalItem (Join-Path $local 'documents')
    $sourceDir = Join-Path $local 'documents\1001'
    $copies = Join-Path $local 'legacy-validation'
    $null = New-Item -ItemType Directory -Path $copies -Force
    Assert-LocalItem $copies
    $directory = Join-Path $copies $id
    $marker = 'Optimo standalone legacy fixture copy of batch 1001'
    $lookupRule = 'SCRIPTSQL~SQLSERVER~~SELECT Code FROM dbo.ReaStandaloneBlockedReferenceCodes WHERE Code=''{REFERENCE}''~EXISTS'
    $pickerRule = 'SQLSERVER~~dbo.ReaStandaloneLookupResults~Code~LIKE'
    $fillRule = 'SQLSERVER~~dbo.ReaStandaloneFillResults~Code~LIKE'
    $fillMapping = 'BOX_CODE=GETTABLE(0,"BoxCode")'
    $operator = 'Optimo Legacy Fixture'
    $station = [Environment]::MachineName
    $connection = New-FixtureSqlConnection -Database CoreReaDvFixture
    $connection.Open()
    $transaction = $connection.BeginTransaction()
    try {
        $cmd = New-Command "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
        if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Wrong fixture marker.' }
        $result = Invoke-Batch $request
        $transaction.Commit()
        @{result=$result} | ConvertTo-Json -Compress -Depth 6
    } finally { $transaction.Dispose(); $connection.Dispose() }
} catch [ArgumentException] {
    $message = if ($_.InvocationInfo.Line.TrimStart().StartsWith('throw [ArgumentException]::new(')) {
        $_.Exception.Message
    } else {
        'The isolated SQL Server or Jet provider rejected a batch operation.'
    }
    @{error=$message} | ConvertTo-Json -Compress
} catch {
    # Provider errors may contain file paths or database settings.
    @{error='Cannot access the isolated SQL Server or Jet batch. Check that the marked fixture is running and the batch files are available.';
      diagnostic=@{line=$_.InvocationInfo.ScriptLineNumber; type=$_.Exception.GetBaseException().GetType().Name;
                   number=$_.Exception.GetBaseException().Number}} | ConvertTo-Json -Compress
}
