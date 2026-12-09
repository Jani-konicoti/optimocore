# Complete stored-row fingerprint input. Raw output belongs only under ignored .local.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
$connection = New-FixtureSqlConnection -Database CoreReaDvFixture
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
    if ($command.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Unexpected fixture marker.' }
    $command.CommandText = 'SELECT s.name,t.name FROM sys.tables t JOIN sys.schemas s ON t.schema_id=s.schema_id ORDER BY s.name,t.name'
    $reader = $command.ExecuteReader()
    $tables = @()
    try { while ($reader.Read()) { $tables += ,@($reader.GetString(0),$reader.GetString(1)) } }
    finally { $reader.Dispose() }
    $result = [ordered]@{}
    foreach ($table in $tables) {
        $schema = '[' + $table[0].Replace(']',']]') + ']'
        $name = '[' + $table[1].Replace(']',']]') + ']'
        $command.CommandText = "SELECT * FROM $schema.$name FOR JSON PATH,INCLUDE_NULL_VALUES"
        $reader = $command.ExecuteReader()
        $json = [Text.StringBuilder]::new()
        try { while ($reader.Read()) { $null = $json.Append($reader.GetString(0)) } }
        finally { $reader.Dispose() }
        $result[($table -join '.')] = $json.ToString()
    }
    $command.CommandText = 'SELECT TABLE_SCHEMA,TABLE_NAME,COLUMN_NAME,ORDINAL_POSITION,DATA_TYPE,CHARACTER_MAXIMUM_LENGTH,IS_NULLABLE,COLUMN_DEFAULT FROM INFORMATION_SCHEMA.COLUMNS ORDER BY TABLE_SCHEMA,TABLE_NAME,ORDINAL_POSITION FOR JSON PATH,INCLUDE_NULL_VALUES'
    $reader = $command.ExecuteReader()
    $schemaJson = [Text.StringBuilder]::new()
    try { while ($reader.Read()) { $null = $schemaJson.Append($reader.GetString(0)) } }
    finally { $reader.Dispose() }
    $result['$schema'] = $schemaJson.ToString()
    $result | ConvertTo-Json -Compress -Depth 4
} finally { $command.Dispose(); $connection.Dispose() }
