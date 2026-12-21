function Test-MonitorFieldEditBatch($Batch) {
    return ($Batch.Note -ceq $marker -and $Batch.IDApplication -ne 2 -and
        -not $Batch.LockUser -and -not $Batch.LockStation -and $Batch.Status -cin 'READY','PAUSED')
}

function Get-MonitorNoteField($Batch, [bool]$Shared = $false) {
    if (-not (Test-MonitorFieldEditBatch $Batch)) { return }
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

function Get-MonitorDocumentTypeRule($Batch, [switch]$ForUpdate) {
    if (-not (Test-MonitorFieldEditBatch $Batch)) { return }
    $hold = if ($ForUpdate) { 'WITH (HOLDLOCK)' } else { '' }
    $fields = @(Read-Rows (New-Command @"
SELECT IDField,Name,CharType,MaxLength,Picture,[List],DocField,
       CONVERT(bit,CASE WHEN BatchField=0 AND FEnabled=1 AND FVisible=1 AND FRequired=1
         AND COALESCE(FixedLength,0)=0 AND COALESCE(Uppercase,0)=0 AND COALESCE(Source,N'')=N''
         AND COALESCE(OnCheck,N'')=N'' AND COALESCE(PreProc,N'')=N'' AND COALESCE(PostProc,N'')=N''
         AND COALESCE(DATALENGTH(CompiledScript),0)=0 THEN 1 ELSE 0 END) AS PlainDocumentField
FROM dbo.Fields $hold WHERE IDApplication=@app ORDER BY Serial,IDField
"@ @{app=[int]$Batch.IDApplication}))
    if ($fields.Count -ne 3 -or ($fields.Name -join ',') -cne 'REFERENCE,DOCUMENT_TYPE,DOCUMENT_SUBTYPE') { return }
    $reference, $parent, $child = $fields
    if (-not $reference.PlainDocumentField -or $reference.CharType -cne 'R' -or
        $reference.Picture -cne '^[0-9]{4}$' -or $reference.MaxLength -ne 4) { return }
    foreach ($field in $parent, $child) {
        if (-not $field.PlainDocumentField -or -not $field.DocField -or $field.CharType -cne 'L' -or [string]$field.Picture) { return }
    }
    $choices = ([string]$parent.List).Split('~')
    $groups = ([string]$child.List).Split('~')
    if ($choices[0] -ceq 'DEPENDENT' -or -not (Test-FixtureListChoices $choices $parent.MaxLength) -or
        $groups.Count -ne ($choices.Count + 2) -or $groups[0] -cne 'DEPENDENT' -or $groups[1] -cne $parent.Name) { return }
    try { $mapping = Read-FixtureDependentChoices @($groups | Select-Object -Skip 2) $choices $child.MaxLength }
    catch [ArgumentException] { return }
    return @{parent=$parent; child=$child; options=$choices; mapping=$mapping}
}

function Get-MonitorSubtypeChoices($Rule, $DocumentRows) {
    $parents = @($DocumentRows | Where-Object IDField -eq $Rule.parent.IDField)
    $children = @($DocumentRows | Where-Object IDField -eq $Rule.child.IDField)
    if ($parents.Count -ne 1 -or $children.Count -ne 1 -or
        $parents[0].FieldName -cne $Rule.parent.Name -or $children[0].FieldName -cne $Rule.child.Name -or
        $parents[0].RecNum -lt 1 -or $parents[0].RecNum -ne $children[0].RecNum -or
        $parents[0].Status -ne 0 -or $children[0].Status -notin 0,1) { return }
    $type = [string]$parents[0].FieldValue
    if ($type -cin $Rule.options) { return $Rule.mapping[$type] }
}

function Set-MonitorField($Request, $Publication) {
    if ($Request.document -isnot [int] -or $Request.document -lt 0 -or
        $Request.field_id -isnot [int] -or $Request.row_version -isnot [string] -or
        $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Refresh Monitor and select one supported field.')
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
    if (-not $shared) {
        $orders = Read-PageOrders $published
        if ($orders[0]) {
            $activeDocuments = @($orders[0].Split(';') | ForEach-Object { [int]($_ -split '=',2)[0] })
            if ($Request.document -notin $activeDocuments) {
                throw [ArgumentException]::new('Select a document in the published batch.')
            }
        }
    }
    $documentRows = @(Read-Documents $published | Where-Object IDDoc -eq $Request.document)
    if (-not $shared -and @($documentRows | Where-Object { $_.IDField -ne 0 -and $_.Status -eq 99 }).Count) {
        throw [ArgumentException]::new('Restore the deleted document in DataValidation before editing it.')
    }
    $field = Get-MonitorNoteField $batch $shared
    $documentType = $null
    $documentSubtype = $null
    if (-not $shared -and (-not $field -or $field.IDField -ne $Request.field_id)) {
        $rule = Get-MonitorDocumentTypeRule $batch -ForUpdate
        if ($rule -and $rule.parent.IDField -eq $Request.field_id) {
            $documentType = $rule
            $field = $rule.parent
        } elseif ($rule -and $rule.child.IDField -eq $Request.field_id) {
            $documentSubtype = $rule
            $field = $rule.child
        }
    }
    if (-not $field -or $field.IDField -ne $Request.field_id) {
        throw [ArgumentException]::new('Select an editable document note, shared batch note, Document type or Document subtype on a READY or PAUSED fixture batch.')
    }
    $value = $Request.value
    if ($documentType) {
        if ($value -isnot [string] -or $value -cnotin $documentType.options) {
            throw [ArgumentException]::new('Choose a configured Document type.')
        }
    } elseif (-not $documentSubtype -and -not (Test-PlainFixtureText $value $field.MaxLength)) {
        throw [ArgumentException]::new(('Enter required text on one line (maximum {0} characters).' -f $field.MaxLength))
    }
    if ($documentSubtype) {
        $choices = @(Get-MonitorSubtypeChoices $documentSubtype $documentRows)
        if (-not $choices.Count) {
            throw [ArgumentException]::new('Confirm the published Document type in DataValidation before editing its subtype.')
        }
        if ($value -isnot [string] -or $value -cnotin $choices) {
            throw [ArgumentException]::new('Choose a subtype available for the confirmed Document type.')
        }
    }
    $rows = @($documentRows | Where-Object IDField -eq $field.IDField)
    if ($rows.Count -ne 1 -or $rows[0].FieldName -cne $field.Name -or
        (($shared -and $rows[0].RecNum -ne 0) -or (-not $shared -and $rows[0].RecNum -lt 1)) -or $rows[0].Status -notin 0,1) {
        throw [ArgumentException]::new('The published field could not be identified.')
    }
    if ([string]$rows[0].FieldValue -ceq $value) { return @{changed=$false} }
    $updates = @(@{field=[int]$field.IDField; value=$value})
    $resetSubtype = $false
    if ($documentType) {
        $children = @($documentRows | Where-Object IDField -eq $documentType.child.IDField)
        if ($children.Count -ne 1 -or $children[0].FieldName -cne $documentType.child.Name -or
            $children[0].RecNum -ne $rows[0].RecNum -or $children[0].Status -notin 0,1) {
            throw [ArgumentException]::new('The published Document subtype could not be identified.')
        }
        $subtype = [string]$children[0].FieldValue
        if ($subtype -cnotin $documentType.mapping[$value] -and ($subtype -cne '' -or $children[0].Status -eq 0)) {
            $updates += @{field=[int]$documentType.child.IDField; value=''}
            $resetSubtype = $true
        }
    }

    $prefix = Join-Path $selection.directory ([Guid]::NewGuid().ToString('N'))
    $Publication.staged = "$prefix.pending"
    $Publication.published = $published
    $Publication.backup = "$prefix.backup.mdb"
    $Publication.working = $working
    $Publication.workBackup = "$prefix.review.backup.mdb"
    [IO.File]::Copy($published, $Publication.staged)
    $jet = Open-Jet $Publication.staged $true
    try {
        $jetTx = $jet.BeginTransaction()
        $cmd = $jet.CreateCommand()
        $cmd.Transaction = $jetTx
        $cmd.CommandText = 'UPDATE [Data] SET FieldValue=?,Status=1,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=?'
        $valueParameter = $cmd.Parameters.Add('value',[Data.OleDb.OleDbType]::VarWChar,255)
        $null = $cmd.Parameters.AddWithValue('user',[string]$actor.UserName)
        $null = $cmd.Parameters.AddWithValue('record',[int]$rows[0].RecNum)
        $null = $cmd.Parameters.AddWithValue('document',[int]$Request.document)
        $fieldParameter = $cmd.Parameters.Add('field',[Data.OleDb.OleDbType]::Integer)
        try {
            foreach ($update in $updates) {
                $valueParameter.Value = $update.value
                $fieldParameter.Value = $update.field
                if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one Jet field per update.' }
            }
            $jetTx.Commit()
        } finally { $cmd.Dispose(); $jetTx.Dispose() }
    } finally { $jet.Dispose() }
    $scope = if ($shared) { 'Batch' } else { "Document $($Request.document)" }
    $notes = "$scope / $($field.Name)"
    if ($resetSubtype) { $notes += ' / DOCUMENT_SUBTYPE reset' }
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
        notes=$notes
    }
    try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
    if ($hasWorking) { [IO.File]::Move($working, $Publication.workBackup) }
    [IO.File]::Replace($Publication.staged, $published, $Publication.backup)
    if ($documentType) { return @{changed=$true; subtype_reset=$resetSubtype} }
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
