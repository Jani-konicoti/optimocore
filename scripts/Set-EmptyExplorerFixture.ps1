# Test setup only: deliberately empty one disposable clone, never source batch 1001.
param([Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$root = Split-Path -Parent $PSScriptRoot
$directory = Join-Path (Join-Path $root '.local\legacy-validation') $BatchId
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $command.CommandText = "SELECT Path FROM dbo.Batches WHERE IDBatch=@id AND Note=N'Optimo standalone legacy fixture copy of batch 1001' AND Status=N'READY' AND COALESCE(LockUser,N'')=N'' AND COALESCE(LockStation,N'')=N''"
    $null = $command.Parameters.AddWithValue('@id',$BatchId)
    if (([string]$command.ExecuteScalar()).TrimEnd('\') -cne $directory) { throw 'Expected one unlocked disposable clone.' }
    $builder = New-Object System.Data.OleDb.OleDbConnectionStringBuilder
    $builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
    $builder['Data Source'] = [string](Join-Path $directory 'Data.mdb')
    $jet = New-Object System.Data.OleDb.OleDbConnection $builder.ConnectionString
    $jet.Open()
    try {
        $delete = $jet.CreateCommand()
        $delete.CommandText = 'DELETE FROM [Data]'
        $null = $delete.ExecuteNonQuery()
        $delete.Dispose()
    } finally { $jet.Dispose() }
    $command.CommandText = 'UPDATE dbo.Batches SET NDoc=0,NPag=0,NImg=0 WHERE IDBatch=@id'
    if ($command.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable clone.' }
    Write-Output 'Prepared an empty disposable explorer fixture.'
} finally { $command.Dispose(); $connection.Dispose() }
