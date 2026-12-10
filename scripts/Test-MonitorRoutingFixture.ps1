param(
    [Parameter(Mandatory)][ValidatePattern('^rea_route_[a-f0-9]{12}$')][string]$Prefix,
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
        $null = $cmd.Parameters.AddWithValue('@tag',$Prefix)
        if ($Remove) {
            $cmd.CommandText = @'
DELETE m FROM dbo.UsersUsersProfilesMatch m JOIN dbo.Users u ON u.IDUser=m.IDUser WHERE u.Description=@tag;
DELETE dbo.Users WHERE Description=@tag;
DELETE dbo.UserProfiles WHERE Description=@tag;
DELETE dbo.Lines WHERE Description IN (@tag+N'-A',@tag+N'-B');
'@
            $null = $cmd.ExecuteNonQuery()
        } else {
            # Ephemeral synthetic passwords arrive over stdin, never as process arguments.
            $passwords = [Console]::In.ReadToEnd() | ConvertFrom-Json
            $cmd.CommandText = @'
DECLARE @area int=(SELECT IDArea FROM dbo.Applications WHERE IDApplication=2);
INSERT dbo.Lines (IDArea,Description) VALUES (@area,@tag+N'-A'),(@area,@tag+N'-B');
'@
            $null = $cmd.ExecuteNonQuery()
            foreach ($role in 'a','b','denied','router','scoped') {
                $cmd.Parameters.Clear()
                $null = $cmd.Parameters.AddWithValue('@tag',$Prefix)
                $null = $cmd.Parameters.AddWithValue('@username',($Prefix+'_'+$role))
                $null = $cmd.Parameters.AddWithValue('@password',[string]$passwords.$role)
                $null = $cmd.Parameters.AddWithValue('@line',$(if ($role -eq 'scoped') { $Prefix+'-A' } elseif ($role -in 'a','b') { $Prefix+'-'+$role.ToUpperInvariant() } else { '' }))
                $null = $cmd.Parameters.AddWithValue('@route',($role -in 'router','scoped'))
                $cmd.CommandText = @'
DECLARE @area int=(SELECT IDArea FROM dbo.Applications WHERE IDApplication=2);
INSERT dbo.Users (UserName,Password,Description,Active,Line,MonitorAssignBatch,MonitorAssignBatchLine)
VALUES (@username,@password,@tag,1,@line,1,1);
DECLARE @user int=SCOPE_IDENTITY();
INSERT dbo.UserProfiles (IDArea,Name,Description,Active,Line,MONITORASSIGNBATCH,MONITORASSIGNBATCHLINE)
VALUES (@area,@username,@tag,1,@line,0,@route);
INSERT dbo.UsersUsersProfilesMatch (IDUser,IDProfile) VALUES (@user,SCOPE_IDENTITY());
'@
                $null = $cmd.ExecuteNonQuery()
            }
        }
        $tx.Commit()
    } finally { $tx.Dispose(); $cmd.Dispose() }
} finally { $sql.Dispose() }
