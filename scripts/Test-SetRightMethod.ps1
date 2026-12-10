param([Parameter(Mandatory)][ValidateRange(10000000,99999999)][int]$BatchId)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) { throw 'Use 32-bit Windows PowerShell.' }
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
Add-Type -AssemblyName System.Windows.Forms

$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root '.local/runtime/document-test-original/DataValidation.exe'
$hash = 'bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0'
$mvid = [Guid]'d74808a9-03f2-4e3f-b101-c198aff91fa6'
if ((Get-FileHash -LiteralPath $exe).Hash -ne $hash) { throw 'Unexpected DataValidation build.' }
$assembly = [Reflection.Assembly]::LoadFrom($exe)
if ($assembly.ManifestModule.ModuleVersionId -ne $mvid) { throw 'Unexpected DataValidation MVID.' }
$method = $assembly.ManifestModule.ResolveMethod(0x06000287)
if ($method.Name -cne 'ElaboraScript' -or $method.DeclaringType.FullName -cne 'ForService.frmMainDV') {
    throw 'Unexpected script method.'
}

$fields = [Data.DataSet]::new()
$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $sql.Open()
    $cmd = $sql.CreateCommand()
    $cmd.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $cmd.CommandText = @'
SELECT f.* FROM dbo.Fields f JOIN dbo.Batches b ON b.IDApplication=f.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=@app AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001'
ORDER BY f.Serial
'@
    $null = $cmd.Parameters.AddWithValue('@batch',[string]$BatchId)
    $null = $cmd.Parameters.AddWithValue('@app',$BatchId)
    $adapter = [Data.SqlClient.SqlDataAdapter]::new($cmd)
    try {
        if ($adapter.Fill($fields,'Fields') -ne 3 -or
            $fields.Tables['Fields'].Rows[2]['Name'] -cne 'BATCH_NUMBER' -or
            -not $fields.Tables['Fields'].Rows[2]['BatchField']) { throw 'A disposable new-numeric-codes batch is required.' }
    } finally { $adapter.Dispose(); $cmd.Dispose() }
} finally { $sql.Dispose() }

function Read-SetRightRows($Connection) {
    $query = $Connection.CreateCommand()
    $query.CommandText = 'SELECT RecNum,IDDoc,FieldName,FieldValue,Status FROM [Data] ORDER BY RecNum,IDDoc,FieldName'
    $reader = $query.ExecuteReader()
    try {
        while ($reader.Read()) {
            [ordered]@{record=$reader[0]; document=$reader[1]; field=$reader[2]; value=$reader[3]; status=$reader[4]}
        }
    } finally { $reader.Dispose(); $query.Dispose() }
}

