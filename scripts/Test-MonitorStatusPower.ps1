param(
    [Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId,
    [Parameter(Mandatory)][ValidatePattern('^rea_status_[a-f0-9]{12}$')][string]$Tag,
    [ValidateSet('Create','ReducePower','Revoke','Remove')][string]$Action = 'Create'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $sql.Open()
    $cmd = $sql.CreateCommand()
    $cmd.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $tx = $sql.BeginTransaction()
    try {
        $cmd.Transaction = $tx
        $null = $cmd.Parameters.AddWithValue('@batch',$BatchId)
        $null = $cmd.Parameters.AddWithValue('@tag',$Tag)
        $null = $cmd.Parameters.AddWithValue('@high',($Tag+'_high'))
        $cmd.CommandText = @'
SELECT a.IDArea FROM dbo.Batches b JOIN dbo.Applications a ON a.IDApplication=b.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=CONVERT(int,@batch)
  AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001';
'@
        $area = $cmd.ExecuteScalar()
        if ($null -eq $area -or $area -is [DBNull]) { throw 'Expected an app-created disposable batch with its own job.' }
        switch ($Action) {
            'Create' {
                $passwords = [Console]::In.ReadToEnd() | ConvertFrom-Json
                $null = $cmd.Parameters.AddWithValue('@app',[int]$BatchId)
                $null = $cmd.Parameters.AddWithValue('@area',[int]$area)
                $null = $cmd.Parameters.AddWithValue('@low',($Tag+'_low'))
                $null = $cmd.Parameters.AddWithValue('@lowPassword',[string]$passwords.low)
                $null = $cmd.Parameters.AddWithValue('@highPassword',[string]$passwords.high)
                $cmd.CommandText = @'
IF EXISTS (SELECT 1 FROM dbo.Status WHERE IDApplication=@app)
    THROW 50000, 'Expected a fresh isolated status catalog.', 1;
INSERT dbo.Status (IDApplication,Name,MinPower) VALUES (@app,N'READY',3),(@app,N'PAUSED',1),(@app,N'DONE',5);
INSERT dbo.Users (UserName,Password,Description,Active,MonitorChangeStatus)
VALUES (@low,@lowPassword,@tag,1,1),(@high,@highPassword,@tag,1,1);
INSERT dbo.UserProfiles (IDArea,Name,Description,Active,Power,MONITORCHANGESTATUS)
VALUES (@area,@low,@tag,1,1,1),(@area,@high,@tag,1,5,1);
INSERT dbo.UsersUsersProfilesMatch (IDUser,IDProfile)
SELECT u.IDUser,p.IDUserProfile FROM dbo.Users u JOIN dbo.UserProfiles p ON p.Name=u.UserName
WHERE u.Description=@tag AND p.Description=@tag;
'@
            }
            'ReducePower' {
                $cmd.CommandText = 'UPDATE dbo.UserProfiles SET Power=1 WHERE Name=@high AND Description=@tag;'
            }
            'Revoke' {
                $cmd.CommandText = 'UPDATE dbo.UserProfiles SET MONITORCHANGESTATUS=0 WHERE Name=@high AND Description=@tag;'
            }
            'Remove' {
                $cmd.CommandText = @'
DELETE m FROM dbo.UsersUsersProfilesMatch m JOIN dbo.Users u ON u.IDUser=m.IDUser WHERE u.Description=@tag;
DELETE dbo.Users WHERE Description=@tag;
DELETE dbo.UserProfiles WHERE Description=@tag;
'@
            }
        }
        $null = $cmd.ExecuteNonQuery()
        $tx.Commit()
    } finally { $tx.Dispose(); $cmd.Dispose() }
} finally { $sql.Dispose() }
