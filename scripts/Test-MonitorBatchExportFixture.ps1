param([string]$Tag, [string]$IdPrefix, [switch]$Remove)

$ErrorActionPreference = 'Stop'
if ($Tag -cnotmatch '\AREA-CSV-[0-9a-f]{12}\z') { throw 'Invalid batch export test marker.' }
if ($IdPrefix -cnotmatch '\A[1-9][0-9]{6}\z') { throw 'Invalid batch export test ID prefix.' }
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $command.Parameters.AddWithValue('@tag', $Tag)
    $null = $command.Parameters.AddWithValue('@prefix', $IdPrefix)
    if ($Remove) {
        $command.CommandText = @'
DELETE FROM dbo.Batches WHERE Note=@tag AND IDBatch LIKE @prefix+N'[1-9]';
DELETE FROM dbo.Status WHERE Name IN (@tag+N'-status',@tag+N'-inactive-status') AND IDApplication IN
  (SELECT IDApplication FROM dbo.Applications WHERE Description=@tag);
DELETE FROM dbo.Applications WHERE Description=@tag AND Name IN (@tag+N'-job',@tag+N'-empty-job',@tag+N'-inactive-job');
'@
    } else {
        $command.CommandText = @'
DECLARE @active int=CONVERT(int,@prefix+N'1'), @empty int=CONVERT(int,@prefix+N'2'), @inactive int=CONVERT(int,@prefix+N'3');
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications ON;
INSERT dbo.Applications (IDApplication,IDArea,Active,Name,Description,Customer)
SELECT app,IDArea,is_active,@tag+suffix,@tag,cfg.customer FROM dbo.Applications
CROSS JOIN (VALUES (@active,1,N'-job',N'CSV fixture'),(@empty,1,N'-empty-job',@tag+N'-empty-client'),
                   (@inactive,0,N'-inactive-job',@tag+N'-inactive-client')) cfg(app,is_active,suffix,customer)
WHERE IDApplication=2;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications OFF;
INSERT dbo.Status (IDApplication,Name,MinPower,Color)
VALUES (@empty,@tag+N'-status',999,0),(@inactive,@tag+N'-inactive-status',0,0);
INSERT dbo.Batches (IDBatch,IDApplication,Customer,Job,Name,Status,Priority,DestUser,DestLine,InsDate,ExportDate,Note,NDoc,NPag,NImg)
SELECT @prefix+suffix,CASE WHEN customer=N'CSV fixture' THEN @active ELSE 2 END,
       customer,@tag,name,status,priority,reviewer,line,inserted,exported,@tag,CONVERT(int,suffix),10+CONVERT(int,suffix),20+CONVERT(int,suffix)
FROM (VALUES
    (N'1',N'CSV fixture',N'=Example',N'READY',1,N'',N'','20240110',NULL),
    (N'2',N'CSV fixture',N'Note, with comma',N'READY',2,N'Reviewer',N'','20240110',NULL),
    (N'3',N'CSV fixture',N'Third',N'READY',3,N'',N'','20240111',NULL),
    (N'4',N'CSV fixture',N'Fourth',N'READY',4,N'',N'','20240111',NULL),
    (N'5',N'CSV fixture',N'Fifth',N'READY',5,N'',N'','20240111 23:59:59',NULL),
    (N'6',N'CSV fixture',N'Other date',N'READY',0,N'',N'','20240112',NULL),
    (N'7',N'CSV fixture',N'Other line',N'READY',0,N'',N'CSV fixture line','20240111',NULL),
    (N'8',N'CSV fixture',N'Exported',N'EXPORTED',0,N'',N'','20240101','20240110'),
    (N'9',N'Other customer',N'Other client',N'READY',0,N'',N'','20240111',NULL)
) AS sample(suffix, customer, name, status, priority, reviewer, line, inserted, exported);
'@
    }
    $transaction = $connection.BeginTransaction()
    try {
        $command.Transaction = $transaction
        $null = $command.ExecuteNonQuery()
        $transaction.Commit()
    } finally { $transaction.Dispose() }
} finally { $connection.Dispose() }
