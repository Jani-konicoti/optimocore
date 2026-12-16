function Read-ValidationQueue([string]$BatchId = '') {
    $credentials = Get-Content -LiteralPath (Join-Path $local 'fixture/credentials.json') -Raw | ConvertFrom-Json
    $username = [string]$credentials.app_user
    $password = [string]$credentials.app_password
    if (-not $username -or -not $password -or $password.Length -gt 255) {
        throw [ArgumentException]::new('Configure a reviewer account for the local fixture.')
    }
    $rows = @(Read-Rows (New-Command @'
SELECT b.IDBatch AS id, b.Job AS job, b.Name AS name, p.ProcessName AS process_name,
       p.IDProcess AS process_id, b.Status AS sql_status,
       CONVERT(bit, CASE WHEN b.Status=p.EndInt THEN 1 ELSE 0 END) AS interrupted,
       b.Priority AS priority, b.NDoc AS documents, b.NRec AS records, b.NImg AS images,
       COALESCE(NULLIF(b.ModUser,N''),b.InsUser,N'') AS reviewer, COALESCE(b.DestUser,N'') AS assignee,
       CONVERT(char(16),b.InsDate,120) AS inserted, b.Path AS batch_path,
       sys.fn_varbintohexstr(CONVERT(varbinary(max),b.RowVersion)) AS row_version
FROM dbo.Batches b
JOIN dbo.Applications a WITH (HOLDLOCK) ON a.IDApplication=b.IDApplication AND a.Active=1
JOIN dbo.Process p WITH (HOLDLOCK) ON p.IDApplication=a.IDApplication
WHERE (@batch=N'' OR b.IDBatch=@batch)
  AND LEN(b.IDBatch)=8 AND b.IDBatch LIKE N'[1-9]%' AND b.IDBatch NOT LIKE N'%[^0-9]%'
  AND b.IDApplication IN (2,TRY_CONVERT(int,b.IDBatch)) AND b.Note IN (@clone,@import,@ocrImport)
  AND b.Status IN (p.[Start],p.EndInt) AND b.LockUser=N'' AND b.LockStation=N''
  AND (COALESCE(b.DestUser,N'')=N'' OR b.DestUser=@username)
  AND NOT EXISTS (SELECT 1 FROM dbo.Process duplicate WITH (HOLDLOCK)
                  WHERE duplicate.IDApplication=p.IDApplication AND duplicate.ProcessName=p.ProcessName
                    AND duplicate.IDProcess<>p.IDProcess)
  AND EXISTS (
    SELECT 1 FROM dbo.Users u WITH (HOLDLOCK)
    JOIN dbo.UsersUsersProfilesMatch m WITH (HOLDLOCK) ON m.IDUser=u.IDUser
    JOIN dbo.UserProfiles profile WITH (HOLDLOCK) ON profile.IDUserProfile=m.IDProfile
    WHERE u.UserName=@username AND u.Active=1 AND u.DataValidation=1
      AND CONVERT(varbinary(max),u.Password)=CONVERT(varbinary(max),CONVERT(nvarchar(255),@password))
      AND profile.IDArea=a.IDArea AND profile.Active=1 AND profile.DataValidation=1
      AND GETDATE()>=m.Validity_From AND GETDATE()<DATEADD(day,1,m.Validity_To)
      AND GETDATE()>=profile.Validity_From AND GETDATE()<DATEADD(day,1,profile.Validity_To)
      AND (COALESCE(b.DestLine,N'')=N'' OR profile.Line=b.DestLine)
      AND (COALESCE(profile.DataValidationViewOnlyMyBatches,0)=0 OR b.DestUser=u.UserName)
  )
ORDER BY b.Job,p.ProcessName,b.Priority DESC,b.InsDate,b.IDBatch
'@ @{batch=$BatchId; username=$username; password=$password; clone=$marker; import=$importMarker; ocrImport=$ocrImportMarker}))
    foreach ($row in $rows) {
        $path = Join-Path $copies $row.id
        if ($row.batch_path.TrimEnd('\') -ne $path) { continue }
        $folder = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
        $data = Get-Item -LiteralPath (Join-Path $path 'Data.mdb') -ErrorAction SilentlyContinue
        if (-not $folder.PSIsContainer -or -not $data -or $data.PSIsContainer -or
            (($folder.Attributes -bor $data.Attributes) -band [IO.FileAttributes]::ReparsePoint)) { continue }
        $row.Remove('batch_path')
        $row
    }
}
