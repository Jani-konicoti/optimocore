function Read-MonitorProduction($Request) {
    $login = Get-ValidationQueueCredentials $Request.review_login
    $parameters = $login + @{clone=$marker; import=$importMarker; ocrImport=$ocrImportMarker}
    foreach ($key in 'client','job','line','status','date_from','date_to') {
        $value = $Request.$key
        if ($value -isnot [string] -or $value.Length -gt 255) {
            throw [ArgumentException]::new('Enter valid production filters.')
        }
        if ($value -and $key.StartsWith('date_')) {
            $parsed = [datetime]::MinValue
            if (-not [datetime]::TryParseExact($value,'yyyy-MM-dd',[Globalization.CultureInfo]::InvariantCulture,
                    [Globalization.DateTimeStyles]::None,[ref]$parsed) -or $parsed.Year -lt 1753) {
                throw [ArgumentException]::new('Enter production dates as YYYY-MM-DD.')
            }
        }
        $parameters[$key] = $value
    }
    if ($parameters.date_from -and $parameters.date_to -and $parameters.date_from -gt $parameters.date_to) {
        throw [ArgumentException]::new('The first production date must be on or before the last.')
    }

    $profiles = @'
SELECT p.IDArea,p.Line
FROM dbo.Users u
JOIN dbo.UsersUsersProfilesMatch m ON m.IDUser=u.IDUser
JOIN dbo.UserProfiles p ON p.IDUserProfile=m.IDProfile
WHERE u.UserName=@username AND u.Active=1 AND p.Active=1
  AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
  AND u.Monitor=1 AND p.MONITOR=1 AND u.MonitorProductivity=1 AND p.MONITORPRODUCTIVITY=1
  AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
  AND GETDATE()>=p.Validity_From AND GETDATE()<DATEADD(day,1,p.Validity_To)
'@
    if (-not @(Read-Rows (New-Command $profiles $login)).Count) {
        throw [ArgumentException]::new('An active fixture Monitor account with production permission is required.')
    }

    $query = @"
WITH Profiles AS ($profiles)
SELECT b.IDBatch AS id,b.Name AS name,COALESCE(b.Customer,N'') AS client,COALESCE(b.Job,N'') AS job,
       COALESCE(b.DestLine,N'') AS line,COALESCE(CONVERT(nvarchar(255),b.Box),N'') AS box,b.Status AS status,
       COALESCE(b.NDoc,0) AS documents,COALESCE(b.NPag,0) AS files,COALESCE(b.NImg,0) AS images
FROM dbo.Batches b
JOIN dbo.Applications a ON a.IDApplication=b.IDApplication AND a.Active=1
WHERE ((b.IDBatch=N'1001' AND b.IDApplication=2)
       OR (b.Note IN (@clone,@import,@ocrImport) AND b.IDApplication IN (2,TRY_CONVERT(int,b.IDBatch))))
  AND EXISTS (SELECT 1 FROM Profiles p WHERE (p.IDArea=a.IDArea OR EXISTS (
      SELECT 1 FROM dbo.AreasApplicationsMatch ap
      WHERE ap.IDApplication=a.IDApplication AND ap.IDArea=p.IDArea))
      AND (COALESCE(p.Line,N'')=N'' OR p.Line=b.DestLine))
  AND (@client=N'' OR b.Customer=@client)
  AND (@job=N'' OR b.Job=@job)
  AND (@line=N'' OR b.DestLine=@line)
  AND (@status=N'' OR b.Status=@status)
  AND ((@date_from=N'' AND @date_to=N'') OR EXISTS (
      SELECT 1 FROM dbo.Operations o
      WHERE o.IDBatch=b.IDBatch AND o.IDApplication=b.IDApplication AND o.Activity<>N'SESSIONE'
        AND o.StartTime IS NOT NULL
        AND (@date_from=N'' OR CONVERT(date,o.StartTime)>=TRY_CONVERT(date,NULLIF(@date_from,N''),23))
        AND (@date_to=N'' OR CONVERT(date,o.StartTime)<=TRY_CONVERT(date,NULLIF(@date_to,N''),23))))
ORDER BY b.Customer,b.Job,b.IDBatch
"@
    return @{entries=@(Read-Rows (New-Command $query $parameters))}
}
