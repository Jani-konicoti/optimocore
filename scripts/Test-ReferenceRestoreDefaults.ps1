# Invoke the original restore method on scratch Jet data using one disposable job.
param([Parameter(Mandatory=$true)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId)

$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4 -or [Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') {
    throw 'Run in 32-bit Windows PowerShell with -STA.'
}
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.local/runtime/document-test-original'
$exe = Join-Path $runtime 'DataValidation.exe'
$index = Get-Content -LiteralPath (Join-Path $root 'docs/evidence-index.json') -Raw | ConvertFrom-Json
foreach ($name in 'DataValidation.exe','Utility.dll') {
    $file = Join-Path $runtime $name
    if ((Get-FileHash -LiteralPath $file).Hash -ne ($index.artifacts | Where-Object name -eq $name).sha256) {
        throw "Unexpected hash for $name."
    }
}
$assembly = [Reflection.Assembly]::LoadFrom($exe)
if ($assembly.ManifestModule.ModuleVersionId -ne [Guid]'d74808a9-03f2-4e3f-b101-c198aff91fa6') {
    throw 'Unexpected DataValidation MVID.'
}
$restore = $assembly.ManifestModule.ResolveMethod(0x060002f4)
if ($restore.Name -ne 'RipristinoRecord' -or $restore.DeclaringType.FullName -ne 'ForService.frmMainDV') {
    throw 'Unexpected compiled restore method.'
}

$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
$connectionString = $sql.ConnectionString
$jet = $form = $null
$defaults = @{}
$configured = $false
try {
    $sql.Open()
    $cmd = $sql.CreateCommand()
    $cmd.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $cmd.Parameters.AddWithValue('@batch', $BatchId) | Out-Null
    $cmd.Parameters.AddWithValue('@app', [int]$BatchId) | Out-Null
    $cmd.CommandText = @'
SELECT f.Name,f.DefaultStatus
FROM dbo.Fields AS f
JOIN dbo.Batches AS b ON b.IDApplication=f.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=@app AND b.Status=N'READY'
  AND b.LockUser=N'' AND b.LockStation=N''
  AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001'
  AND (SELECT COUNT(*) FROM dbo.Batches WHERE IDApplication=@app)=1
'@
    $reader = $cmd.ExecuteReader()
    try { while ($reader.Read()) { $defaults[[string]$reader['Name']] = $reader['DefaultStatus'] } }
    finally { $reader.Dispose() }
    if ($defaults.Count -ne 2 -or -not $defaults.ContainsKey('REFERENCE') -or -not $defaults.ContainsKey('BOX_CODE')) {
        throw 'Use a fresh disposable two-field batch created with LegacyWorkspace.create(multi=True).'
    }
    foreach ($name in 'REFERENCE','BOX_CODE') {
        $value = if ($defaults[$name] -is [DBNull]) { 'NULL' } else { $defaults[$name] }
        Write-Output "Original fixture default: $name=$value"
    }

    $published = Join-Path $root ".local/legacy-validation/$BatchId/Data.mdb"
    $publishedHash = (Get-FileHash -LiteralPath $published).Hash
    $scratch = Join-Path $root ('.local/evidence/restore-defaults-' + [Guid]::NewGuid().ToString('N') + '.mdb')
    Copy-Item -LiteralPath $published -Destination $scratch
    $cmd.CommandText = "UPDATE dbo.Fields SET DefaultStatus=CASE WHEN Name=N'REFERENCE' THEN 1 ELSE 0 END WHERE IDApplication=@app AND Name IN (N'REFERENCE',N'BOX_CODE')"
    $configured = $true
    if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected exactly two configured defaults.' }

    $builder = New-Object Data.OleDb.OleDbConnectionStringBuilder
    $builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
    $builder['Data Source'] = [string]$scratch
    $jet = New-Object Data.OleDb.OleDbConnection $builder.ConnectionString
    $jet.Open()
    $query = $jet.CreateCommand()
    $query.CommandText = "UPDATE [Data] SET Status=99, FieldValue=IIF(FieldName='BOX_CODE','123',IIF(RecNum=1,'5678','')), OCRStatus=IIF(RecNum=2 AND FieldName='REFERENCE',3,Null) WHERE RecNum IN (1,2) AND FieldName IN ('REFERENCE','BOX_CODE')"
    if ($query.ExecuteNonQuery() -ne 4) { throw 'Expected four scratch fields.' }

    $type = $restore.DeclaringType
    $form = [Activator]::CreateInstance($type)
    $flags = [Reflection.BindingFlags]'Instance,Public,NonPublic'
    $type.GetField('sStringConnectionSQL',$flags).SetValue($form,[Convert]::ChangeType($connectionString,[string]))
    $type.GetField('IDApplicazione',$flags).SetValue($form,[int]$BatchId)
    $type.GetField('cn',$flags).SetValue($form,$jet)
    foreach ($record in 1,2) {
        $argsForRestore = [object[]]@($record, '', $false)
        if (-not $restore.Invoke($form,$argsForRestore)) { throw "Original restore failed on scratch record $record." }
    }

    $query.CommandText = "SELECT COUNT(*) FROM [Data] WHERE (FieldName='BOX_CODE' AND RecNum IN (1,2) AND FieldValue='123' AND Status=0 AND OCRStatus IS NULL) OR (FieldName='REFERENCE' AND Status=1 AND ((RecNum=1 AND FieldValue='5678' AND OCRStatus IS NULL) OR (RecNum=2 AND FieldValue='' AND OCRStatus=3)))"
    if ($query.ExecuteScalar() -ne 4) { throw 'Restore did not preserve values and OCR flags while applying the two defaults.' }
    if ((Get-FileHash -LiteralPath $published).Hash -ne $publishedHash) { throw 'The disposable published MDB changed.' }
    Write-Output "PASS: Original restore on batch $BatchId scratch Jet wrote REFERENCE=1 and BOX_CODE=0. Saved values and OCRStatus=3 were unchanged."
} finally {
    try {
        if ($configured) {
            $cmd.CommandText = 'UPDATE dbo.Fields SET DefaultStatus=@value WHERE IDApplication=@app AND Name=@name'
            $valueParameter = $cmd.Parameters.Add('@value',[Data.SqlDbType]::Int)
            $nameParameter = $cmd.Parameters.Add('@name',[Data.SqlDbType]::NVarChar,255)
            foreach ($name in $defaults.Keys) {
                $nameParameter.Value = $name
                $valueParameter.Value = $defaults[$name]
                if ($cmd.ExecuteNonQuery() -ne 1) { throw "Could not restore the disposable default for $name." }
            }
        }
    } finally {
        if ($null -ne $jet) { $jet.Dispose() }
        if ($null -ne $form) { $form.Dispose() }
        $sql.Dispose()
    }
}
