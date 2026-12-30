param(
    [Parameter(Mandatory)][ValidatePattern('\A[1-9][0-9]{7}\z')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet('outside','restore')][string]$Mode
)
# Points one disposable batch outside its fixture folder, then restores it.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$local = Join-Path (Split-Path -Parent $PSScriptRoot) '.local'
$expected = (Join-Path $local "legacy-validation\$BatchId") + '\'
$outside = (Join-Path $local 'documents\1001') + '\'
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $from, $to = if ($Mode -eq 'outside') { $expected, $outside } else { $outside, $expected }
    $null = $command.Parameters.AddWithValue('@id',$BatchId)
    $null = $command.Parameters.AddWithValue('@from',$from.TrimEnd('\'))
    $null = $command.Parameters.AddWithValue('@to',$to)
    $command.CommandText = @'
UPDATE dbo.Batches SET Path=@to WHERE IDBatch=@id AND Path IN (@from,@from+N'\')
 AND LockUser=N'' AND LockStation=N'' AND Note=N'Optimo standalone legacy fixture copy of batch 1001';
'@
    if ($command.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable unlocked batch.' }
} finally { $connection.Dispose() }
