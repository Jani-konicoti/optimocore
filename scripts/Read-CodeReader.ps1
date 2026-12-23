param([Parameter(Mandatory)][string]$FrameDirectory)

$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) { throw 'Use 32-bit Windows PowerShell.' }
$runtime = Join-Path (Split-Path -Parent $PSScriptRoot) '.local/runtime/codereader-new'
$files = @{
    '4SERVICE_CodeReader.exe' = 'AFFDE7DB88B7C174EB2E23FE7ADF2C48AC4F5B8862F22375DCCD98BE77CBE827'
    'Dapper.dll' = '726919E8FCA16E0E1D0EFCB80D7CB473D77A6C045411ED7488942CC9BD7DF689'
    'FourServiceLibraries.dll' = '68C11683D8CCFC496DF9333B80255546CAC68279334BB0CD1B17F722430080EF'
    'GdPicture.NET.12.dll' = 'B01A8BFB3EC2F8D84031513C3F2B7E9C3B5619561EA135800DA086A1C344D7C3'
    'GdPicture.NET.12.barcode.1d.reader.dll' = '195E30F7AD1E0CDBB0E191C710F6AB00B3400A5147CB1725C6D0EF6706FC7367'
    'GdPicture.NET.12.filters.dll' = 'E8D74B93898D4756C15A0ECF37AE80C5B64E8FF6D74C14C60124BA1EE7B5D93A'
    'GdPicture.NET.12.image.gdimgplug.dll' = 'A6F3F58BD894EDCE4DD495ACCA9183C2CDB132AA230EBC8D9A7FE24579D709B2'
    'GdPicture.NET.12.jbig2.encoder.dll' = '3CB4272DB5151F202C4AB1598CE9C3F06579C5A57A9F50A9E425B45580B95A48'
    'GdPicture.NET.12.omr.dll' = '29C89606D406C8A0C7C6923A5E849DCD526DAA18D04BCDCBBBC56B98A9C37EC3'
    'GdPicture.NET.9.dll' = '1436847B85565268BDA4598E7ED86E1B2EFF5AAC5DF394597CC9AC10F6883657'
    'zxing.dll' = '6314D5DA3A64D191D0CBE0E73CC53FB87C4C118306549237C13EB097E930DC03'
}
$frames = (Resolve-Path -LiteralPath $FrameDirectory).Path
$output = Join-Path $frames '4ServiceBarcodeRecognition.txt'
if (Test-Path -LiteralPath $output) { throw 'Use a fresh frame directory.' }
# Copy only the verified components into this run. Do not load the vendor's app config.
$components = (New-Item -ItemType Directory -Path (Join-Path $frames 'reader')).FullName
$sha256 = [Security.Cryptography.SHA256]::Create()
try {
    foreach ($file in $files.Keys) {
        $destination = Join-Path $components $file
        Copy-Item -LiteralPath (Join-Path $runtime $file) -Destination $destination
        $stream = [IO.File]::OpenRead($destination)
        try { $hash = [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '') }
        finally { $stream.Dispose() }
        if ($hash -ne $files[$file]) { throw "Unexpected CodeReader component: $file." }
    }
} finally { $sha256.Dispose() }
$assembly = [Reflection.Assembly]::LoadFrom((Join-Path $components '4SERVICE_CodeReader.exe'))
if ($assembly.ManifestModule.ModuleVersionId -ne '84d0bf1a-9578-471b-ad7a-3ca27a1bfb34') {
    throw 'Unexpected CodeReader module.'
}
$flags = [Reflection.BindingFlags]'Public,NonPublic,Instance,Static'
$program = $assembly.GetType('FourService.Program', $true)
$program.GetMethod('InitLogger', $flags).Invoke($null, @($frames))
$parameterType = $assembly.GetType('FourService.DB.Parameters', $true)
$listType = [Collections.Generic.List[object]].GetGenericTypeDefinition().MakeGenericType(@($parameterType))
$parameters = [Activator]::CreateInstance($listType)
foreach ($entry in @{CODICI='BARCODE'; TIPOLOGIACODICI1D='CODE39;CODE128'}.GetEnumerator()) {
    $parameter = [Activator]::CreateInstance($parameterType)
    $parameter.Name = $entry.Key
    $parameter.Value = $entry.Value
    $parameter.Condition = ''
    $parameter.Category = 'CODEREADER'
    $parameters.Add($parameter)
}
$configuration = $assembly.GetType('FourService.Configurator.Configuration', $true)
$arguments = [object[]]::new(1)
$arguments[0] = $parameters
$configuration.GetProperty('ParametersList', $flags).SetValue($null, $parameters)
$configuration.GetProperty('FileType', $flags).SetValue($null, 'TIF')
$configuration.GetMethod('GetCodes', $flags).Invoke($null, $arguments)
$filters = $configuration.GetMethod('GetFiltersEnabled', $flags).Invoke($null, $arguments)
$detect = $assembly.ManifestModule.ResolveMethod(0x06000009)
if ($detect.Name -ne 'DetectCodes' -or $detect.DeclaringType.FullName -ne 'FourService.ImageCodeReader') {
    throw 'Unexpected CodeReader method.'
}
$reader = [Activator]::CreateInstance($detect.DeclaringType, $true)
$reader.BatchPath = $frames + '\'
$reader.FileNameBarcode = $output
$reader.ActivateFilter = $filters
$detect.Invoke($reader, $null)
