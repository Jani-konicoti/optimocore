param(
    [Parameter(Mandatory)][ValidatePattern('\A[1-9][0-9]{7}\z')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet('Published','Working','Empty','NoTable')][string]$Case
)

$ErrorActionPreference = 'Stop'
$local = Join-Path (Split-Path -Parent $PSScriptRoot) '.local'
$copies = Join-Path $local 'legacy-validation'
$directory = Join-Path $copies $BatchId
$path = if ($Case -eq 'Working') { Join-Path $directory "$BatchId.mdb" }
        else { Join-Path $directory 'Data.mdb' }
foreach ($item in @($local,$copies,$directory,$path)) {
    if ((Get-Item -LiteralPath $item).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Batch history fixture paths must be local files and directories.'
    }
}
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = @'
SELECT Path FROM dbo.Batches WHERE IDBatch=@id AND Note=N'Optimo standalone legacy fixture copy of batch 1001'
AND EXISTS (SELECT 1 FROM dbo.ReaDocumentFixture WHERE Name=N'Owner' AND Value=N'optimocore synthetic document test');
'@
    $null = $command.Parameters.AddWithValue('@id',$BatchId)
    $recorded = [string]$command.ExecuteScalar()
    if ($recorded.TrimEnd('\') -cne $directory) { throw 'Expected a disposable fixture batch clone.' }
} finally { $connection.Dispose() }

$jet = [System.Data.OleDb.OleDbConnection]::new("Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$path")
$jet.Open()
try {
    $command = $jet.CreateCommand()
    $command.CommandText = if ($Case -eq 'NoTable') { 'DROP TABLE [History]' } else { 'DELETE FROM [History]' }
    $null = $command.ExecuteNonQuery()
    if ($Case -eq 'Published') {
        $command.CommandText = "INSERT INTO [History] ([Operation],[TimeStamp],[Station],[User]) VALUES ('Published review',#2026-12-08 09:15:22#,'Fixture station','Fixture reviewer')"
        $null = $command.ExecuteNonQuery()
        $command.CommandText = "INSERT INTO [History] ([Operation],[TimeStamp],[Station],[User]) VALUES ('Published intake',#2026-12-08 08:10:03#,'Fixture intake','Fixture intake user')"
        $null = $command.ExecuteNonQuery()
    } elseif ($Case -eq 'Working') {
        $command.CommandText = "INSERT INTO [History] ([Operation],[TimeStamp],[Station],[User]) VALUES ('Working review',#2026-12-08 10:04:07#,'Review station','Working reviewer')"
        $null = $command.ExecuteNonQuery()
    }
} finally { $jet.Dispose() }
