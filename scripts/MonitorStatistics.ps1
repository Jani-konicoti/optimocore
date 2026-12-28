# Read-only selected-batch statistics. Never update SQL counts or ImageCount.txt.
function Read-MonitorStatistics($Request) {
    $selections = @($Request.selections)
    if ($Request.selections -isnot [array] -or $selections.Count -lt 1 -or $selections.Count -gt 1000) {
        throw [ArgumentException]::new('Select between 1 and 1000 visible batches for statistics.')
    }
    $login = Get-ValidationQueueCredentials $Request.review_login
    $seen = @{}
    $headers = @(foreach ($item in $selections) {
        if ($item.id -isnot [string] -or $item.id -notmatch '\A(1001|[1-9][0-9]{7})\z' -or
            $seen.ContainsKey($item.id) -or $item.row_version -isnot [string] -or
            $item.row_version -notmatch '\A0x[0-9a-f]{16}\z') {
            throw [ArgumentException]::new('Select distinct fixture batches and refresh their statistics selection.')
        }
        $seen[$item.id] = $true
        $selection = Read-MonitorBatchHeader $item.id
        $batch = $selection.batch
        if ($batch.LockUser -or $batch.LockStation) {
            throw [ArgumentException]::new('A selected batch is locked. Retry statistics after it is released.')
        }
        if ($batch.snapshot_version -cne $item.row_version) {
            throw [ArgumentException]::new('A selected batch changed. Refresh Monitor before viewing statistics.')
        }
        $allowed = @(Read-Rows (New-Command @'
SELECT TOP (1) u.IDUser
FROM dbo.Users u
JOIN dbo.UsersUsersProfilesMatch m ON m.IDUser=u.IDUser
JOIN dbo.UserProfiles p ON p.IDUserProfile=m.IDProfile
JOIN dbo.Applications a ON a.IDApplication=@app AND a.IDArea=p.IDArea
WHERE u.UserName=@username AND u.Active=1 AND p.Active=1 AND a.Active=1
  AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
  AND u.Monitor=1 AND p.MONITOR=1 AND u.MonitorStatistic=1 AND p.MONITORSTATISTIC=1
  AND (COALESCE(p.Line,N'')=N'' OR p.Line=@line)
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
'@ @{app=[int]$batch.IDApplication; username=$login.username; password=$login.password; line=[string]$batch.DestLine}))
        if ($allowed.Count -ne 1) {
            throw [ArgumentException]::new('An active fixture account with statistics permission for every selected job and site is required.')
        }
        @{id=$item.id; selection=$selection}
    })
    $entries = @(foreach ($item in $headers) {
        $batch = $item.selection.batch
        $path = Get-MonitorPublishedPath $item.selection.directory
        $hash = Get-ExportFileHash $path
        $rows = @(Read-Documents $path)
        $fields = @($rows | Where-Object IDField -ne 0)
        $documents = @($fields | Where-Object IDDoc -gt 0)
        $names = @(Read-Rows (New-Command 'SELECT Customer,Name FROM dbo.Applications WHERE IDApplication=@app' @{app=[int]$batch.IDApplication}))
        $result = @{
            id=$item.id; customer=[string]$names[0].Customer; job=[string]$names[0].Name; name=[string]$batch.Name
            documents=@($documents.IDDoc | Sort-Object -Unique).Count
            documents_pending=@($documents | Where-Object { $_.Status -gt 0 -and $_.Status -lt 98 } | ForEach-Object IDDoc | Sort-Object -Unique).Count
            documents_deleted=@($documents | Where-Object Status -eq 99 | ForEach-Object IDDoc | Sort-Object -Unique).Count
            field_types=@($fields.FieldName | Sort-Object -Unique).Count; fields=$fields.Count
            fields_ok=@($fields | Where-Object Status -eq 0).Count
            fields_forced=@($fields | Where-Object Status -lt 0).Count
            fields_pending=@($fields | Where-Object { $_.Status -gt 0 -and $_.Status -lt 99 }).Count
            fields_deleted=@($fields | Where-Object Status -eq 99).Count
            users=''
            signature_files=0
        }
        foreach ($file in (Get-ChildItem -LiteralPath $item.selection.directory -File -Filter '*.tiff')) {
            Assert-LocalItem $file.FullName
            $result.signature_files++
        }
        $jet = Open-Jet $path $false
        try {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT DISTINCT ModUser FROM [Data] WHERE IDField<>0'
            $result.users = (@(Read-Rows $cmd | ForEach-Object { if ($_.ModUser -isnot [DBNull] -and $_.ModUser) { [string]$_.ModUser } }) | Sort-Object) -join ', '
        } finally { $jet.Dispose() }
        # Keep a SQL version and published-file fingerprint so a mixed snapshot is rejected.
        $result.snapshot = Read-MonitorBatch $item.id
        if ((Get-ExportFileHash $path) -cne $hash) {
            throw [ArgumentException]::new('Published data changed while loading statistics. Refresh Monitor.')
        }
        $result
    })
    foreach ($item in $headers) { Assert-MonitorSnapshotVersion $item.id $item.selection.batch.snapshot_version }
    return @{entries=$entries; published=$true}
}