$source = Join-Path $root ".local/legacy-validation/$BatchId/Data.mdb"
foreach ($relative in '.local','.local/evidence','.local/legacy-validation',".local/legacy-validation/$BatchId",".local/legacy-validation/$BatchId/Data.mdb") {
    if ((Get-Item -LiteralPath (Join-Path $root $relative)).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Use local fixture files and directories without links.'
    }
}
$beforeHash = (Get-FileHash -LiteralPath $source).Hash
$copy = Join-Path $root ('.local/evidence/setright-method-' + [Guid]::NewGuid().ToString('N') + '.mdb')
Copy-Item -LiteralPath $source -Destination $copy
$builder = [Data.OleDb.OleDbConnectionStringBuilder]::new()
$builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
$builder['Data Source'] = [string]$copy
$jet = [Data.OleDb.OleDbConnection]::new($builder.ConnectionString)
$type = $method.DeclaringType
$flags = [Reflection.BindingFlags]'Instance,Public,NonPublic'
$form = [Activator]::CreateInstance($type)
$panel = [Windows.Forms.Panel]::new()
try {
    $jet.Open()
    $cmd = $jet.CreateCommand()
    try {
        $cmd.CommandText = "UPDATE [Data] SET FieldValue='111',Status=1 WHERE FieldName='BATCH_NUMBER' AND RecNum=0 AND IDDoc=0"
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one shared test row.' }
        $cmd.CommandText = "UPDATE [Data] SET FieldValue='000000222',Status=1 WHERE FieldName='DOCUMENT_NUMBER' AND RecNum=2 AND IDDoc=2"
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one document test row.' }
    }
    finally { $cmd.Dispose() }
    $before = @(Read-SetRightRows $jet)
    $target = [Windows.Forms.TextBox]::new()
    $target.Name = 'BATCH_NUMBER'
    $target.Text = '007'
    $panel.Controls.Add($target)
    $document = [Windows.Forms.TextBox]::new()
    $document.Name = 'DOCUMENT_NUMBER'
    $document.Text = '000000333'
    $panel.Controls.Add($document)
    $type.GetField('PannelloDataEntry',$flags).SetValue($form,$panel)
    $type.GetField('cn',$flags).SetValue($form,$jet)
    $type.GetField('dsCampi',$flags).SetValue($form,$fields)
    $type.GetField('cColoreCampoCorretto',$flags).SetValue($form,[Drawing.Color]::PaleGreen)
    foreach ($item in @{IDCampoCorrente=2; IDDocumentoCorrente=2; RecordCorrente=2}.GetEnumerator()) {
        $field = $type.GetField($item.Key,$flags)
        $field.SetValue($form,[Convert]::ChangeType($item.Value,$field.FieldType))
    }
    $user = $type.GetField('UtenteCorrente',$flags).GetValue($form)
    $user.GetType().GetField('Nome').SetValue($user,'REA SetRight Probe')
    $arguments = [object[]]@('SETRIGHT(BATCH_NUMBER)~SETRIGHT(DOCUMENT_NUMBER)','')
    $null = $method.Invoke($form,$arguments)
    if ($arguments[1]) { throw 'The compiled SETRIGHT method reported an error.' }
    if ($target.Text -cne '007' -or $target.BackColor -ne [Drawing.Color]::PaleGreen -or
        $document.Text -cne '000000333' -or $document.BackColor -ne [Drawing.Color]::PaleGreen) {
        throw 'The target control value or confirmed color did not match.'
    }
} finally { $panel.Dispose(); $form.Dispose(); $jet.Dispose(); $fields.Dispose() }

$jet = [Data.OleDb.OleDbConnection]::new($builder.ConnectionString)
try {
    $jet.Open()
    $after = @(Read-SetRightRows $jet)
} finally { $jet.Dispose() }
$old = @($before | Where-Object { $_.field -ceq 'BATCH_NUMBER' -or ($_.field -ceq 'DOCUMENT_NUMBER' -and $_.document -eq 2) })
$new = @($after | Where-Object { $_.field -ceq 'BATCH_NUMBER' -or ($_.field -ceq 'DOCUMENT_NUMBER' -and $_.document -eq 2) })
if (($old.value -join ',') -cne '111,000000222' -or ($old.status -join ',') -cne '1,1' -or
    ($new.value -join ',') -cne '007,000000333' -or ($new.status -join ',') -cne '1,0' -or
    ($new.record -join ',') -cne '0,2' -or ($new.document -join ',') -cne '0,2' -or
    (ConvertTo-Json @($before | Where-Object { $_ -notin $old }) -Compress) -cne
    (ConvertTo-Json @($after | Where-Object { $_ -notin $new }) -Compress)) {
    throw 'The SETRIGHT Jet before/after pair did not match.'
}
if ((Get-FileHash -LiteralPath $source).Hash -ne $beforeHash) { throw 'The original fixture batch changed.' }
@{method='0x06000287'; writer='0x060002dc'; sha256=$hash; mvid=$mvid; before=$old; after=$new;
  other_rows_unchanged=$true; source_unchanged=$true} | ConvertTo-Json -Depth 4 -Compress
