# Explorer and the log viewer both use the selected batch's verified Batches.Path.
function Get-MonitorBatchFolder($Request) {
    $selection = Read-MonitorBatchHeader ([string]$Request.id)
    $batch = $selection.batch
    $login = Get-ValidationQueueCredentials $Request.review_login
    # The original reaches this folder through Apri cartella, gated by MONITORBATCHOPENFOLDER.
    $allowed = @(Read-Rows (New-Command @'
SELECT TOP (1) u.IDUser
FROM dbo.Users u
JOIN dbo.UsersUsersProfilesMatch m ON m.IDUser=u.IDUser
JOIN dbo.UserProfiles p ON p.IDUserProfile=m.IDProfile
JOIN dbo.Applications a ON a.IDApplication=@app
WHERE u.UserName=@username AND u.Active=1 AND p.Active=1 AND a.Active=1
  AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
  AND u.Monitor=1 AND p.MONITOR=1 AND u.MonitorBatchOpenFolder=1 AND p.MONITORBATCHOPENFOLDER=1
  AND (p.IDArea=a.IDArea OR EXISTS (
      SELECT 1 FROM dbo.AreasApplicationsMatch ap WHERE ap.IDApplication=a.IDApplication AND ap.IDArea=p.IDArea))
  AND (COALESCE(p.Line,N'')=N'' OR p.Line=@line)
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
'@ @{app=[int]$batch.IDApplication; username=$login.username; password=$login.password; line=[string]$batch.DestLine}))
    if ($allowed.Count -ne 1) {
        throw [ArgumentException]::new('An active fixture Monitor account with open-folder permission for this job and site is required.')
    }

    $folder = $selection.directory
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
        throw [ArgumentException]::new('The local batch folder is missing.')
    }
    Assert-LocalItem $folder
    return $folder
}

function Read-MonitorProcessingLog($Request) {
    $folder = Get-MonitorBatchFolder $Request
    $readerPattern = '\A4SERVICE_CodeReader_[0-9]{8}_[0-9]{6}([0-9]{3})?\.log\z'
    $releasePattern = '\ALogReleaseProcess_[0-9]{14}\.txt\z'
    $name = $Request.filename
    if ($null -ne $name -and ($name -isnot [string] -or
        ($name -notmatch $readerPattern -and $name -notmatch $releasePattern))) {
        throw [ArgumentException]::new('Choose a processing log from the selected batch folder.')
    }
    # Keep the newest CodeReader first. Each family's timestamp sorts in filename order.
    $names = @(Get-ChildItem -LiteralPath $folder -File -Force | ForEach-Object Name)
    $files = @($names | Where-Object { $_ -match $readerPattern } | Sort-Object -Descending)
    $files += @($names | Where-Object { $_ -match $releasePattern } | Sort-Object -Descending)
    if (-not $files.Count) {
        throw [ArgumentException]::new('No processing log exists for this batch.')
    }
    if ($null -eq $name) { $name = $files[0] }
    if ($name -notin $files) {
        throw [ArgumentException]::new('The selected processing log is missing. Reopen the log list.')
    }
    $path = Join-Path $folder $name
    Assert-LocalItem $path
    try {
        # CodeReader may still be appending, so allow its writes while reading.
        $stream = [IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]'ReadWrite,Delete')
        try {
            # shortcut: 4 MB per log over the JSON bridge; page the file if real logs exceed it.
            $tooLarge = $stream.Length -gt 4MB
            if (-not $tooLarge) { $text = [IO.StreamReader]::new($stream,[Text.Encoding]::UTF8).ReadToEnd() }
        } finally { $stream.Dispose() }
    } catch [IO.IOException],[UnauthorizedAccessException] {
        throw [ArgumentException]::new('Could not read the processing log. Check the local batch folder.')
    }
    if ($tooLarge) {
        throw [ArgumentException]::new('The processing log is larger than 4 MB. Use Apri cartella to open it.')
    }
    return @{files=$files; filename=$name; text=$text}
}
