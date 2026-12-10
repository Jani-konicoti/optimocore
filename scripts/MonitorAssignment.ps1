function Find-FixtureReviewers([int]$Application, [string]$Username, [bool]$VerifyPassword, [string]$Password, [string]$Line = '') {
    Read-Rows (New-Command @'
SELECT DISTINCT u.UserName
FROM dbo.Users u WITH (HOLDLOCK)
JOIN dbo.UsersUsersProfilesMatch m WITH (HOLDLOCK) ON m.IDUser=u.IDUser
JOIN dbo.UserProfiles p WITH (HOLDLOCK) ON p.IDUserProfile=m.IDProfile
JOIN dbo.Applications a WITH (HOLDLOCK) ON a.IDArea=p.IDArea AND a.IDApplication=@app
WHERE u.Active=1 AND p.Active=1 AND a.Active=1 AND u.DataValidation=1 AND p.DATAVALIDATION=1
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
  AND (@username=N'' OR u.UserName=@username)
  AND (@line=N'' OR p.Line=@line)
  AND (@verify=0 OR CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password)))
ORDER BY u.UserName
'@ @{app=$Application; username=$Username; verify=$VerifyPassword; password=$Password; line=$Line})
}

function Set-MonitorAssignee($Request) {
    if ($Request.assignee -isnot [string] -or $Request.assignee.Length -gt 128 -or
        $Request.row_version -isnot [string] -or $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Choose a reviewer and refresh the selected batch.')
    }
    $id = [string]$Request.id
    $batch = (Read-MonitorBatchHeader $id).batch
    if ($batch.LockUser -or $batch.LockStation) {
        throw [ArgumentException]::new('This batch is locked. Refresh after it is released.')
    }
    if ($batch.snapshot_version -ne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before reassigning it.')
    }
    $actor = Get-MonitorOperator $Request $batch 'assignment'
    $assignee = ''
    if ($Request.assignee) {
        $candidate = @(Find-FixtureReviewers $batch.IDApplication $Request.assignee $false '' $batch.DestLine)
        if ($candidate.Count -ne 1) {
            throw [ArgumentException]::new('Choose an active DataValidation reviewer for this job.')
        }
        $assignee = $candidate[0].UserName
    }
    if ($batch.DestUser -ceq $assignee) { return @{changed=$false; assignee=$assignee} }
    $cmd = New-Command @'
UPDATE dbo.Batches SET DestUser=@assignee
WHERE IDBatch=@id AND RowVersion=CONVERT(binary(8),@version,1)
  AND LockUser=N'' AND LockStation=N'';
IF @@ROWCOUNT=0 SELECT CONVERT(bit,0);
ELSE BEGIN
    INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                           BatchName,ProcessName,StationName,Activity,Status,UserName,Notes)
    VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'ASSEGNA BATCH',@status,@username,@notes);
    SELECT CONVERT(bit,1);
END;
'@ @{
        id=$id; version=$Request.row_version; app=$actor.IDApplication; user=$actor.IDUser
        profile=$actor.IDUserProfile; application=$actor.ApplicationName
        name=$batch.Name; station=[Environment]::MachineName; status=$batch.Status; username=$actor.UserName
        assignee=$assignee; notes=('Assigned to: {0}' -f $assignee)
    }
    try { $changed = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if (-not $changed) {
        throw [ArgumentException]::new('The batch changed or was locked. Refresh Monitor before reassigning it.')
    }
    return @{changed=$true; assignee=$assignee}
}

# The original labels this destination Sede and persists Lines.Description in DestLine.
function Read-MonitorRoutingOptions([string]$BatchId) {
    $batch = (Read-MonitorBatchHeader $BatchId).batch
    $lines = @(Read-Rows (New-Command @'
SELECT DISTINCT l.Description
FROM dbo.Lines l WITH (HOLDLOCK) JOIN dbo.Applications a WITH (HOLDLOCK) ON a.IDArea=l.IDArea
WHERE a.IDApplication=@app AND a.Active=1 AND l.Description<>N''
ORDER BY l.Description
'@ @{app=$batch.IDApplication}) | ForEach-Object Description)
    $reviewers = @{}
    foreach ($line in @('') + $lines) {
        $reviewers[$line] = @(Find-FixtureReviewers $batch.IDApplication '' $false '' $line | ForEach-Object UserName)
    }
    return @{lines=$lines; reviewers=$reviewers}
}

function Set-MonitorRoute($Request) {
    if ($Request.site_line -isnot [string] -or $Request.site_line.Length -gt 128 -or
        $Request.assignee -isnot [string] -or $Request.assignee.Length -gt 128 -or
        $Request.row_version -isnot [string] -or $Request.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
        throw [ArgumentException]::new('Choose a configured site/line and refresh the batch.')
    }
    $batch = (Read-MonitorBatchHeader ([string]$Request.id)).batch
    if ($batch.LockUser -or $batch.LockStation) {
        throw [ArgumentException]::new('This batch is locked. Refresh after it is released.')
    }
    if ($batch.snapshot_version -ne $Request.row_version) {
        throw [ArgumentException]::new('The batch changed. Refresh Monitor before reassigning it.')
    }
    $actor = Get-MonitorOperator $Request $batch 'routing'
    $options = Read-MonitorRoutingOptions ([string]$Request.id)
    if ($Request.site_line -and $Request.site_line -cnotin $options.lines) {
        throw [ArgumentException]::new('Choose a configured site/line for this job area.')
    }
    if ($Request.assignee -and $Request.assignee -cnotin $options.reviewers[$Request.site_line]) {
        throw [ArgumentException]::new('Choose an eligible reviewer for the selected site/line, or clear the reviewer.')
    }
    # Routing permission alone must not grant user assignment permission.
    if ($Request.assignee -cne $batch.DestUser) {
        $null = Get-MonitorOperator $Request $batch 'assignment'
    }
    if ($Request.site_line -ceq $batch.DestLine -and $Request.assignee -ceq $batch.DestUser) {
        return @{changed=$false; site_line=$batch.DestLine; assignee=$batch.DestUser}
    }
    $cmd = New-Command @'
UPDATE dbo.Batches SET DestLine=@line,DestUser=@assignee
WHERE IDBatch=@id AND RowVersion=CONVERT(binary(8),@version,1)
  AND LockUser=N'' AND LockStation=N'';
IF @@ROWCOUNT=0 SELECT CONVERT(bit,0);
ELSE BEGIN
    INSERT dbo.Operations (IDBatch,IDApplication,IDUser,IDUserProfile,ApplicationName,
                           BatchName,ProcessName,StationName,Activity,Status,UserName,Notes)
    VALUES (@id,@app,@user,@profile,@application,@name,N'MONITOR',@station,N'ASSEGNA BATCH',@status,@username,@notes);
    SELECT CONVERT(bit,1);
END;
'@ @{
        id=[string]$Request.id; version=$Request.row_version; line=$Request.site_line; assignee=$Request.assignee
        app=$actor.IDApplication; user=$actor.IDUser; profile=$actor.IDUserProfile; application=$actor.ApplicationName
        name=$batch.Name; station=[Environment]::MachineName; status=$batch.Status; username=$actor.UserName
        notes=('Site/line: {0} -> {1}; Reviewer: {2} -> {3}' -f $batch.DestLine,$Request.site_line,$batch.DestUser,$Request.assignee)
    }
    try { $changed = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
    if (-not $changed) { throw [ArgumentException]::new('The batch changed or was locked. Refresh Monitor before reassigning it.') }
    return @{changed=$true; site_line=$Request.site_line; assignee=$Request.assignee}
}
