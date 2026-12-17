# Run in 32-bit Windows PowerShell with -STA against the marked local fixture.
param([switch]$SkipChooser)

$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4 -or [Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') {
    throw 'Run this probe in 32-bit Windows PowerShell with -STA.'
}
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$root = Split-Path -Parent $PSScriptRoot
$original = Join-Path $root '.local/input/4s core/Core/DataValidation.exe'
$expectedHash = 'bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0'
function Read-ProbeHash([string]$Path) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($algorithm.ComputeHash([IO.File]::ReadAllBytes($Path))).Replace('-', '') }
    finally { $algorithm.Dispose() }
}
if ((Read-ProbeHash $original) -ne $expectedHash) {
    throw 'Unexpected DataValidation.exe hash.'
}
$probePath = Join-Path $root ('.local/evidence/customer-lookup-runtime-' + [Guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $probePath
$probeExe = Join-Path $probePath 'DataValidation.exe'
[IO.File]::WriteAllBytes($probeExe, [IO.File]::ReadAllBytes($original))
foreach ($dependency in (Get-ChildItem -LiteralPath (Split-Path -Parent $original) -File -Filter '*.dll')) {
    [IO.File]::WriteAllBytes((Join-Path $probePath $dependency.Name), [IO.File]::ReadAllBytes($dependency.FullName))
}
$fallbackHashes = @{
    'FourService.DataEntryComboBox.dll' = 'd392a2143934cbb3b308a754c7b20d3e343df5a524fbe5ecb7b9c7cd87cb4ee3'
    'FourService.Script.dll' = '39044f37b74457e2b571863de8e170f9a0437c36f6d1f8a6d2a586b0acbab92d'
    'FourService.Script.Engine.dll' = '334710a12d471688ef59e00684151e833f31522d3fd529fb2b971e2ea4321ed9'
    'FourServiceLibraries.dll' = 'b32ca81e620fa04df81e356b56a64c6b7c1ee649bcdf952cccd0a833ca52aecb'
}
foreach ($name in $fallbackHashes.Keys) {
    $dependencyCopy = Join-Path $probePath $name
    if (Test-Path -LiteralPath $dependencyCopy) { continue }
    $dependencySource = Join-Path (Join-Path $root '.local/runtime/document-test-original') $name
    if ((Read-ProbeHash $dependencySource) -ne $fallbackHashes[$name]) {
        throw "Unexpected hash for $name."
    }
    [IO.File]::Copy($dependencySource, $dependencyCopy)
}
if ((Read-ProbeHash $probeExe) -ne $expectedHash) { throw 'Copy hash mismatch.' }
$assembly = [Reflection.Assembly]::LoadFrom($probeExe)
if ($assembly.ManifestModule.ModuleVersionId -ne [Guid]'d74808a9-03f2-4e3f-b101-c198aff91fa6') {
    throw 'Unexpected DataValidation.exe MVID.'
}
$lookupMethod = $assembly.ManifestModule.ResolveMethod(0x0600027e)
$verifyMethod = $assembly.ManifestModule.ResolveMethod(0x06000282)
$formType = $lookupMethod.DeclaringType
if ($formType.FullName -ne 'ForService.frmMainDV' -or $lookupMethod.Name -ne 'CercaValoreSuDB' -or
    $verifyMethod.Name -ne 'VerificaValoreCampoCorrente' -or $verifyMethod.DeclaringType -ne $formType) {
    throw 'Unexpected compiled lookup methods.'
}
$form = [Runtime.Serialization.FormatterServices]::GetUninitializedObject($formType)
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
try {
    $connectionString = $connection.ConnectionString
    if ($connectionString.Contains('~')) { throw 'Fixture connection contains the lookup rule delimiter.' }
    $connection.Open()
    $marker = $connection.CreateCommand()
    try {
        $marker.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
        if ($marker.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    } finally { $marker.Dispose() }
} finally { $connection.Dispose() }

$rulePrefix = ('SQLSERVER', $connectionString, 'dbo.ReaStandaloneCustomerLookup', 'LookupBarcode') -join '~'
$cases = @(
    @{ mode='EXACT'; barcode='00123456789'; rows=1 },
    @{ mode='EXACT'; barcode='99999999999'; rows=0 },
    @{ mode='LIKE'; barcode='00555000'; rows=2 },
    @{ mode='LIKENOLIST'; barcode='00555000'; rows=1 },
    @{ mode='LIKENOLIST'; barcode='99999999'; rows=0 },
    @{ mode='='; barcode='00123456789'; rows=$null },
    @{ mode='ALWAYSSHOWGRID'; barcode='00123456789'; rows=$null }
)
foreach ($case in $cases) {
    $arguments = [object[]]@(($rulePrefix + '~' + $case.mode), $case.barcode, '')
    try {
        $found = $lookupMethod.Invoke($form, $arguments)
    } catch {
        $failure = $_.Exception.GetBaseException()
        if ($null -eq $case.rows -and $failure.Message -eq 'ExecuteReader: CommandText property has not been initialized') {
            Write-Output ($case.mode + ' rejected as a SQLSERVER lookup mode.')
            continue
        }
        throw ('Compiled lookup failed in mode ' + $case.mode + ' with ' + $failure.GetType().Name)
    }
    try {
        if ($null -eq $case.rows -or $null -eq $found -or $found.Tables.Count -ne 1 -or
            $arguments[2] -or $found.Tables[0].Rows.Count -ne $case.rows) {
            throw ('Unexpected lookup result for ' + $case.mode + ' and synthetic barcode ' + $case.barcode)
        }
        Write-Output ($case.mode + ' returned ' + $case.rows + ' row(s) for ' + $case.barcode + '.')
    } finally { if ($null -ne $found) { $found.Dispose() } }
}

Add-Type -AssemblyName System.Windows.Forms
$binding = [Reflection.BindingFlags]'Instance, Public, NonPublic'
function Set-ProbeField($name, $value) {
    $formType.GetField($name, $binding).SetValue($form, $value)
}
$definitions = [Data.DataSet]::new()
$fields = $definitions.Tables.Add('Fields')
foreach ($name in @('Name','CharType','OnCheck','PreProc','PostProc','Source','Picture','FixedLength')) {
    $null = $fields.Columns.Add($name, [string])
}
foreach ($name in @('FRequired','DocField','FUniqueValue','FWarningIfDifferent')) {
    $null = $fields.Columns.Add($name, [bool])
}
$null = $fields.Rows.Add('LOOKUP_BARCODE','A',($rulePrefix + '~EXACT'),'','CUSTOMER_NAME=GETTABLE(0,"CustomerName")',
                         '','','',$false,$true,$false,$false)
$results = [Data.DataSet]::new()
$previous = $results.Tables.Add('Risultato')
$null = $previous.Columns.Add('CustomerName', [string])
$null = $previous.Rows.Add('Previously loaded row')
Set-ProbeField 'dsCampi' $definitions
Set-ProbeField 'dsTabelleApoggioRUNSQL' ([Data.DataSet]::new())
Set-ProbeField 'dsTabelleApoggio' ([Data.DataSet]::new())
Set-ProbeField 'dsRisultatiRicerche' $results
Set-ProbeField 'sParametriAggiuntivi' ''
$userType = $formType.GetField('UtenteCorrente', $binding).FieldType
Set-ProbeField 'UtenteCorrente' ([Runtime.Serialization.FormatterServices]::GetUninitializedObject($userType))
Set-ProbeField 'sDirTmpHVDM' ($probePath + '\')
Set-ProbeField 'PercorsoBatch' ($probePath + '\')
Set-ProbeField 'NomeImmagineCorrente' 'synthetic.tif'
Set-ProbeField 'IDDBSQLBatch' '0'
$panel = [Windows.Forms.Panel]::new()
$barcode = [Windows.Forms.TextBox]::new()
$barcode.Name = 'LOOKUP_BARCODE'
$barcode.Text = '99999999999'
$customer = [Windows.Forms.TextBox]::new()
$customer.Name = 'CUSTOMER_NAME'
$customer.Text = 'Previously filled name'
$panel.Controls.Add($barcode)
$panel.Controls.Add($customer)
Set-ProbeField 'PannelloDataEntry' $panel
$timer = [Windows.Forms.Timer]::new()
try {
    $arguments = [object[]]@($barcode, '')
    $confirmed = $verifyMethod.Invoke($form, $arguments)
    if ($confirmed -or $arguments[1] -ne 'Valore non trovato in tabella' -or
        $results.Tables.Count -ne 0 -or $customer.Text -ne 'Previously filled name') {
        throw 'Unexpected no-match verifier state.'
    }
    Write-Output 'No match was rejected, the previous result table cleared, and the mapped control retained its value.'
    if ($SkipChooser) { return }

    # Use the app parameter with an EXACT rule and cancel the one-row dialog.
    $fields.Rows[0]['PostProc'] = ''
    $barcode.Text = '00123456789'
    Set-ProbeField 'sParametriAggiuntivi' 'ALWAYSSHOWGRID'
    $observed = [Collections.Generic.List[string]]::new()
    $timer.Interval = 200
    $timer.add_Tick({
        foreach ($window in @([Windows.Forms.Application]::OpenForms)) {
            if ($window.GetType().FullName -eq 'ForService.frmScegliRisultato' -and $window.Visible) {
                $observed.Add($window.Text)
                $timer.Stop()
                $window.DialogResult = [Windows.Forms.DialogResult]::Cancel
                $window.Close()
                break
            }
        }
    })
    $timer.Start()
    $confirmed = $verifyMethod.Invoke($form, [object[]]@($barcode, ''))
    if ($confirmed -or $observed.Count -ne 1 -or $observed[0] -ne 'Trovati 1 records') {
        throw 'Expected a canceled one-result chooser.'
    }
    Write-Output 'ALWAYSSHOWGRID displayed the one-result chooser, which the probe canceled.'
} catch {
    [IO.File]::WriteAllText((Join-Path $probePath 'verifier-error.txt'), $_.Exception.ToString())
    throw ('Compiled verifier probe failed: ' + $_.Exception.GetBaseException().GetType().Name)
} finally {
    $timer.Dispose()
    $panel.Dispose()
    $results.Dispose()
    $definitions.Dispose()
}
