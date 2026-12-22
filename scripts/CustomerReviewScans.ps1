function Write-CustomerReviewScans([string]$Directory, [switch]$Barcode) {
    Add-Type -AssemblyName System.Drawing
    $samples = @(
        @{file='reference.tif'; lines=@(
            'Reference 1234                  Box BOX-09',
            'Received 29/02/2024        Delivery receipt',
            'Full barcode RC-00123456789',
            'Lookup barcode 00123456789',
            'Customer 000042  /  Example Trading',
            'Contact Sample Contact  /  Tax ID TEST-0001',
            '10 Sample Street  /  Example City EX 00100',
            'Internal customer ID FIX-0001'
        )},
        @{file='reference-2.tif'; lines=@(
            'Reference 5678',
            'Received 01/03/2024        Letter',
            'Full barcode RC-00987654321',
            'Customer 000043  /  Sample Supplies'
        )}
    )
    if ($Barcode) {
        $samples = @(
            @{file='reference.tif'; lines=@('Reference 1234', 'Complete barcode 00123456789012345679',
                'Expected derived barcode 23456789012345679', 'Confirm the complete barcode, then review the derived value.')},
            @{file='reference-2.tif'; lines=@('Reference 5678', 'Complete barcode 000000123456',
                'Expected derived barcode 000000123456', 'A 12-digit complete barcode is copied without trimming.')}
        )
    }
    $title = [Drawing.Font]::new('Segoe UI',26,[Drawing.FontStyle]::Bold)
    $text = [Drawing.Font]::new('Segoe UI',18)
    try {
        foreach ($sample in $samples) {
            $bitmap = [Drawing.Bitmap]::new(840,540)
            try {
                $graphics = [Drawing.Graphics]::FromImage($bitmap)
                try {
                    $graphics.Clear([Drawing.Color]::White)
                    $heading = if ($Barcode) { 'Barcode review' } else { 'Customer correspondence' }
                    $graphics.DrawString($heading,$title,[Drawing.Brushes]::Black,35,26)
                    $graphics.DrawString('Synthetic fixture',$text,[Drawing.Brushes]::DimGray,35,77)
                    $y = 133
                    foreach ($line in $sample.lines) {
                        $graphics.DrawString($line,$text,[Drawing.Brushes]::Black,35,$y)
                        $y += 44
                    }
                } finally { $graphics.Dispose() }
                $bitmap.Save((Join-Path $Directory $sample.file),[Drawing.Imaging.ImageFormat]::Tiff)
            } finally { $bitmap.Dispose() }
        }
    } finally { $title.Dispose(); $text.Dispose() }
}
