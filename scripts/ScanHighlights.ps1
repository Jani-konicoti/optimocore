# One rectangular highlight per TIFF frame, in unrotated source pixel edges.
function Test-ScanHighlightTable($Jet) {
    return @($Jet.GetSchema('Tables').Rows | Where-Object TABLE_NAME -eq 'StandaloneScanHighlight').Count -gt 0
}

function Read-ScanHighlights($Path) {
    $jet = Open-Jet $Path $false
    try {
        if (Test-ScanHighlightTable $jet) {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT ScanId,FrameIndex,BoxLeft,BoxTop,BoxRight,BoxBottom FROM [StandaloneScanHighlight]'
            Read-Rows $cmd
        }
    } finally { $jet.Dispose() }
}

function Get-DocumentScanHighlights($Highlights, $ScanPaths, $Images, $Group) {
    $result = @{}
    foreach ($row in $Highlights) {
        $path = $ScanPaths[[string]$row.ScanId]
        $frame = [int]$row.FrameIndex
        $key = '{0}:{1}' -f $row.ScanId,$frame
        if (-not $path -or $path -cnotin $Images -or ($Group -and $key -cnotin $Group)) { continue }
        $result[('{0}:{1}' -f [IO.Path]::GetFileName($path),$frame)] =
            [int[]]@($row.BoxLeft, $row.BoxTop, $row.BoxRight, $row.BoxBottom)
    }
    return $result
}

function Write-ScanHighlight($Path, [int]$ScanId, [int]$Frame, $Box, $Previous) {
    $jet = Open-Jet $Path $true
    try {
        $cmd = $jet.CreateCommand()
        try {
            if (-not (Test-ScanHighlightTable $jet)) {
                $cmd.CommandText = 'CREATE TABLE [StandaloneScanHighlight] (ScanId LONG, FrameIndex LONG, BoxLeft LONG NOT NULL, BoxTop LONG NOT NULL, BoxRight LONG NOT NULL, BoxBottom LONG NOT NULL, PRIMARY KEY (ScanId, FrameIndex))'
                $null = $cmd.ExecuteNonQuery()
            }
            $cmd.CommandText = if (-not $Box) { 'DELETE FROM [StandaloneScanHighlight] WHERE ScanId=? AND FrameIndex=?' }
                elseif ($Previous) { 'UPDATE [StandaloneScanHighlight] SET BoxLeft=?,BoxTop=?,BoxRight=?,BoxBottom=? WHERE ScanId=? AND FrameIndex=?' }
                else { 'INSERT INTO [StandaloneScanHighlight] (BoxLeft,BoxTop,BoxRight,BoxBottom,ScanId,FrameIndex) VALUES (?,?,?,?,?,?)' }
            foreach ($edge in $Box) { $null = $cmd.Parameters.AddWithValue('edge',[int]$edge) }
            $null = $cmd.Parameters.AddWithValue('scan',$ScanId)
            $null = $cmd.Parameters.AddWithValue('frame',$Frame)
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not persist exactly one scan highlight.' }
        } finally { $cmd.Dispose() }
    } finally { $jet.Dispose() }
}
