function Get-ScanRotationTable($Jet) {
    return @($Jet.GetSchema('Tables').Rows | Where-Object TABLE_NAME -eq 'StandaloneScanRotation').Count -gt 0
}

function Read-ScanRotations($Path) {
    $jet = Open-Jet $Path $false
    try {
        if (Get-ScanRotationTable $jet) {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT ScanId,FrameIndex,QuarterTurns FROM [StandaloneScanRotation]'
            Read-Rows $cmd
        }
    } finally { $jet.Dispose() }
}

function Get-DocumentRotations($Rotations, $ScanPaths, $Images, $Group) {
    $result = @{}
    foreach ($rotation in $Rotations) {
        $path = $ScanPaths[[string]$rotation.ScanId]
        $frame = [int]$rotation.FrameIndex
        $key = '{0}:{1}' -f $rotation.ScanId,$frame
        if (-not $path -or $path -cnotin $Images -or ($Group -and $key -cnotin $Group)) { continue }
        if ($frame -lt 0 -or $rotation.QuarterTurns -notin 1,2,3) {
            throw [ArgumentException]::new('A saved scan rotation is invalid.')
        }
        $result[('{0}:{1}' -f [IO.Path]::GetFileName($path),$frame)] = [int]$rotation.QuarterTurns
    }
    return $result
}

function Write-ScanRotation($Path, [int]$ScanId, [int]$Frame, [int]$Turns, [int]$Previous) {
    $jet = Open-Jet $Path $true
    try {
        $cmd = $jet.CreateCommand()
        try {
            if (-not (Get-ScanRotationTable $jet)) {
                $cmd.CommandText = 'CREATE TABLE [StandaloneScanRotation] (ScanId LONG, FrameIndex LONG, QuarterTurns LONG NOT NULL, PRIMARY KEY (ScanId, FrameIndex))'
                $null = $cmd.ExecuteNonQuery()
            }
            $cmd.CommandText = if (-not $Turns) { 'DELETE FROM [StandaloneScanRotation] WHERE ScanId=? AND FrameIndex=?' }
                elseif ($Previous) { 'UPDATE [StandaloneScanRotation] SET QuarterTurns=? WHERE ScanId=? AND FrameIndex=?' }
                else { 'INSERT INTO [StandaloneScanRotation] (QuarterTurns,ScanId,FrameIndex) VALUES (?,?,?)' }
            if ($Turns) { $null = $cmd.Parameters.AddWithValue('turns',$Turns) }
            $null = $cmd.Parameters.AddWithValue('scan',$ScanId)
            $null = $cmd.Parameters.AddWithValue('frame',$Frame)
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not persist exactly one scan rotation.' }
        } finally { $cmd.Dispose() }
    } finally { $jet.Dispose() }
}
