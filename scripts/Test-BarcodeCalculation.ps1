[CmdletBinding()]
param([switch]$Assignment)
$ErrorActionPreference='Stop'
if ([Environment]::Is64BitProcess) { throw 'Use 32-bit Windows PowerShell.' }
Add-Type -AssemblyName System.Windows.Forms
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root '.local/runtime/document-test-original/DataValidation.exe'
$hash = 'bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0'
$mvid = [Guid]'d74808a9-03f2-4e3f-b101-c198aff91fa6'
if ((Get-FileHash -LiteralPath $exe).Hash -ne $hash) { throw 'Unexpected DataValidation build.' }
Write-Verbose 'Hash checked; loading assembly.'
$assembly = [Reflection.Assembly]::LoadFrom($exe)
if ($assembly.ManifestModule.ModuleVersionId -ne $mvid) { throw 'Unexpected DataValidation MVID.' }
$method = $assembly.ManifestModule.ResolveMethod(0x06000287)
if ($method.Name -cne 'ElaboraScript' -or $method.DeclaringType.FullName -cne 'ForService.frmMainDV') {
    throw 'Unexpected script method.'
}


$type=$assembly.GetType('ForService.frmMainDV')
$flags=[Reflection.BindingFlags]'Instance,Public,NonPublic'
Write-Verbose 'Constructing undisplayed form.'
$form=[Activator]::CreateInstance($type)
$panel=[Windows.Forms.Panel]::new()
$source=[Windows.Forms.TextBox]::new(); $source.Name='BARCODECOMPLETO'
$target=[Windows.Forms.TextBox]::new(); $target.Name='BARCODE'; $target.Text='unchanged'
$panel.Controls.Add($source); $panel.Controls.Add($target)
$type.GetField('PannelloDataEntry',$flags).SetValue($form,$panel)
Write-Verbose 'Controls ready; resolving calculator.'
$calculate=$assembly.ManifestModule.ResolveMethod(0x060002f9)
if ($calculate.Name -cne 'ValoreCalcolato' -or $calculate.DeclaringType -ne $type) { throw 'Unexpected calculator method.' }
try {
 foreach ($value in '00123456789012345679','123456789012') {
  Write-Verbose ('Calculating length and MID for ' + $value.Length + ' characters.')
  $source.Text=$value
  $mid=$calculate.Invoke($form,@('MID(BARCODECOMPLETO,3,17)'))
  $len=$calculate.Invoke($form,@('LEN(BARCODECOMPLETO)'))
  $expectedMid=if ($value.Length -eq 20) { '23456789012345679' } else { '' }
  if ($mid -cne $expectedMid -or $len -cne [string]$value.Length) { throw 'Compiled calculator did not match.' }
  $assigned=$null
  if ($Assignment) {
    # Optional control-only interpreter probe. Use an external timeout: some
    # undisplayed-form runs stall; this is not a native application test.
    $arguments=[object[]]@('IF(LEN(BARCODECOMPLETO)=20;BARCODE=MID(BARCODECOMPLETO,3,17);BARCODE=BARCODECOMPLETO)','')
    $null=$method.Invoke($form,$arguments)
    $expected=if ($value.Length -eq 20) { '23456789012345679' } else { '123456789012' }
    if ($target.Text -cne $expected -or $arguments[1]) { throw 'Compiled assignment did not match.' }
    $assigned=$target.Text
  }
  @{sha256=$hash; mvid=[string]$mvid; calculator='0x060002f9'; assignment_probed=[bool]$Assignment;
    value=$value; mid=$mid; length=$len; assigned=$assigned;
    scope='WinForms controls only, no SQL or Jet connection'} | ConvertTo-Json -Compress
 }
} finally { $panel.Dispose(); $form.Dispose() }
