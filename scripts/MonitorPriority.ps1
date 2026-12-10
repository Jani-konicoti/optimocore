function Get-MonitorOperator($Request, $Batch, [bool]$Unlock) {
    if ($Request.username -isnot [string] -or $Request.username.Length -notin (1..128) -or
        $Request.password -isnot [string] -or $Request.password.Length -notin (1..255)) {
        throw [ArgumentException]::new('Enter your isolated fixture username and password.')
    }
    $auth = @(Read-Rows (New-Command @'
SELECT TOP (1) u.IDUser, u.UserName, p.IDUserProfile, a.IDApplication, a.Name AS ApplicationName
FROM dbo.Users u WITH (HOLDLOCK)
INNER JOIN dbo.UsersUsersProfilesMatch m WITH (HOLDLOCK) ON m.IDUser=u.IDUser
INNER JOIN dbo.UserProfiles p WITH (HOLDLOCK) ON p.IDUserProfile=m.IDProfile
INNER JOIN dbo.Applications a WITH (HOLDLOCK) ON a.IDArea=p.IDArea AND a.IDApplication=@app
WHERE u.UserName=@username
  AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
  AND u.Active=1 AND p.Active=1 AND a.Active=1
  AND ((@unlock=0 AND u.MonitorBatchChangePriority=1 AND p.MONITORBATCHCHANGEPRIORITY=1)
       OR (@unlock=1 AND u.MonitorBatchUnlock=1 AND p.MONITORBATCHUNLOCK=1))
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
ORDER BY p.IDUserProfile
'@ @{app=[int]$Batch.IDApplication; username=$Request.username; password=$Request.password; unlock=$Unlock}))
    if ($auth.Count -ne 1) {
        $permission = if ($Unlock) { 'unlock' } else { 'priority' }
        throw [ArgumentException]::new("An active fixture account with $permission permission for this job is required.")
    }
    return $auth[0]
}

function Set-MonitorPriority($Request) {
    if ($Request.priority -isnot [int] -or $Request.priority -notin (0..9) -or
        $Request.row_version -isnot [string] -or $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Choose a priority from 0 through 9 and refresh the selected batch.')
    }
    $id = [string]$Request.id
    $batch = (Read-MonitorBatchHeader $id).batch
    if ($batch.LockUser -or $batch.LockStation) {
        throw [ArgumentException]::new('This batch is locked. Refresh after it is released.')
    }
    if ($batch.snapshot_version -ne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before updating priority.')
    }

    $actor = Get-MonitorOperator $Request $batch $false
    if ($batch.Priority -eq $Request.priority) { return @{changed=$false} }
    $cmd = New-Command @'
UPDATE dbo.Batches SET Priority=@priority
WHERE IDBatch=@id AND RowVersion=CONVERT(binary(8),@version,1)
  AND LockUser=N'' AND LockStation=N'';
IF @@ROWCOUNT = 0 SELECT CONVERT(bit,0);
ELSE BEGIN
    INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                           BatchName,ProcessName,StationName,Activity,Status,UserName,Notes)
    VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'CAMBIA PRIORITA',@status,@username,@notes);
    SELECT CONVERT(bit,1);
END;
'@ @{
        priority=$Request.priority; id=$id; version=$Request.row_version; app=$actor.IDApplication
        user=$actor.IDUser; profile=$actor.IDUserProfile; application=$actor.ApplicationName
        name=$batch.Name; station=[Environment]::MachineName; status=$batch.Status; username=$actor.UserName
        notes=('{0} -> {1}' -f $batch.Priority,$Request.priority)
    }
    try { $changed = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if (-not $changed) {
        throw [ArgumentException]::new('The batch changed or was locked. Refresh Monitor before updating priority.')
    }
    return @{changed=$true}
}
