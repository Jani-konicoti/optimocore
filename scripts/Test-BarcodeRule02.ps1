param(
    [Parameter(Mandatory)][string]$CorePath,
    [Parameter(Mandatory)][guid]$RunId,
    [Parameter(Mandatory)][ValidateSet('Reader','Jet')][string]$Phase
)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) { throw 'Use 32-bit Windows PowerShell.' }
$core = (Resolve-Path -LiteralPath $CorePath).Path
$workspace = Split-Path -Parent $PSScriptRoot
$Run = Join-Path $workspace ('.local\evidence\barcode-rule02\' + $RunId.ToString('N'))
if ($Phase -eq 'Reader') {
    $Run = (New-Item -ItemType Directory -Path $Run).FullName
} elseif (!(Test-Path -LiteralPath $Run -PathType Container)) {
    throw 'Run the reader phase first with this run ID.'
}
$Run = (Resolve-Path -LiteralPath $Run).Path
$profileHash = '1180d6eeb3894d048204d599dab831abe1127a5692c0b4165ea7e51cedac4ffd'
$profileFile = @(Get-ChildItem -LiteralPath "$core\ExportProfiles" -File | Where-Object {
    (Get-FileHash -LiteralPath $_.FullName).Hash -eq $profileHash
})
if ($profileFile.Count -ne 1) { throw 'Expected one exact matching export.' }
$profile = Get-Content -LiteralPath $profileFile[0].FullName -Raw | ConvertFrom-Json
$rule = @($profile.Parameters | Where-Object { ([string]$_.Name).Trim() -eq 'DocGenerator' -and ([string]$_.Value).Trim() -eq '02' })
$cover = @($profile.Parameters | Where-Object { ([string]$_.Name).Trim() -eq 'DocGenerator' -and ([string]$_.Value).Trim() -eq 'TestaPacco' })
$field = @($profile.Fields | Where-Object { ([string]$_.Name).Trim() -eq ([string]$rule[0].Condition).Trim() })
if ($rule.Count -ne 1 -or $cover.Count -ne 1 -or $cover[0].Condition -eq '1' -or
    $field.Count -ne 1 -or !$field[0].ReadFileOCRScan -or $field[0].OCRScanFieldPosition -ne 2 -or
    $profile.Applications[0].FileOCRScanSeparator -ne '|' -or
    $profile.Applications[0].FileOCRScan -notmatch '4ServiceBarcodeRecognition') {
    throw 'Export does not have the expected separation and import settings.'
}
$flags = [Reflection.BindingFlags]'Public,NonPublic,Instance,Static'
function Copy-Build($Component, $Name, $Hash) {
    $source = Join-Path $core $Component
    $destination = (New-Item -ItemType Directory -Path (Join-Path $Run $Component) -Force).FullName
    if ((Get-FileHash -LiteralPath (Join-Path $source $Name)).Hash -ne $Hash) { throw 'Source build mismatch.' }
    Get-ChildItem -LiteralPath $source -File | Where-Object { $_.Extension -eq '.dll' -or $_.Name -eq $Name } |
        Copy-Item -Destination $destination
    $binary = Join-Path $destination $Name
    if ((Get-FileHash -LiteralPath $binary).Hash -ne $Hash) { throw 'Copied build mismatch.' }
    Get-ChildItem -LiteralPath $destination -File | Unblock-File
    [Reflection.Assembly]::LoadFrom($binary)
}
function Save-Rows($Connection, $Name) {
    $cmd = $Connection.CreateCommand()
    $cmd.CommandText = 'SELECT ID, RecNum, ImageName, FieldValue, IDDoc, Status FROM [Data] ORDER BY RecNum'
    $cursor = $cmd.ExecuteReader()
    $rows = @(while ($cursor.Read()) {
        [pscustomobject]@{
            ID = [int]$cursor['ID']; RecNum = [int]$cursor['RecNum']; ImageName = [string]$cursor['ImageName']
            FieldValue = [string]$cursor['FieldValue']; IDDoc = [int]$cursor['IDDoc']; Status = [int]$cursor['Status']
        }
    })
    $cursor.Dispose()
    $cmd.Dispose()
    $rows | Export-Csv -LiteralPath (Join-Path $Run $Name) -NoTypeInformation
    $rows
}
$pages = @('01-page.tif', '02-page.tif', '03-separator.tif', '04-page.tif')
$values = @('111111', '111111', '222222', '222222')
$scan = Join-Path $Run 'scans'
$out = Join-Path $scan '4ServiceBarcodeRecognition.txt'
if ($Phase -eq 'Reader') {
    $null = New-Item -ItemType Directory -Path $scan -Force
    $assembly = Copy-Build 'CodeReader.NEW' '4SERVICE_CodeReader.exe' 'affde7db88b7c174eb2e23fe7adf2c48ac4f5b8862f22375dccd98be77cbe827'
    if ($assembly.ManifestModule.ModuleVersionId -ne '84d0bf1a-9578-471b-ad7a-3ca27a1bfb34') { throw 'Reader MVID mismatch.' }
    Add-Type -AssemblyName System.Drawing
    $null = [Reflection.Assembly]::LoadFrom((Join-Path $Run 'CodeReader.NEW\zxing.dll'))
    $writer = New-Object ZXing.BarcodeWriter
    $writer.Format = [ZXing.BarcodeFormat]::CODE_39
    $writer.Options.Width = 1000
    $writer.Options.Height = 340
    for ($i = 0; $i -lt $pages.Count; $i++) {
        $bmp = $writer.Write($values[$i])
        try { $bmp.Save((Join-Path $scan $pages[$i]), [Drawing.Imaging.ImageFormat]::Tiff) }
        finally { $bmp.Dispose() }
    }
    $program = $assembly.GetType('FourService.Program', $true)
    $program.GetMethod('InitLogger', $flags).Invoke($null, @($Run))
    $type = $assembly.GetType('FourService.DB.Parameters', $true)
    $listType = [System.Collections.Generic.List[object]].GetGenericTypeDefinition().MakeGenericType(@($type))
    $parameters = [Activator]::CreateInstance($listType)
    foreach ($row in $profile.Parameters | Where-Object { $_.Name -match '^(CODICI|TIPOLOGIACODICI1D|BARCODEFILTERS|ESTENSIONEFILE|ROI|REGEX.*)$' }) {
        $parameter = [Activator]::CreateInstance($type)
        foreach ($key in @('Name','Value','Condition','Category')) { $parameter.$key = [string]$row.$key }
        $parameters.Add($parameter)
    }
    $cfg = $assembly.GetType('FourService.Configurator.Configuration', $true)
    $pArgs = [object[]]::new(1)
    $pArgs[0] = $parameters
    $cfg.GetProperty('ParametersList', $flags).SetValue($null, $parameters)
    $cfg.GetProperty('FileType', $flags).SetValue($null, 'TIF')
    $cfg.GetMethod('GetCodes', $flags).Invoke($null, $pArgs)
    $cfg.GetMethod('GetRoi', $flags).Invoke($null, $pArgs)
    $filters = $cfg.GetMethod('GetFiltersEnabled', $flags).Invoke($null, $pArgs)
    if (!$cfg.GetProperty('BarcodeEnabled', $flags).GetValue($null)) { throw 'Barcode type disabled.' }
    $readerType = $assembly.GetType('FourService.ImageCodeReader', $true)
    $reader = [Activator]::CreateInstance($readerType, $true)
    $reader.BatchPath = $scan + '\'
    $reader.FileNameBarcode = $out
    $reader.ActivateFilter = $filters
    $readerType.GetMethod('DetectCodes', $flags).Invoke($reader, $null)
    Get-Content -LiteralPath $out
    return
}

$decoded = Get-Content -LiteralPath $out
$decoded | Set-Content -LiteralPath (Join-Path $Run 'barcode-input.txt')
if (@($decoded).Count -ne $pages.Count) { throw 'Expected one barcode row per scan.' }
$dbPath = Join-Path $Run 'Data.mdb'
if (Test-Path -LiteralPath $dbPath) { throw 'Select a fresh run directory.' }
$imageHashes = @($pages | ForEach-Object { (Get-FileHash -LiteralPath (Join-Path $scan $_)).Hash })
$template = Join-Path $core 'Empty.mdb'
if ((Get-FileHash -LiteralPath $template).Hash -ne 'e48e341a088df01bbaa0e947a703dfc673a0878b9f4c6cf632a89d0f673f7931') { throw 'Empty template digest mismatch.' }
Copy-Item -LiteralPath $template -Destination $dbPath
$assembly = Copy-Build 'DocGenerator' '4Service.DocGenerator.exe' 'f62c6b73991308f6421db6e61aab07cb6b0cb3cf28849d97d251063d7c62e022'
$module = $assembly.ManifestModule
if ($module.ModuleVersionId -ne 'a48a6706-b529-4a68-8eb4-14e6d08de6a2') { throw 'DocGenerator MVID mismatch.' }
$split = $module.ResolveMethod(0x06000028)
$persist = $module.ResolveMethod(0x0600002a)
$type = $split.DeclaringType
$form = [Runtime.Serialization.FormatterServices]::GetUninitializedObject($type)
$connection = New-Object System.Data.OleDb.OleDbConnection "Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$dbPath"
$connection.Open()
try {
    $cmd = $connection.CreateCommand()
    $cmd.CommandText = 'SELECT COUNT(*) FROM [Data]'
    if ($cmd.ExecuteScalar() -ne 0) { throw 'Jet template was populated.' }
    for ($i = 0; $i -lt $pages.Count; $i++) {
        $columns = $decoded[$i].Split([char]$profile.Applications[0].FileOCRScanSeparator)
        $value = $columns[[int]$field[0].OCRScanFieldPosition - 1]
        if ($columns.Count -ne 2 -or $columns[0] -cne $pages[$i] -or $value -cne $values[$i]) {
            throw 'Barcode output did not match the expected image order and values.'
        }
        $cmd.CommandText = "INSERT INTO [Data] (RecNum, IDDoc, IDField, FieldName, FieldValue, Status, ImageName) VALUES ($($i+1), 1, 1, 'SYNTHETIC_BARCODE', '$value', 1, '$($pages[$i])')"
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Jet insert failed.' }
    }
    $cmd.Dispose()
    $before = @(Save-Rows $connection 'before.csv')
    $settings = @{
        AccessCn = $connection; iRecNum = [long]1; iIDDoc = [long]0; iPag = [long]0
        bCambioValore = $true; FieldNameCambioValore = [string[]]@('SYNTHETIC_BARCODE')
        TestaPacco = 'N'; sStatoCorrente = ''; CurrentFieldValue = ''; sDirTmp4Service = "$Run\"
        IDDBSQLBatch = [long]900001
    }
    foreach ($key in $settings.Keys) { $type.GetField($key, $flags).SetValue($form, $settings[$key]) }
    for ($i = 0; $i -lt $pages.Count; $i++) {
        $split.Invoke($form, @([long]($i+1)))
        if (Test-Path -LiteralPath (Join-Path $Run '900001.KO')) { throw 'DocGenerator wrote a failure log.' }
        $id = [long]$type.GetField('iIDDoc', $flags).GetValue($form)
        $persist.Invoke($form, @([long]($i+1), $id))
    }
} finally { $connection.Dispose() }
$connection = New-Object System.Data.OleDb.OleDbConnection "Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$dbPath;Mode=Read"
$connection.Open()
try { $after = @(Save-Rows $connection 'after.csv') } finally { $connection.Dispose() }
if ($after.Count -ne $before.Count -or ($after.IDDoc -join ',') -ne '1,1,2,2') { throw 'Unexpected grouping.' }
for ($i = 0; $i -lt $before.Count; $i++) {
    foreach ($k in @('ID','RecNum','ImageName','FieldValue','Status')) {
        if ($before[$i].$k -cne $after[$i].$k) { throw "Page identity, value or status changed: $k." }
    }
    if ((Get-FileHash -LiteralPath (Join-Path $scan $pages[$i])).Hash -ne $imageHashes[$i]) {
        throw 'Scan was changed.'
    }
}
$after | Format-Table -AutoSize
