param(
    [Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet('Overlap','UnsupportedHook','RestoreHook')][string]$Action
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$sql = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $sql.Open()
    $cmd = $sql.CreateCommand()
    try {
        $cmd.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
        if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
        $null = $cmd.Parameters.AddWithValue('@batch',$BatchId)
        $null = $cmd.Parameters.AddWithValue('@action',$Action)
        $cmd.CommandText = @'
UPDATE f
SET [List]=CASE WHEN @action=N'Overlap' THEN [List]+N'|Signed' ELSE [List] END,
    OnCheck=CASE WHEN @action=N'UnsupportedHook' THEN N'Unsupported fixture hook' ELSE N'' END
FROM dbo.Fields f JOIN dbo.Batches b ON b.IDApplication=f.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=CONVERT(int,@batch)
  AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001' AND b.LockUser=N'' AND b.LockStation=N''
  AND f.Name=N'DOCUMENT_SUBTYPE' AND f.CharType=N'L' AND f.[List] LIKE N'DEPENDENT~DOCUMENT_TYPE~%'
  AND (@action<>N'Overlap' OR f.[List] LIKE N'%~Other|Other document');
'@
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected one dependent-list field on an unlocked disposable job.' }
    } finally { $cmd.Dispose() }
} finally { $sql.Dispose() }
