$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root '.local/input/4s core/Core/DataValidation.exe'
$expected = 'bd73afb20d1fe70a393d52774628fcaab8bef8ec22ecd96760bf2c05dbca11c0'
if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ine $expected) {
    throw 'The DataValidation.exe build does not match the indexed reference.'
}

Add-Type -AssemblyName System.Drawing
$assembly = [Reflection.Assembly]::ReflectionOnlyLoadFrom($target)
$readers = @{
    form = [Resources.ResourceReader]::new($assembly.GetManifestResourceStream('ForService.frmMainDV.resources'))
    shared = [Resources.ResourceReader]::new($assembly.GetManifestResourceStream('ForService.Resources.resources'))
}
$icons = @{
    'rotate-left' = @('shared', 'Rotate270')
    'rotate-half' = @('shared', 'Rotate180')
    'rotate-right' = @('shared', 'Rotate90')
    'first-document' = @('shared', 'navigate_left2')
    'previous-document' = @('shared', 'navigate_left')
    'next-document' = @('shared', 'navigate_right')
    'last-document' = @('shared', 'navigate_right2')
    'first-needing-correction' = @('shared', 'document_into')
    'last-edited' = @('shared', 'document_edit')
    'previous-scan' = @('shared', 'Actions-go-previous-view-icon')
    'next-scan' = @('shared', 'Actions-go-next-view-icon')
    'previous-page' = @('shared', 'Book_Prev_32')
    'next-page' = @('shared', 'Book_Next_32')
    'first-frame' = @('shared', 'FirstRecCurrentDoc')
    'last-frame' = @('shared', 'LastRecCurrentDoc')
    'fit-width' = @('shared', 'W')
    'fit-height' = @('shared', 'H')
    'zoom-in' = @('form', 'ToolStripButtonZoomIN.Image')
    'zoom-out' = @('form', 'ToolStripButtonZoomOUT.Image')
    'split' = @('shared', 'documents_new')
    'merge' = @('shared', 'documents')
    'delete' = @('form', 'ToolStripButtonDelete.Image')
    'organize' = @('shared', 'paginazione')
    'note' = @('shared', 'post_it_note')
    'highlight' = @('shared', 'HighlightRectangle')
    'erase-highlight' = @('shared', 'Eraser_icon')
}
$png = [byte[]](137, 80, 78, 71, 13, 10, 26, 10)
$path = Join-Path $root '.local/runtime/classic-review-icons'
New-Item -ItemType Directory -Path $path -Force | Out-Null
try {
    foreach ($icon in $icons.GetEnumerator()) {
        $source, $key = $icon.Value
        $type = $null
        $data = $null
        $readers[$source].GetResourceData($key, [ref]$type, [ref]$data)
        $offset = -1
        for ($index = 0; $index -le $data.Length - $png.Length; $index++) {
            if ($data[$index] -eq $png[0] -and
                -not (Compare-Object $png $data[$index..($index + $png.Length - 1)] -SyncWindow 0)) {
                $offset = $index
                break
            }
        }
        if ($offset -lt 0) { throw "Embedded PNG missing for $key." }
        $stream = [IO.MemoryStream]::new($data, $offset, $data.Length - $offset, $false)
        try {
            $image = [Drawing.Image]::FromStream($stream)
            try {
                $image.Save((Join-Path $path ($icon.Key + '.png')), [Drawing.Imaging.ImageFormat]::Png)
            } finally { $image.Dispose() }
        } finally { $stream.Dispose() }
    }
} finally {
    foreach ($reader in $readers.Values) { $reader.Dispose() }
}
Write-Output "Exported $($icons.Count) indexed toolbar images under .local/runtime/classic-review-icons."
