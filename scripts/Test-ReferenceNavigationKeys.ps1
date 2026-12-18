# Run in 32-bit Windows PowerShell with -STA against the isolated original runtime.
$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4 -or [Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') {
    throw 'Run this probe in 32-bit Windows PowerShell with -STA.'
}

Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root '.local/runtime/document-test-original/DataValidation.exe'
$sha = [Security.Cryptography.SHA256]::Create()
try { $hash = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($exe))).Replace('-','') }
finally { $sha.Dispose() }
if ($hash -ne 'bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0') {
    throw 'Unexpected DataValidation executable hash.'
}

$assembly = [Reflection.Assembly]::LoadFrom($exe)
if ($assembly.ManifestModule.ModuleVersionId -ne [Guid]'d74808a9-03f2-4e3f-b101-c198aff91fa6') {
    throw 'Unexpected DataValidation MVID.'
}
$method = $assembly.ManifestModule.ResolveMethod(0x060002b1)
if ($method.Name -ne 'InitkeysDictionary' -or $method.DeclaringType.FullName -ne 'ForService.frmMainDV') {
    throw 'Unexpected compiled key-map initializer.'
}

$expected = [ordered]@{
    GOTOFIRSTRECORDCURRENTDOC = 11117
    GOTOLASTRECORDCURRENTDOC = 11118
    PRIMAIMMAGINE = 116
    ULTIMAIMMAGINE = 119
}
$form = [Activator]::CreateInstance($method.DeclaringType)
try {
    $null = $method.Invoke($form, @())
    $binding = [Reflection.BindingFlags]'Instance, Public, NonPublic'
    $keys = $method.DeclaringType.GetField('CustomKeys', $binding).GetValue($form)
    foreach ($action in $expected.Keys) {
        if (-not $keys.ContainsKey($action) -or $keys[$action] -ne $expected[$action]) {
            throw "Unexpected default binding for $action."
        }
        Write-Output ('{0}={1}' -f $action,$keys[$action])
    }
} finally { $form.Dispose() }
