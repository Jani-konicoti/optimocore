function Get-MonitorOperator($Request, $Batch, [ValidateSet('priority','status','unlock','assignment','routing','field edit')][string]$Permission) {
    if ($Request.username -isnot [string] -or $Request.username.Length -notin (1..128) -or
        $Request.password -isnot [string] -or $Request.password.Length -notin (1..255)) {
        throw [ArgumentException]::new('Enter your isolated fixture username and password.')
    }
    $auth = @(Read-Rows (New-Command @'
SELECT TOP (1) u.IDUser, u.UserName, p.Power AS Abilitazione, p.IDUserProfile, a.IDApplication, a.Name AS ApplicationName
FROM dbo.Users u WITH (HOLDLOCK)
INNER JOIN dbo.UsersUsersProfilesMatch m WITH (HOLDLOCK) ON m.IDUser=u.IDUser
INNER JOIN dbo.UserProfiles p WITH (HOLDLOCK) ON p.IDUserProfile=m.IDProfile
INNER JOIN dbo.Applications a WITH (HOLDLOCK) ON a.IDArea=p.IDArea AND a.IDApplication=@app
WHERE u.UserName=@username
  AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
  AND u.Active=1 AND p.Active=1 AND a.Active=1
  AND ((@permission=N'priority' AND u.MonitorBatchChangePriority=1 AND p.MONITORBATCHCHANGEPRIORITY=1)
       OR (@permission=N'status' AND u.MonitorChangeStatus=1 AND p.MONITORCHANGESTATUS=1)
       OR (@permission=N'unlock' AND u.MonitorBatchUnlock=1 AND p.MONITORBATCHUNLOCK=1)
       OR (@permission=N'field edit' AND u.Monitor=1 AND p.MONITOR=1
           AND u.MonitorEditBatchData=1 AND p.MONITOREDITBATCHDATA=1
           AND u.MonitorEditBatchField=1 AND p.MONITOREDITBATCHFIELD=1)
       OR (@permission=N'assignment' AND u.Monitor=1 AND p.MONITOR=1 AND
           u.MonitorAssignBatch=1 AND p.MONITORASSIGNBATCH=1)
       OR (@permission=N'routing' AND u.Monitor=1 AND p.MONITOR=1 AND
           u.MonitorAssignBatchLine=1 AND p.MONITORASSIGNBATCHLINE=1))
  AND (@permission<>N'routing' OR COALESCE(p.Line,N'')=N'' OR p.Line=@targetLine)
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
ORDER BY p.IDUserProfile
'@ @{app=[int]$Batch.IDApplication; username=$Request.username; password=$Request.password; permission=$Permission; targetLine=[string]$Request.site_line}))
    if ($auth.Count -ne 1) {
        throw [ArgumentException]::new("An active fixture account with $Permission permission for this job is required.")
    }
    return $auth[0]
}

function Read-MonitorStatusSelection($Request) {
    if ($Request.row_version -isnot [string] -or $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Refresh the selected batch before changing status.')
    }
    $id = [string]$Request.id
    $selection = Read-MonitorBatchHeader $id
    $batch = $selection.batch
    if ($batch.LockUser -or $batch.LockStation) {
        throw [ArgumentException]::new('This batch is locked. Refresh after it is released.')
    }
    if ($batch.snapshot_version -ne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before updating status.')
    }
    $published = Join-Path $selection.directory 'Data.mdb'
    $working = Join-Path $selection.directory "$id.mdb"
    if ((Test-Path -LiteralPath $published -PathType Leaf) -and (Test-Path -LiteralPath $working -PathType Leaf)) {
        Assert-LocalItem $published
        Assert-LocalItem $working
        if ((Get-ExportFileHash $published) -ne (Get-ExportFileHash $working)) {
            throw [ArgumentException]::new('Resume and publish the unpublished working copy before changing status.')
        }
    }
    return $batch
}

function Find-MonitorStatusDestinations($Batch, $Actor, $Status) {
    $name = if ($null -eq $Status) { [DBNull]::Value } else { $Status }
    Read-Rows (New-Command @'
SELECT Name FROM dbo.Status WITH (HOLDLOCK)
WHERE IDApplication=@app AND MinPower<=@power AND (@status IS NULL OR Name=@status)
GROUP BY Name HAVING COUNT(*)=1
ORDER BY Name
'@ @{app=[int]$Batch.IDApplication; status=$name; power=[int]$Actor.Abilitazione})
}

function Read-MonitorStatusOptions($Request) {
    $batch = Read-MonitorStatusSelection $Request
    $actor = Get-MonitorOperator $Request $batch 'status'
    $destinations = @(Find-MonitorStatusDestinations $batch $actor | ForEach-Object Name | Where-Object {
        -not [string]::IsNullOrWhiteSpace($_) -and $_.Length -le 128
    })
    return @{statuses=$destinations}
}

function Set-MonitorStatus($Request) {
    if ($Request.status -isnot [string] -or [string]::IsNullOrWhiteSpace($Request.status) -or
        $Request.status.Length -gt 128) {
        throw [ArgumentException]::new('Choose an available status.')
    }
    $id = [string]$Request.id
    $batch = Read-MonitorStatusSelection $Request
    $actor = Get-MonitorOperator $Request $batch 'status'
    $allowed = @(Find-MonitorStatusDestinations $batch $actor $Request.status)
    if ($allowed.Count -ne 1) {
        throw [ArgumentException]::new('Choose a configured status available to this fixture account.')
    }
    if ($batch.Status -eq $Request.status) { return @{changed=$false; status=$batch.Status} }

    $cmd = New-Command @'
UPDATE dbo.Batches SET Status=@status
WHERE IDBatch=@id AND RowVersion=CONVERT(binary(8),@version,1)
  AND LockUser=N'' AND LockStation=N'';
IF @@ROWCOUNT = 0 SELECT CONVERT(bit,0);
ELSE BEGIN
    INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                           BatchName,ProcessName,StationName,Activity,Status,UserName,Notes)
    VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'CAMBIA STATO',@oldStatus,@username,@notes);
    SELECT CONVERT(bit,1);
END;
'@ @{
        status=$Request.status; id=$id; version=$Request.row_version; app=$actor.IDApplication
        user=$actor.IDUser; profile=$actor.IDUserProfile; application=$actor.ApplicationName
        name=$batch.Name; station=[Environment]::MachineName; oldStatus=$batch.Status; username=$actor.UserName
        notes=('{0} -> {1}' -f $batch.Status,$Request.status)
    }
    try { $changed = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if (-not $changed) {
        throw [ArgumentException]::new('The batch changed or was locked. Refresh Monitor before updating status.')
    }
    return @{changed=$true; status=$Request.status}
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

    $actor = Get-MonitorOperator $Request $batch 'priority'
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
