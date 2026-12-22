param(
    [Parameter(Mandatory)][ValidatePattern('^[1-9][0-9]{7}$')][string]$BatchId,
    [Parameter(Mandatory)][ValidateSet('valid','unsupported-rule','bad-target')][string]$Mode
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
        $rule = 'IF(LEN(BARCODECOMPLETO)=20;BARCODE=MID(BARCODECOMPLETO,3,17);BARCODE=BARCODECOMPLETO)'
        if ($Mode -eq 'unsupported-rule') { $rule += '~UNSUPPORTED()' }
        $null = $cmd.Parameters.AddWithValue('@rule',$rule)
        $null = $cmd.Parameters.AddWithValue('@length',$(if ($Mode -eq 'bad-target') { 16 } else { 17 }))
        $cmd.CommandText = @'
UPDATE f SET PostProc=CASE WHEN f.Name=N'BARCODECOMPLETO' THEN @rule ELSE N'' END,
    MaxLength=CASE WHEN f.Name=N'BARCODE' THEN @length ELSE 20 END
FROM dbo.Fields f JOIN dbo.Batches b ON b.IDApplication=f.IDApplication
WHERE b.IDBatch=@batch AND b.IDApplication=CONVERT(int,@batch)
  AND b.Note=N'Optimo standalone legacy fixture copy of batch 1001'
  AND b.LockUser=N'' AND b.LockStation=N'' AND b.Status=N'READY'
  AND f.Name IN (N'BARCODECOMPLETO',N'BARCODE')
'@
        if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected an unlocked disposable barcode job.' }
        $tx.Commit()
    } finally { $tx.Dispose(); $cmd.Dispose() }
} finally { $sql.Dispose() }
