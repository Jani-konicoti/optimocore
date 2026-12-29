param(
    [Parameter(Mandatory)][ValidatePattern('\A[1-9][0-9]{7}\z')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet('user','station','clear')][string]$Lock
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@id', $BatchId)
    $null = $command.Parameters.AddWithValue('@lock', $Lock)
    $command.CommandText = @'
UPDATE dbo.Batches
SET LockUser=CASE WHEN @lock=N'user' THEN N'Utenti Test User' ELSE N'' END,
    LockStation=CASE WHEN @lock=N'station' THEN N'Postazioni Test Station' ELSE N'' END
WHERE IDBatch=@id AND IDApplication=2 AND Status=N'READY'
  AND Note=N'Optimo standalone legacy fixture copy of batch 1001'
  AND LockUser IN (N'',N'Utenti Test User')
  AND LockStation IN (N'',N'Postazioni Test Station');
'@
    if ($command.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable READY batch with fixture-only locks.' }
} finally { $connection.Dispose() }
