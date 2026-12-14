function Get-MonitorNoteField($Batch, [bool]$Shared = $false) {
    if ($Batch.Note -cne $marker -or $Batch.IDApplication -eq 2 -or
        $Batch.LockUser -or $Batch.LockStation -or $Batch.Status -cnotin 'READY','PAUSED') { return }
    $fields = @(Read-Rows (New-Command @'
SELECT IDField,MaxLength,Name,BatchField FROM dbo.Fields
WHERE IDApplication=@app AND Name=@name AND CharType=N'S'
  AND DocField=@documentScope AND BatchField=@batchScope AND FEnabled=1 AND FVisible=1 AND FRequired=1
  AND MaxLength BETWEEN 1 AND 255 AND COALESCE(FixedLength,0)=0 AND COALESCE(Uppercase,0)=0
  AND COALESCE(Picture,N'')=N'' AND COALESCE([List],N'')=N'' AND COALESCE(Source,N'')=N''
  AND COALESCE(OnCheck,N'')=N'' AND COALESCE(PreProc,N'')=N'' AND COALESCE(PostProc,N'')=N''
  AND COALESCE(DATALENGTH(CompiledScript),0)=0
'@ @{app=[int]$Batch.IDApplication; name=$(if ($Shared) { 'BATCH_NOTE' } else { 'DOCUMENT_NOTE' });
     documentScope=(-not $Shared); batchScope=$Shared}))
    if ($fields.Count -eq 1) { return $fields[0] }
}

function Set-MonitorField($Request, $Publication) {
    if ($Request.document -isnot [int] -or $Request.document -lt 0 -or
        $Request.field_id -isnot [int] -or $Request.row_version -isnot [string] -or
        $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Refresh Monitor and select one supported note.')
    }
    $id = [string]$Request.id
    # Serialize with review acquisition and other writers until the publication commits.
    $reserve = New-Command 'SELECT IDBatch FROM dbo.Batches WITH (UPDLOCK,HOLDLOCK) WHERE IDBatch=@id' @{id=$id}
    try { $null = $reserve.ExecuteScalar() } finally { $reserve.Dispose() }
    $selection = Read-MonitorBatchHeader $id
    $batch = $selection.batch
    if ($batch.LockUser -or $batch.LockStation) {
        throw [ArgumentException]::new('This batch is locked. Refresh after it is released.')
    }
    if ($batch.snapshot_version -cne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before editing the field.')
    }
    $actor = Get-MonitorOperator $Request $batch 'field edit'
    if ($batch.DestUser -or $batch.DestLine) {
        if (($batch.DestUser -and $batch.DestUser -ne $actor.UserName) -or
            -not @(Find-FixtureReviewers $batch.IDApplication $actor.UserName $true $Request.password $batch.DestLine).Count) {
            throw [ArgumentException]::new('The assigned or site-eligible reviewer must edit this batch.')
        }
    }
    $published = Get-MonitorPublishedPath $selection.directory
    $working = Join-Path $selection.directory "$id.mdb"
    $hasWorking = Test-Path -LiteralPath $working
    if ($hasWorking) {
        Assert-LocalItem $working
        if ((Get-ExportFileHash $published) -ne (Get-ExportFileHash $working)) {
            throw [ArgumentException]::new('Resume and publish the unpublished working copy before editing a field.')
        }
    }
    $shared = $Request.document -eq 0
    $field = Get-MonitorNoteField $batch $shared
    if (-not $field -or $field.IDField -ne $Request.field_id) {
        throw [ArgumentException]::new('Select an editable document note or shared batch note on a READY or PAUSED fixture batch.')
    }
    $value = $Request.value
    if (-not (Test-PlainFixtureText $value $field.MaxLength)) {
        throw [ArgumentException]::new(('Enter required text on one line (maximum {0} characters).' -f $field.MaxLength))
    }
    $rows = @(Read-Documents $published | Where-Object {
        $_.IDDoc -eq $Request.document -and $_.IDField -eq $field.IDField -and $_.FieldName -ceq $field.Name
    })
    if ($rows.Count -ne 1 -or (($shared -and $rows[0].RecNum -ne 0) -or (-not $shared -and $rows[0].RecNum -lt 1)) -or $rows[0].Status -notin 0,1) {
        throw [ArgumentException]::new('The published note could not be identified.')
    }
    if ([string]$rows[0].FieldValue -ceq $value) { return @{changed=$false} }

    $prefix = Join-Path $selection.directory ([Guid]::NewGuid().ToString('N'))
    $Publication.staged = "$prefix.pending"
    $Publication.published = $published
    $Publication.backup = "$prefix.backup.mdb"
    $Publication.working = $working
    $Publication.workBackup = "$prefix.review.backup.mdb"
    [IO.File]::Copy($published, $Publication.staged)
    $jet = Open-Jet $Publication.staged $true
    try {
        $cmd = $jet.CreateCommand()
        $cmd.CommandText = 'UPDATE [Data] SET FieldValue=?,Status=1,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=?'
        $null = $cmd.Parameters.AddWithValue('value',$value)
        $null = $cmd.Parameters.AddWithValue('user',[string]$actor.UserName)
        $null = $cmd.Parameters.AddWithValue('record',[int]$rows[0].RecNum)
        $null = $cmd.Parameters.AddWithValue('document',[int]$Request.document)
        $null = $cmd.Parameters.AddWithValue('field',[int]$field.IDField)
        try {
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one Jet document note.' }
        } finally { $cmd.Dispose() }
    } finally { $jet.Dispose() }
    $cmd = New-Command @'
UPDATE dbo.Batches SET ModDate=GETDATE(),ModUser=@username,ModStation=@station
WHERE IDBatch=@id AND RowVersion=CONVERT(binary(8),@version,1) AND LockUser=N'' AND LockStation=N'';
IF @@ROWCOUNT <> 1 THROW 50000, 'Batch changed or locked.', 1;
INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                       BatchName,ProcessName,StationName,Activity,Status,UserName,Notes)
VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'MODIFICA CAMPO',@status,@username,@notes);
'@ @{
        id=$id; version=$Request.row_version; app=$actor.IDApplication; user=$actor.IDUser
        profile=$actor.IDUserProfile; application=$actor.ApplicationName; name=$batch.Name
        station=[Environment]::MachineName; status=$batch.Status; username=$actor.UserName
        notes=$(if ($shared) { "Batch / BATCH_NOTE" } else { "Document $($Request.document) / DOCUMENT_NOTE" })
    }
    try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
    if ($hasWorking) { [IO.File]::Move($working, $Publication.workBackup) }
    [IO.File]::Replace($Publication.staged, $published, $Publication.backup)
    return @{changed=$true}
}

function Undo-MonitorFieldPublication($Publication) {
    if (-not $Publication.staged) { return }
    if ([IO.File]::Exists($Publication.backup)) {
        [IO.File]::Replace($Publication.backup, $Publication.published, "$($Publication.staged).failed.mdb")
    }
    if ([IO.File]::Exists($Publication.workBackup)) {
        [IO.File]::Move($Publication.workBackup, $Publication.working)
    }
    [IO.File]::Delete($Publication.staged)
}
