function Enter-ZipIntakeLock {
    $cmd = New-Command @'
DECLARE @lock int;
EXEC @lock=sys.sp_getapplock @Resource=N'OptimoStandaloneZipIntake',
    @LockMode=N'Exclusive', @LockOwner=N'Transaction', @LockTimeout=10000;
IF @lock < 0 THROW 50000, 'Could not acquire ZIP intake lock.', 1;
'@
    try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
}

function Write-ZipIntakeStatus($Archive, [string]$State, $BatchId, [string]$Detail) {
    if ($Archive.key -isnot [string] -or $Archive.key -cnotmatch '\A[0-9a-f]{64}\z' -or
        $Archive.version -isnot [string] -or $Archive.version -cnotmatch '\A[0-9a-f]{64}\z' -or
        $Archive.name -isnot [string] -or $Archive.name -notmatch '\A[^\\/:\x00-\x1f]{1,255}\.zip\z' -or
        $Archive.name.Length -gt 255 -or $Archive.observed_at -isnot [long] -or $Archive.observed_at -le 0 -or
        $State -notin 'Waiting','Imported','Failed' -or $Detail.Length -gt 512 -or
        $Detail -match '[\x00-\x1f]' -or ($State -eq 'Failed' -and -not $Detail)) {
        throw [ArgumentException]::new('Invalid ZIP intake status record.')
    }
    # Both callers hold the fixture's transaction-scoped intake lock.
    $cmd = New-Command @'
IF OBJECT_ID(N'dbo.ReaStandaloneZipStatus', N'U') IS NULL
    CREATE TABLE dbo.ReaStandaloneZipStatus (
        FileKey char(64) NOT NULL PRIMARY KEY, FileVersion char(64) NOT NULL,
        FileName nvarchar(255) NOT NULL, ObservedAt bigint NOT NULL,
        State nvarchar(16) NOT NULL, IDBatch int NULL, Detail nvarchar(512) NOT NULL,
        UpdatedUtc datetime2(3) NOT NULL
    );
'@
    try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
    $cmd = New-Command @'
IF @state=N'Waiting'
BEGIN
    UPDATE dbo.ReaStandaloneZipStatus
    SET FileVersion=@version, FileName=@name, ObservedAt=@seen, State=@state,
        IDBatch=NULL, Detail=N'', UpdatedUtc=SYSUTCDATETIME()
    WHERE FileKey=@key AND FileVersion<>@version AND ObservedAt<@seen;
    IF NOT EXISTS(SELECT 1 FROM dbo.ReaStandaloneZipStatus WHERE FileKey=@key)
        INSERT dbo.ReaStandaloneZipStatus (FileKey,FileVersion,FileName,ObservedAt,State,Detail,UpdatedUtc)
        VALUES (@key,@version,@name,@seen,@state,N'',SYSUTCDATETIME());
END
ELSE
BEGIN
    UPDATE dbo.ReaStandaloneZipStatus
    SET State=@state, IDBatch=@batch, Detail=@detail, UpdatedUtc=SYSUTCDATETIME()
    WHERE FileKey=@key AND FileVersion=@version AND State<>N'Imported'
      AND (State<>@state OR Detail<>@detail);
END;
'@ @{
        key=$Archive.key; version=$Archive.version; name=$Archive.name; seen=$Archive.observed_at
        state=$State; batch=$(if ($null -eq $BatchId) { [DBNull]::Value } else { [int]$BatchId }); detail=$Detail
    }
    try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
}

function Read-ZipIntakeStatus {
    $cmd = New-Command "SELECT OBJECT_ID(N'dbo.ReaStandaloneZipStatus', N'U')"
    try { $table = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if ($null -eq $table -or $table -is [DBNull]) { return @{archives=@()} }
    $archives = @(Read-Rows (New-Command @'
SELECT FileName AS name, State AS state, COALESCE(CONVERT(nvarchar(20),IDBatch),N'') AS batch_id,
       Detail AS detail, CONVERT(varchar(23),UpdatedUtc,126)+'Z' AS updated_utc
FROM dbo.ReaStandaloneZipStatus ORDER BY UpdatedUtc DESC, FileKey
'@))
    return @{archives=$archives}
}
