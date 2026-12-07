$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapFrame,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-WindowsOperation($Operation, [type]$ResultType) {
    $task = $asTask.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    return $task.GetAwaiter().GetResult()
}

function Read-TiffOcr([string]$Path) {
    $file = Wait-WindowsOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
    $stream = Wait-WindowsOperation ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    try {
        $decoder = Wait-WindowsOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $pages = @(for ($index = 0; $index -lt $decoder.FrameCount; $index++) {
            $frame = Wait-WindowsOperation ($decoder.GetFrameAsync([uint32]$index)) ([Windows.Graphics.Imaging.BitmapFrame])
            $bitmap = Wait-WindowsOperation ($frame.GetSoftwareBitmapAsync(
                [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,
                [Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore)) ([Windows.Graphics.Imaging.SoftwareBitmap])
            try {
                $result = Wait-WindowsOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
                $words = @(foreach ($line in $result.Lines) {
                    foreach ($word in $line.Words) {
                        $bounds = $word.BoundingRect
                        @{text=$word.Text; box=@($bounds.X, $bounds.Y, $bounds.Right, $bounds.Bottom)}
                    }
                })
                @{frame=$index; width=$bitmap.PixelWidth; height=$bitmap.PixelHeight; text=$result.Text; words=$words}
            } finally {
                $bitmap.Dispose()
            }
        })
        return @{pages=$pages}
    } finally {
        $stream.Dispose()
    }
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { throw 'No Windows OCR language is available for the current user.' }

$paths = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
$results = @(foreach ($path in $paths) {
    try {
        Read-TiffOcr $path
    } catch {
        # A partial TIFF read can conceal a second candidate on a later page.
        @{pages=@()}
    }
})
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::WriteLine((ConvertTo-Json -InputObject $results -Depth 7 -Compress))
