# Read-only projection of the marked fixture's published Jet data. No acquire/edit path.
# Loaded by Invoke-LegacyBatch.ps1; its connection/transaction and read helpers are reused.
function Convert-MonitorFields($Rows, $Definitions) {
    $serial = @{}
    for ($index=0; $index -lt $Definitions.Count; $index++) { $serial[[int]$Definitions[$index].IDField] = $index }
    foreach ($row in ($Rows | Sort-Object @{Expression={
        if ($serial.ContainsKey([int]$_.IDField)) { $serial[[int]$_.IDField] } else { [int]::MaxValue }
    }},IDField)) {
        $definition = @($Definitions | Where-Object IDField -eq $row.IDField) | Select-Object -First 1
        @{
            id=[int]$row.IDField; name=[string]$row.FieldName
            label=$(if ($definition.Label -isnot [DBNull] -and $definition.Label) { [string]$definition.Label } else { [string]$row.FieldName })
            value=$(if ($row.FieldValue -is [DBNull]) { $null } else { [string]$row.FieldValue })
            status=$(if ($row.Status -is [DBNull]) { $null } else { [int]$row.Status })
            batch_field=[bool]($row.IDDoc -eq 0 -and $row.RecNum -eq 0)
            field_type=[string]$definition.CharType; picture=[string]$definition.Picture
            options=$(if ($definition.CharType -ceq 'L') { @(([string]$definition.List).Split('~')) } else { @() })
            ocr_value=$(if ($row.OCRValue -is [DBNull]) { $null } else { [string]$row.OCRValue })
            ocr_status=$(if ($row.OCRStatus -is [DBNull]) { $null } else { [int]$row.OCRStatus })
        }
    }
}

