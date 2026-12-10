function Unlock-MonitorBatch($Request) {
    if ($Request.row_version -isnot [string] -or $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Refresh Monitor before unlocking the selected batch.')
    }
    $id = [string]$Request.id
    $batch = (Read-MonitorBatchHeader $id).batch
    if ($batch.snapshot_version -ne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before unlocking it.')
    }
    $actor = Get-MonitorOperator $Request $batch 'unlock'
    $column = New-Command "SELECT COL_LENGTH(N'dbo.Batches',N'ProcessorId')"
    try {
        $clearProcessor = if ($column.ExecuteScalar() -isnot [DBNull]) { ",ProcessorId=N''" } else { '' }
    } finally { $column.Dispose() }
    $cmd = New-Command @"
UPDATE b SET LockUser=N'',LockStation=N''$clearProcessor
FROM dbo.Batches b
WHERE b.IDBatch=@id AND b.RowVersion=CONVERT(binary(8),@version,1)
  AND (b.LockUser<>N'' OR b.LockStation<>N'')
  AND EXISTS(SELECT 1 FROM dbo.Process p WHERE p.IDApplication=b.IDApplication AND p.Exe=b.Status);
IF @@ROWCOUNT = 0 SELECT CONVERT(bit,0);
ELSE BEGIN
    INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                           BatchName,ProcessName,StationName,Activity,Status,UserName)
    VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'SBLOCCO BATCH',@status,@username);
    SELECT CONVERT(bit,1);
END;
"@ @{
        id=$id; version=$Request.row_version; app=$actor.IDApplication; user=$actor.IDUser
        profile=$actor.IDUserProfile; application=$actor.ApplicationName
        name=$batch.Name; station=[Environment]::MachineName; status=$batch.Status; username=$actor.UserName
    }
    try { $changed = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if (-not $changed) {
        throw [ArgumentException]::new('Unlock requires a locked batch in active validation. Refresh Monitor.')
    }
    return @{}
}
