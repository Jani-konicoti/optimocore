function Test-ScanNoteTable($Jet) {
    return @($Jet.GetSchema('Tables').Rows | Where-Object TABLE_NAME -eq 'StandaloneScanNote').Count -gt 0
}

function Read-ScanNotes($Path) {
    $jet = Open-Jet $Path $false
    try {
        if (Test-ScanNoteTable $jet) {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT ScanId,FrameIndex,NoteText FROM [StandaloneScanNote]'
            Read-Rows $cmd
        }
    } finally { $jet.Dispose() }
}

function Get-DocumentScanNotes($Notes, $ScanPaths, $Images, $Group) {
    $result = @{}
    foreach ($note in $Notes) {
        $path = $ScanPaths[[string]$note.ScanId]
        $frame = [int]$note.FrameIndex
        $key = '{0}:{1}' -f $note.ScanId,$frame
        if (-not $path -or $path -cnotin $Images -or ($Group -and $key -cnotin $Group)) { continue }
        $result[('{0}:{1}' -f [IO.Path]::GetFileName($path),$frame)] = [string]$note.NoteText
    }
    return $result
}

function Write-ScanNote($Path, [int]$ScanId, [int]$Frame, [string]$Text, [string]$Previous) {
    $jet = Open-Jet $Path $true
    try {
        $cmd = $jet.CreateCommand()
        try {
            if (-not (Test-ScanNoteTable $jet)) {
                $cmd.CommandText = 'CREATE TABLE [StandaloneScanNote] (ScanId LONG, FrameIndex LONG, NoteText TEXT(255) NOT NULL, PRIMARY KEY (ScanId, FrameIndex))'
                $null = $cmd.ExecuteNonQuery()
            }
            $cmd.CommandText = if ($Previous) {
                'UPDATE [StandaloneScanNote] SET NoteText=? WHERE ScanId=? AND FrameIndex=?'
            } else {
                'INSERT INTO [StandaloneScanNote] (NoteText,ScanId,FrameIndex) VALUES (?,?,?)'
            }
            $null = $cmd.Parameters.AddWithValue('text',$Text)
            $null = $cmd.Parameters.AddWithValue('scan',$ScanId)
            $null = $cmd.Parameters.AddWithValue('frame',$Frame)
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not store the sticky note.' }
        } finally { $cmd.Dispose() }
    } finally { $jet.Dispose() }
}

function Remove-ScanNote($Path, [int]$ScanId, [int]$Frame, [string]$Previous) {
    $jet = Open-Jet $Path $true
    try {
        $cmd = $jet.CreateCommand()
        try {
            $cmd.CommandText = 'DELETE FROM [StandaloneScanNote] WHERE ScanId=? AND FrameIndex=? AND NoteText=?'
            $null = $cmd.Parameters.AddWithValue('scan',$ScanId)
            $null = $cmd.Parameters.AddWithValue('frame',$Frame)
            $null = $cmd.Parameters.AddWithValue('previous',$Previous)
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'The saved sticky note changed. Refresh the batch before editing it.' }
        } finally { $cmd.Dispose() }
    } finally { $jet.Dispose() }
}