function Read-MonitorBatch([string]$BatchId) {
    # Normal SQL reads: specifically no UPDLOCK/HOLDLOCK, UPDATE, history or export calls.
    $batches = @(Read-Rows (New-Command @'
SELECT IDBatch,Name,Status,Path,IDApplication,Note,NDoc,NPag,NImg,
       LockUser,LockStation,sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) AS snapshot_version
FROM dbo.Batches WHERE IDBatch=@id
'@ @{id=$BatchId}))
    if ($batches.Count -ne 1) { throw [ArgumentException]::new('The selected batch was not found. Refresh Monitor.') }
    $batch = $batches[0]
    $source = $BatchId -eq '1001' -and $batch.IDApplication -eq 2
    if (-not $source -and ($batch.Note -notin $marker,$importMarker,$ocrImportMarker -or
                          $batch.IDApplication -notin 2,([int]$BatchId))) {
        throw [ArgumentException]::new('The explorer supports source 1001 and app-created isolated fixture batches only.')
    }
    $directory = if ($source) { $sourceDir } else { Join-Path $copies $BatchId }
    if ([string]$batch.Path.TrimEnd('\') -cne $directory) {
        throw [ArgumentException]::new('The batch does not point to its expected isolated fixture folder.')
    }
    if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
        throw [ArgumentException]::new('The published batch folder is missing on this machine.')
    }
    Assert-LocalItem $directory
    $published = Join-Path $directory 'Data.mdb'
    if (-not (Test-Path -LiteralPath $published -PathType Leaf)) {
        throw [ArgumentException]::new('The published Data.mdb is missing on this machine.')
    }
    Assert-LocalItem $published
    $definitions = @(Read-Rows (New-Command @'
SELECT IDField,Name,Label,CharType,Picture,[List],BatchField,DocField,Serial
FROM dbo.Fields WHERE IDApplication=@app ORDER BY Serial,IDField
'@ @{app=[int]$batch.IDApplication}))
    $rows = @(Read-Documents $published)
    $orders = Read-PageOrders $published
    $scanPaths = @{}
    foreach ($row in $rows) {
        if ($row.RecNum -le 0 -or -not $row.ImageName -or $row.ImageName -is [DBNull]) { continue }
        $name = [string]$row.ImageName
        if ($name -cne [IO.Path]::GetFileName($name) -or $name -match '[:/\\]' -or
            [IO.Path]::GetExtension($name) -notin '.tif','.tiff') {
            throw [ArgumentException]::new('A saved scan name is outside the supported local TIFF mapping.')
        }
        $path = Join-Path $directory $name
        # A missing TIFF is reported by the preview, without hiding fields or other pages.
        if (Test-Path -LiteralPath $path) { Assert-LocalItem $path }
        $key = [string]$row.RecNum
        if ($scanPaths.ContainsKey($key) -and $scanPaths[$key] -cne $path) {
            throw [ArgumentException]::new('A stored scan ID maps to more than one TIFF.')
        }
        # Split field rows copy an existing ImageName into a new RecNum. They do not
        # create a new source TIFF or a new key in the saved OCR sidecars.
        if ($scanPaths.Values -ccontains $path) { continue }
        $scanPaths[$key] = $path
    }
    $groups = if ($orders[0]) { @($orders[0].Split(';')) } else { @() }
    $ids = if ($groups.Count) { @($groups | ForEach-Object { [int]($_ -split '=',2)[0] }) }
           else { @($rows | Where-Object IDDoc -gt 0 | ForEach-Object { [int]$_.IDDoc } | Sort-Object -Unique) }
    $documents = @(for ($index=0; $index -lt $ids.Count; $index++) {
        $documentId = $ids[$index]
        $documentRows = @($rows | Where-Object IDDoc -eq $documentId)
        $values = @($documentRows | Where-Object IDField -ne 0)
        $items = @(Convert-MonitorFields $values $definitions)
        $scanIds = @($documentRows | Where-Object { $scanPaths.ContainsKey([string]$_.RecNum) } |
                     ForEach-Object { [int]$_.RecNum } | Select-Object -Unique)
        $group = $null
        $pages = $null
        if ($groups.Count) {
            $group = @(($groups[$index] -split '=',2)[1].Split(','))
            $pages = @(foreach ($key in $group) {
                if ($key -notmatch '^([1-9][0-9]*):([0-9]+)$' -or -not $scanPaths.ContainsKey($Matches[1])) {
                    throw [ArgumentException]::new('The saved page grouping references an unavailable scan ID.')
                }
                @{image=$scanPaths[$Matches[1]]; frame=[int]$Matches[2]}
            })
            $images = @($pages.image | Select-Object -Unique)
        } else {
            $images = @($scanIds | ForEach-Object { $scanPaths[[string]$_] })
        }
        @{position=($index+1); document=$documentId; fields=$items; images=$images
          image=$(if ($images.Count) { $images[0] } else { $null }); pages=$pages
          page_group=$group; page_order=$(if (-not $groups.Count) { $orders[$documentId] } else { $null })
          scan_ids=$scanIds}
    })
    $ocr = @{}
    foreach ($entry in @{ocr_rerun='ocr-rerun.json'; ocr_import='ocr-import-scans.json'}.GetEnumerator()) {
        $path = Join-Path $directory $entry.Value
        $ocr[$entry.Key] = if (Test-Path -LiteralPath $path -PathType Leaf) {
            Assert-LocalItem $path
            [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
        } else { '' }
    }
    $version = (New-Command 'SELECT sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) FROM dbo.Batches WHERE IDBatch=@id' @{id=$BatchId})
    try {
        if ([string]$version.ExecuteScalar() -cne [string]$batch.snapshot_version) {
            throw [ArgumentException]::new('The published batch changed while loading. Refresh its snapshot.')
        }
    } finally { $version.Dispose() }
    return @{batch=@{id=$BatchId; name=[string]$batch.Name; sql_state=[string]$batch.Status
                     locked=[bool]($batch.LockUser -or $batch.LockStation); published=$true
                     declared_documents=[int]$batch.NDoc; row_version=[string]$batch.snapshot_version}
             documents=$documents; scan_paths=$scanPaths
             batch_fields=@(Convert-MonitorFields @($rows | Where-Object { $_.IDDoc -eq 0 -and $_.IDField -ne 0 }) $definitions)
             ocr_rerun=$ocr.ocr_rerun; ocr_import=$ocr.ocr_import}
}
