param([Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{0,7}$')][string]$IdPrefix)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $connection.Open()
    $command = $connection.CreateCommand()
    try {
        $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
        if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
        $command.CommandText = 'SELECT IDBatch,NDoc,NPag,NImg FROM dbo.Batches WHERE LEFT(IDBatch,LEN(@prefix))=@prefix ORDER BY IDBatch'
        $null = $command.Parameters.AddWithValue('@prefix', $IdPrefix)
        $reader = $command.ExecuteReader()
        $rows = @()
        try {
            while ($reader.Read()) {
                $rows += @{id=[string]$reader['IDBatch']; documents=[int]$reader['NDoc'];
                           pages=[int]$reader['NPag']; images=[int]$reader['NImg']}
            }
        } finally { $reader.Dispose() }
        ConvertTo-Json -InputObject @($rows) -Depth 4 -Compress
    } finally { $command.Dispose() }
} finally { $connection.Dispose() }
