# Read-only source fingerprint for the isolated Monitor integration test.
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection=New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command=$connection.CreateCommand()
    $command.CommandText="SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if($command.ExecuteScalar() -ne 'optimocore synthetic document test') {throw 'Unexpected fixture marker'}
    $command.CommandText=@'
SELECT IDBatch,IDApplication,Status,LockUser,LockStation,NDoc,NPag,NImg,
       CONVERT(varchar(max),RowVersion,2) AS RowVersion
FROM dbo.Batches WHERE IDBatch=N'1001' FOR JSON PATH,WITHOUT_ARRAY_WRAPPER
'@
    $result=$command.ExecuteScalar()
    if(-not $result) {throw 'Missing source batch'}
    Write-Output $result
} finally {$connection.Dispose()}
