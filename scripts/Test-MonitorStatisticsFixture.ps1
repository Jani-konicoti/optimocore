param(
    [Parameter(Mandatory)][ValidatePattern('^rea_stat_[a-f0-9]{12}$')][string]$Username,
    [ValidateSet('allow','user-denied','profile-denied','inactive','expired','site-denied','area-denied','remove')][string]$Mode = 'allow',
    [ValidatePattern('^[1-9][0-9]{7}$')][string]$SeedBatch,
    [ValidateSet('user','profile')][string]$DenyProduction,
    [ValidateSet('user','profile')][string]$DenyOpenFolder
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $sql.Open()
    $cmd = $sql.CreateCommand()
    $cmd.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $null = $cmd.Parameters.AddWithValue('@name',$Username)
    $cmd.CommandText = @'
DELETE m FROM dbo.UsersUsersProfilesMatch m JOIN dbo.Users u ON m.IDUser=u.IDUser
WHERE u.UserName=@name AND u.Description=N'Statistics read-only test';
DELETE dbo.Users WHERE UserName=@name AND Description=N'Statistics read-only test';
DELETE dbo.UserProfiles WHERE Name=@name AND Description=N'Statistics read-only test';
'@
    $null = $cmd.ExecuteNonQuery()
    if ($Mode -ne 'remove') {
        $null = $cmd.Parameters.AddWithValue('@password',[Console]::In.ReadToEnd())
        $null = $cmd.Parameters.AddWithValue('@mode',$Mode)
        $cmd.CommandText = @'
INSERT dbo.Users (UserName,Password,Description,Active,Monitor,MonitorStatistic)
VALUES (@name,@password,N'Statistics read-only test',CASE WHEN @mode='inactive' THEN 0 ELSE 1 END,
        1,CASE WHEN @mode='user-denied' THEN 0 ELSE 1 END);
DECLARE @uid int=SCOPE_IDENTITY();
INSERT dbo.UserProfiles (Name,Description,Active,IDArea,Line,MONITOR,MONITORSTATISTIC)
VALUES (@name,N'Statistics read-only test',1,CASE WHEN @mode='area-denied' THEN -123 ELSE 1 END,
        CASE WHEN @mode='site-denied' THEN 'statistics-other-site' ELSE '' END,
        1,CASE WHEN @mode='profile-denied' THEN 0 ELSE 1 END);
INSERT dbo.UsersUsersProfilesMatch (IDUser,IDProfile,Validity_To)
VALUES (@uid,SCOPE_IDENTITY(),CASE WHEN @mode='expired' THEN '20000101' ELSE '20991231' END);
'@
        $null = $cmd.ExecuteNonQuery()
        if ($DenyProduction) {
            $cmd.CommandText = if ($DenyProduction -eq 'user') {
                "UPDATE dbo.Users SET MonitorProductivity=0 WHERE UserName=@name AND Description=N'Statistics read-only test'"
            } else {
                "UPDATE dbo.UserProfiles SET MONITORPRODUCTIVITY=0 WHERE Name=@name AND Description=N'Statistics read-only test'"
            }
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable permission record.' }
        }
        if ($DenyOpenFolder) {
            $cmd.CommandText = if ($DenyOpenFolder -eq 'user') {
                "UPDATE dbo.Users SET MonitorBatchOpenFolder=0 WHERE UserName=@name AND Description=N'Statistics read-only test'"
            } else {
                "UPDATE dbo.UserProfiles SET MONITORBATCHOPENFOLDER=0 WHERE Name=@name AND Description=N'Statistics read-only test'"
            }
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one disposable permission record.' }
        }
    }
    if ($SeedBatch) {
        $cmd.Parameters.Clear()
        $null = $cmd.Parameters.AddWithValue('@id',$SeedBatch)
        $cmd.CommandText = "SELECT COUNT(*) FROM dbo.Batches WHERE IDBatch=@id AND Status=N'READY' AND LockUser=N'' AND LockStation=N'' AND Note=N'Optimo standalone legacy fixture copy of batch 1001' AND IDApplication=CONVERT(int,@id)"
        if ($cmd.ExecuteScalar() -ne 1) { throw 'Expected a fresh disposable statistics batch.' }
        $path = Join-Path (Split-Path -Parent $PSScriptRoot) ".local/legacy-validation/$SeedBatch/Data.mdb"
        $builder = New-Object System.Data.OleDb.OleDbConnectionStringBuilder
        $builder['Provider']='Microsoft.Jet.OLEDB.4.0'; $builder['Data Source']=[string]$path
        $jet = New-Object System.Data.OleDb.OleDbConnection $builder.ConnectionString
        try {
            $jet.Open()
            $edit=$jet.CreateCommand()
            $edit.CommandText='SELECT IDDoc,IDField FROM [Data] WHERE IDField<>0 AND IDDoc>0 ORDER BY IDDoc,IDField'
            $reader=$edit.ExecuteReader(); $rows=@()
            try { while($reader.Read()) { $rows+=,@([int]$reader['IDDoc'],[int]$reader['IDField']) } }
            finally { $reader.Dispose() }
            $first=$rows[0][0]; $index=0
            foreach($row in $rows) {
                $status=if($row[0] -ne $first) {99} elseif($index -eq 0) {0} elseif($index -eq 1) {-1} elseif($index -eq 3) {98} else {1}
                $edit.CommandText="UPDATE [Data] SET Status=$status,ModUser='statistics-test' WHERE IDDoc=$($row[0]) AND IDField=$($row[1])"
                $null=$edit.ExecuteNonQuery(); $index++
            }
            $edit.Dispose()
            "Seeded disposable $SeedBatch with mixed published review states."
        } finally { $jet.Dispose() }
    }
    $cmd.Dispose()
} finally { $sql.Dispose() }
