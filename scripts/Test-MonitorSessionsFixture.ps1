param([string]$Tag, [switch]$Remove)

$ErrorActionPreference = 'Stop'
if ($Tag -cnotmatch '\Area_session_[0-9a-f]{12}\z') { throw 'Invalid session test marker.' }
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@tag', $Tag)
    if ($Remove) {
        $command.CommandText = 'DELETE FROM dbo.Operations WHERE Notes=@tag AND UserName IN (@tag,@tag+N''_other'')'
    } else {
        $command.CommandText = @'
INSERT dbo.Operations (Activity,UserName,StartTime,EndTime,Line,ProcessName,Duration,Notes)
VALUES
(N'SESSIONE',@tag,'20240110 08:00:00','20240110 08:08:00',N'Sessions A',N'Review, first',480,@tag),
(N'SESSIONE',@tag,'20240111 23:59:00',NULL,N'Sessions A',N'=Second',0,@tag),
(N'SESSIONE',@tag,'20240112 00:00:00',NULL,N'Sessions A',N'Outside dates',0,@tag),
(N'SESSIONE',@tag,'20240110 08:00:00',NULL,N'Sessions B',N'Other line',0,@tag),
(N'SESSIONE',@tag+N'_other','20240110 08:00:00',NULL,N'Sessions A',N'Other user',0,@tag),
(N'CAMBIA STATO',@tag,'20240110 08:00:00',NULL,N'Sessions A',N'Other activity',0,@tag);
'@
    }
    $null = $command.ExecuteNonQuery()
} finally { $connection.Dispose() }
