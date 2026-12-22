param(
    [Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet(0,1,99)][int]$ReferenceStatus,
    [switch]$MarkReferenceMissing
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $sql.Open()
    $command = $sql.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@batch',$BatchId)
    $null = $command.Parameters.AddWithValue('@status',$ReferenceStatus)
    $command.CommandText = @'
UPDATE f SET DefaultStatus=CASE WHEN f.Name=N'REFERENCE' THEN @status ELSE 0 END
FROM dbo.Fields f JOIN dbo.Batches b ON b.IDApplication=f.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=CONVERT(int,@batch)
  AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001'
  AND b.LockUser=N'' AND b.LockStation=N''
  AND b.Status IN (N'READY',N'PAUSED') AND (@status<>99 OR b.Status=N'PAUSED')
  AND f.Name IN (N'REFERENCE',N'DOCUMENT_TYPE',N'DOCUMENT_SUBTYPE')
'@
    if ($command.ExecuteNonQuery() -ne 3) { throw 'Expected a disposable dependent-list job.' }
    if ($MarkReferenceMissing) {
        $command.CommandText = "SELECT Status FROM dbo.Batches WHERE IDBatch=@batch"
        if ($command.ExecuteScalar() -ne 'READY') { throw 'Seed missing data only before review.' }
        $root = Split-Path -Parent $PSScriptRoot
        $path = Join-Path $root ".local/legacy-validation/$BatchId/Data.mdb"
        if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Expected an ordinary disposable MDB.'
        }
        $builder = New-Object Data.OleDb.OleDbConnectionStringBuilder
        $builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
        $builder['Data Source'] = [string]$path
        $jet = New-Object Data.OleDb.OleDbConnection $builder.ConnectionString
        try {
            $jet.Open()
            $seed = $jet.CreateCommand()
            $seed.CommandText = "UPDATE [Data] SET FieldValue='',OCRValue='',OCRStatus=2,Status=1 WHERE RecNum=1 AND IDDoc=1 AND FieldName='REFERENCE'"
            if ($seed.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable reference field.' }
        } finally { $jet.Dispose() }
    }
} finally { $sql.Dispose() }
