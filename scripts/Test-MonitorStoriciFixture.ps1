param([string]$Tag, [switch]$Remove)

$ErrorActionPreference = 'Stop'
if ($Tag -cnotmatch '\Area_storici_[0-9a-f]{12}\z') { throw 'Invalid archive test marker.' }
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@tag', $Tag)
    if ($Remove) {
        $command.CommandText = "DELETE FROM dbo.Operations WHERE Notes=@tag AND UserName IN (@tag,@tag+N'_other') AND IDBatch IN (N'REA-BATCH-001',N'REA-STORICI-TEST')"
    } else {
        $command.CommandText = @'
INSERT dbo.Operations (IDBatch,Activity,UserName,TimeStampOp,Status,Notes)
VALUES
(N'REA-BATCH-001',N'CAMBIA PRIORITA',@tag,'20240110 00:00:00',N'Ready, reviewed',@tag),
(N'REA-BATCH-001',N'CAMBIA PRIORITA',@tag,'20240111 23:59:59',N'=Pending',@tag),
(N'REA-BATCH-001',N'CAMBIA PRIORITA',@tag,'20240112 00:00:00',N'Outside dates',@tag),
(N'REA-BATCH-001',N'CAMBIA PRIORITA',@tag+N'_other','20240110 08:00:00',N'Other user',@tag),
(N'REA-STORICI-TEST',N'CAMBIA PRIORITA',@tag,'20240110 08:00:00',N'Other batch',@tag),
(N'REA-BATCH-001',N'CAMBIA STATO',@tag,'20240110 08:00:00',N'Other activity',@tag);
'@
    }
    $null = $command.ExecuteNonQuery()
} finally { $connection.Dispose() }
