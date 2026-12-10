function Find-FixtureReviewers([int]$Application, [string]$Username, [bool]$VerifyPassword, [string]$Password) {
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
  AND (@verify=0 OR CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password)))
ORDER BY u.UserName
'@ @{app=$Application; username=$Username; verify=$VerifyPassword; password=$Password})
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
        $candidate = @(Find-FixtureReviewers $batch.IDApplication $Request.assignee $false '')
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
