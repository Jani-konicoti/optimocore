param(
    [Parameter(Mandatory)][ValidatePattern('^rea_priority_[a-f0-9]{12}$')][string]$Username,
    [switch]$Remove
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
        $null = $cmd.Parameters.AddWithValue('@username',$Username)
        $cmd.CommandText = if ($Remove) {
@'
DELETE m FROM dbo.UsersUsersProfilesMatch m JOIN dbo.Users u ON u.IDUser=m.IDUser
WHERE u.UserName=@username AND u.Description=N'Standalone priority denial test';
DELETE dbo.Users WHERE UserName=@username AND Description=N'Standalone priority denial test';
DELETE dbo.UserProfiles WHERE Name=@username AND Description=N'Standalone priority denial test';
'@
        } else {
@'
INSERT dbo.Users (UserName,Password,Description,Active,MonitorBatchChangePriority,MonitorChangeStatus,MonitorBatchUnlock,MonitorAssignBatch,MonitorEditBatchField)
VALUES (@username,@password,N'Standalone priority denial test',1,1,1,1,1,1);
DECLARE @user int=SCOPE_IDENTITY();
INSERT dbo.UserProfiles (Name,Description,Active,MONITORBATCHCHANGEPRIORITY,MONITORCHANGESTATUS,MONITORBATCHUNLOCK,MONITORASSIGNBATCH,MONITOREDITBATCHFIELD)
VALUES (@username,N'Standalone priority denial test',1,0,0,0,0,0);
INSERT dbo.UsersUsersProfilesMatch (IDUser,IDProfile) VALUES (@user,SCOPE_IDENTITY());
'@
        }
        if (-not $Remove) {
            # The runner supplies an ephemeral synthetic password on stdin.
            $null = $cmd.Parameters.AddWithValue('@password',[Console]::In.ReadToEnd())
        }
        $null = $cmd.ExecuteNonQuery()
        $tx.Commit()
    } finally { $tx.Dispose(); $cmd.Dispose() }
} finally { $sql.Dispose() }
