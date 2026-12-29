param(
    [Parameter(Mandatory)][ValidatePattern('\A[1-9][0-9]{7}\z')][string]$BatchId,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@id',$BatchId)
    $command.CommandText = @'
SELECT COUNT(*) FROM dbo.Batches WHERE IDBatch=@id AND IDApplication=2 AND Status=N'READY'
 AND LockUser=N'' AND LockStation=N'' AND Note=N'Optimo standalone legacy fixture copy of batch 1001';
'@
    if ($command.ExecuteScalar() -ne 1) { throw 'Expected a disposable unlocked READY batch.' }
    if ($Remove) {
        $command.CommandText = "DELETE dbo.Operations WHERE IDBatch=@id AND Notes=N'Optimo production test'"
    } else {
        $command.CommandText = @'
INSERT dbo.Operations (IDApplication,IDBatch,Activity,StartTime,Notes)
VALUES (2,@id,N'CORREZIONE','20011219 00:00:00',N'Optimo production test'),
       (2,@id,N'CORREZIONE','20011219 23:59:59',N'Optimo production test'),
       (2,@id,N'SESSIONE','20011220 12:00:00',N'Optimo production test'),
       (1,@id,N'CORREZIONE','20011221 12:00:00',N'Optimo production test');
'@
    }
    $null = $command.ExecuteNonQuery()
} finally { $connection.Dispose() }
