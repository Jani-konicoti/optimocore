param([switch]$Serve)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
. (Join-Path $PSScriptRoot 'FixtureConnection.ps1')
. (Join-Path $PSScriptRoot 'Read-MonitorBatch.ps1')
. (Join-Path $PSScriptRoot 'MonitorStatistics.ps1')
. (Join-Path $PSScriptRoot 'MonitorProduction.ps1')
. (Join-Path $PSScriptRoot 'MonitorProcessingLog.ps1')
. (Join-Path $PSScriptRoot 'ZipIntakeStatus.ps1')
. (Join-Path $PSScriptRoot 'ScanRotations.ps1')
. (Join-Path $PSScriptRoot 'ScanNotes.ps1')
. (Join-Path $PSScriptRoot 'ScanHighlights.ps1')
. (Join-Path $PSScriptRoot 'MonitorPriority.ps1')
. (Join-Path $PSScriptRoot 'MonitorField.ps1')
. (Join-Path $PSScriptRoot 'MonitorUnlock.ps1')
. (Join-Path $PSScriptRoot 'MonitorAssignment.ps1')
. (Join-Path $PSScriptRoot 'ValidationQueue.ps1')
. (Join-Path $PSScriptRoot 'CustomerReviewScans.ps1')

function Read-Rows($Command) {
    $reader = $Command.ExecuteReader()
    try {
        while ($reader.Read()) {
            $row = [ordered]@{}
            for ($i = 0; $i -lt $reader.FieldCount; $i++) { $row[$reader.GetName($i)] = $reader.GetValue($i) }
            $row
        }
    } finally { $reader.Dispose(); $Command.Dispose() }
}

function New-Command($Sql, $Arguments = @{}) {
    $cmd = $connection.CreateCommand()
    $cmd.Transaction = $transaction
    $cmd.CommandText = $Sql
    foreach ($key in $Arguments.Keys) { $null = $cmd.Parameters.AddWithValue("@$key", $Arguments[$key]) }
    $cmd
}

function Open-Jet($Path, [bool]$Writable) {
    $builder = New-Object System.Data.OleDb.OleDbConnectionStringBuilder
    $builder['Provider'] = 'Microsoft.Jet.OLEDB.4.0'
    $builder['Data Source'] = [string]$Path
    if (-not $Writable) { $builder['Mode'] = 'Read' }
    $jet = New-Object System.Data.OleDb.OleDbConnection $builder.ConnectionString
    try { $jet.Open(); $jet } catch { $jet.Dispose(); throw }
}

function Read-Documents($Path) {
    $jet = Open-Jet $Path $false
    try {
        $cmd = $jet.CreateCommand()
        $cmd.CommandText = 'SELECT RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName,OCRValue,OCRStatus FROM [Data] ORDER BY RecNum,IDDoc'
        Read-Rows $cmd
    } finally { $jet.Dispose() }
}

function Get-PageOrderTable($Jet) {
    @($Jet.GetSchema('Tables').Rows | Where-Object TABLE_NAME -eq 'StandalonePageOrder').Count
}

function Get-OcrCorrectionTable($Jet) {
    @($Jet.GetSchema('Tables').Rows | Where-Object TABLE_NAME -eq 'StandaloneOcrCorrection').Count
}

function Ensure-OcrCorrectionMetadata($Jet, $Command) {
    if (-not (Get-OcrCorrectionTable $Jet)) {
        $Command.CommandText = 'CREATE TABLE [StandaloneOcrCorrection] (CorrectionID COUNTER PRIMARY KEY, IDDoc LONG NOT NULL, PreviousReference TEXT(255) NOT NULL, NewReference TEXT(4) NOT NULL, CorrectedBy TEXT(255), CorrectedUtc DATETIME, CorrectionReason TEXT(255))'
        $null = $Command.ExecuteNonQuery()
        return
    }
    $columns = $Jet.GetSchema('Columns').Rows | Where-Object TABLE_NAME -eq 'StandaloneOcrCorrection'
    if ($columns.COLUMN_NAME -notcontains 'CorrectedBy') {
        $Command.CommandText = 'ALTER TABLE [StandaloneOcrCorrection] ADD COLUMN CorrectedBy TEXT(255)'
        $null = $Command.ExecuteNonQuery()
    }
    if ($columns.COLUMN_NAME -notcontains 'CorrectedUtc') {
        $Command.CommandText = 'ALTER TABLE [StandaloneOcrCorrection] ADD COLUMN CorrectedUtc DATETIME'
        $null = $Command.ExecuteNonQuery()
    }
    if ($columns.COLUMN_NAME -notcontains 'CorrectionReason') {
        $Command.CommandText = 'ALTER TABLE [StandaloneOcrCorrection] ADD COLUMN CorrectionReason TEXT(255)'
        $null = $Command.ExecuteNonQuery()
    }
}

function Read-OcrCorrections($Path) {
    $history = @{}
    $jet = Open-Jet $Path $false
    try {
        if (Get-OcrCorrectionTable $jet) {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT * FROM [StandaloneOcrCorrection] ORDER BY CorrectionID'
            foreach ($row in (Read-Rows $cmd)) {
                $doc = [int]$row.IDDoc
                if (-not $history.ContainsKey($doc)) {
                    $history[$doc] = [Collections.Generic.List[object]]::new()
                }
                $when = if ($row.CorrectedUtc -is [DateTime]) {
                    $row.CorrectedUtc.ToString('yyyy-MM-dd HH:mm:ss', [Globalization.CultureInfo]::InvariantCulture)
                } else { '' }
                $history[$doc].Add(@{previous=[string]$row.PreviousReference; current=[string]$row.NewReference;
                    corrected_by=[string]$row.CorrectedBy; corrected_utc=$when; reason=[string]$row.CorrectionReason})
            }
        }
    } finally { $jet.Dispose() }
    return $history
}

function Read-PageOrders($Path) {
    $orders = @{}
    $jet = Open-Jet $Path $false
    try {
        if (Get-PageOrderTable $jet) {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'SELECT IDDoc,OrderSpec FROM [StandalonePageOrder]'
            foreach ($row in (Read-Rows $cmd)) {
                $orders[[int]$row.IDDoc] = if ($row.IDDoc -eq 0) { [string]$row.OrderSpec }
                else { ,@($row.OrderSpec.Split(',') | ForEach-Object { [int]$_ }) }
            }
        }
    } finally { $jet.Dispose() }
    return $orders
}

function Write-PageOrder($Path, [int]$Document, [string]$Order, [bool]$Exists, $Split) {
    $jet = Open-Jet $Path $true
    try {
        $cmd = $jet.CreateCommand()
        if (-not (Get-PageOrderTable $jet)) {
            $cmd.CommandText = 'CREATE TABLE [StandalonePageOrder] (IDDoc LONG PRIMARY KEY, OrderSpec MEMO)'
            $null = $cmd.ExecuteNonQuery()
        }
        $tx = $jet.BeginTransaction()
        $cmd.Transaction = $tx
        try {
            if ($Split) {
                $cmd.CommandText = 'INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName,OCRValue,OCRStatus) SELECT ?,?,IDField,FieldName,FieldValue,1,ImageName,OCRValue,IIF(OCRStatus=3,2,OCRStatus) FROM [Data] WHERE RecNum=? AND IDDoc=? AND IDField<>0'
                $null = $cmd.Parameters.AddWithValue('newRec',[int]$Split.record)
                $null = $cmd.Parameters.AddWithValue('newDoc',[int]$Split.document)
                $null = $cmd.Parameters.AddWithValue('oldRec',[int]$Split.sourceRecord)
                $null = $cmd.Parameters.AddWithValue('oldDoc',[int]$Split.sourceDocument)
                if ($cmd.ExecuteNonQuery() -ne $Split.fieldCount) { throw 'Could not copy the split document fields.' }
                $cmd.Parameters.Clear()
            }
            $cmd.CommandText = if ($Exists) { 'UPDATE [StandalonePageOrder] SET OrderSpec=? WHERE IDDoc=?' }
            else { 'INSERT INTO [StandalonePageOrder] (OrderSpec,IDDoc) VALUES (?,?)' }
            $null = $cmd.Parameters.Add('OrderSpec',[Data.OleDb.OleDbType]::LongVarWChar)
            $cmd.Parameters[0].Value = $Order
            $null = $cmd.Parameters.AddWithValue('IDDoc',$Document)
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not store the page order.' }
            $tx.Commit()
        } finally { $tx.Dispose(); $cmd.Dispose() }
    } finally { $jet.Dispose() }
}

function Assert-LocalItem($Path) {
    if ((Get-Item -LiteralPath $Path).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw [ArgumentException]::new('The fixture cannot use linked files or directories.')
    }
}

function Test-PlainFixtureText($Value, [int]$Maximum) {
    return ($Value -is [string] -and -not [string]::IsNullOrWhiteSpace($Value) -and
            $Value.Length -le $Maximum -and $Value -notmatch '[\p{Cc}\p{Zl}\p{Zp}]')
}

function Test-FixtureListChoices($Choices, [int]$Maximum) {
    return ($Maximum -in (1..255) -and -not @($Choices | Where-Object {
        -not $_ -or $_ -cne $_.Trim() -or $_.Length -gt $Maximum -or $_ -match '[\x00-\x1F\x7F]'
    }).Count)
}

function Read-FixtureDependentChoices($Branches, $ParentChoices, [int]$Maximum) {
    $mapping = @{}
    foreach ($branch in $Branches) {
        $parts = $branch.Split('|')
        if ($parts.Count -lt 2 -or $parts[0] -cnotin $ParentChoices -or $mapping.ContainsKey($parts[0])) {
            throw [ArgumentException]::new('Configure one choice group per parent value.')
        }
        $branchChoices = @($parts | Select-Object -Skip 1)
        if (-not (Test-FixtureListChoices $branchChoices $Maximum)) {
            throw [ArgumentException]::new('The dependent list must contain literal choices within the field length.')
        }
        $mapping[$parts[0]] = $branchChoices
    }
    if ($mapping.Count -ne $ParentChoices.Count) {
        throw [ArgumentException]::new('Configure one choice group per parent value.')
    }
    return $mapping
}

function Read-MessageHook([string]$ScriptText) {
    if (-not $ScriptText.Trim()) { return }
    $message = '"([A-Za-z0-9 .:!?-]{1,100})"'
    $standalone = [regex]::Match($ScriptText.Trim(), '\A(?i:SETMESSAGE)\(' + $message + '\)\z')
    if ($standalone.Success) { return @{match=$standalone.Groups[1].Value} }
    $conditional = [regex]::Match($ScriptText.Trim(),
        '\A(?i:IF\(REFERENCE)="([A-Z][A-Z0-9]{3})";(?i:SETMESSAGE)\(' + $message +
        '\);(?i:SETMESSAGE)\(' + $message + '\)\)\z')
    if ($conditional.Success) {
        return @{equals=$conditional.Groups[1].Value; match=$conditional.Groups[2].Value; other=$conditional.Groups[3].Value}
    }
    throw [ArgumentException]::new('Only literal SETMESSAGE and the isolated REFERENCE message condition are supported for field hooks.')
}

function Get-HookMessage($Hook, [string]$Value) {
    if (-not $Hook) { return '' }
    if ($Hook.ContainsKey('equals') -and $Value -ine $Hook['equals']) {
        return $Hook['other'].ToUpperInvariant()
    }
    return $Hook['match'].ToUpperInvariant()
}

function Assert-WorkflowStatuses($Statuses) {
    if ($Statuses.Count -ne 4 -or $Statuses -contains 'EXPORTED' -or @($Statuses | Where-Object {
        [string]::IsNullOrWhiteSpace($_) -or $_.Length -gt 128 -or $_ -cne $_.Trim()
    }).Count -or
        @($Statuses | ForEach-Object { $_.ToUpperInvariant() } | Select-Object -Unique).Count -ne 4) {
        throw [ArgumentException]::new('Provide four distinct, nonempty validation status names. EXPORTED is reserved for PDF export.')
    }
}

function New-ClonedDefinition([int]$Application, [string]$DataPath, $Workflow, [bool]$WithScript, [bool]$WithHooks, [bool]$WithPicker, [bool]$WithMultipleFields, [bool]$WithJobFields, [bool]$WithFieldScopes, [bool]$WithTextFields, [bool]$WithNumericFields, [bool]$WithNumericCodes, [bool]$WithCompactDates, [bool]$WithSetRight, [bool]$WithOptionalFields, [bool]$WithDependentList) {
    $pre = ''
    $post = ''
    $withFill = $WithPicker -and $WithMultipleFields
    $onCheck = if ($withFill) { $fillRule } elseif ($WithPicker) { $pickerRule } elseif ($WithScript) { $lookupRule } else { '' }
    if ($withFill) { $post = $fillMapping }
    if ($WithHooks) {
        $pre = 'IF(REFERENCE="ABCD";SETMESSAGE("Review the OCR reference.");SETMESSAGE("Checking reference."))'
        $post = 'SETMESSAGE("Reference check passed.")'
    }
    $cmd = New-Command @'
IF @withFill = 1 AND OBJECT_ID(N'dbo.ReaStandaloneFillResults', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneFillResults
        (Code char(4) NOT NULL PRIMARY KEY, BoxCode char(3) NOT NULL, Description nvarchar(80) NOT NULL);
    INSERT dbo.ReaStandaloneFillResults (Code,BoxCode,Description) VALUES
        ('1234','101',N'Standard reference'), ('1256','306',N'Alternate reference'),
        ('5678','202',N'Second document reference'), ('7777','BAD',N'Invalid fixture box code');
END;
IF @withPicker = 1 AND @withFill = 0 AND OBJECT_ID(N'dbo.ReaStandaloneLookupResults', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneLookupResults (Code char(4) NOT NULL PRIMARY KEY, Description nvarchar(80) NOT NULL);
    INSERT dbo.ReaStandaloneLookupResults (Code,Description) VALUES
        ('1234',N'Standard reference'), ('1256',N'Alternate reference'), ('5678',N'Second document reference');
END;
IF @customer = 1 AND OBJECT_ID(N'dbo.ReaStandaloneCustomerLookup', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneCustomerLookup
        (LookupBarcode nvarchar(40) NOT NULL, CustomerCode nvarchar(24) NOT NULL, CustomerName nvarchar(80) NOT NULL,
         ContactName nvarchar(60) NOT NULL, TaxId nvarchar(24) NOT NULL, StreetAddress nvarchar(80) NOT NULL,
         City nvarchar(50) NOT NULL, Province nvarchar(30) NOT NULL, PostalCode nvarchar(12) NOT NULL,
         InternalCustomerId nvarchar(24) NOT NULL, PRIMARY KEY (LookupBarcode, CustomerCode));
    INSERT dbo.ReaStandaloneCustomerLookup VALUES
        (N'00123456789',N'000042',N'Example Trading',N'Sample Contact',N'TEST-0001',N'10 Sample Street',N'Example City',N'EX',N'00100',N'FIX-0001'),
        (N'00555000111',N'000050',N'Alpha Synthetic Ltd',N'Alpha Contact',N'TEST-0050',N'50 Fixture Road',N'North Example',N'NX',N'00500',N'FIX-0050'),
        (N'00555000111',N'000051',N'Beta Synthetic Ltd',N'Beta Contact',N'TEST-0051',N'51 Fixture Road',N'South Example',N'SX',N'00510',N'FIX-0051');
END;
IF @withScript = 1 AND OBJECT_ID(N'dbo.ReaStandaloneBlockedReferenceCodes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ReaStandaloneBlockedReferenceCodes (Code char(4) NOT NULL PRIMARY KEY);
    INSERT dbo.ReaStandaloneBlockedReferenceCodes (Code) VALUES ('0000');
END;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications ON;
INSERT dbo.Applications (IDApplication,IDArea,Active,Name,Description,Customer)
SELECT @app,IDArea,Active,CASE WHEN @demo=1 THEN N'Delivery note review fixture'
    WHEN @customer=1 THEN N'Customer correspondence fixture' WHEN @barcode=1 THEN N'Barcode review fixture'
    ELSE N'Optimo validation fixture' END,N'Synthetic reference review',Customer
FROM dbo.Applications WHERE IDApplication=2;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Applications'),'IDApplication','IsIdentity')=1 SET IDENTITY_INSERT dbo.Applications OFF;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Process'),'IDProcess','IsIdentity')=1 SET IDENTITY_INSERT dbo.Process ON;
INSERT dbo.Process (IDProcess,IDApplication,ProcessName,Description,ProcessType,[Start],Start0,Exe,EndInt,EndErr,EndCor,EndFai,EndFor,Parameters)
SELECT @process,@app,@processName,Description,ProcessType,@ready,@ready,@active,@paused,
       CASE WHEN @demo=1 THEN N'Reference exception review' ELSE EndErr END,@done,EndFai,EndFor,Parameters
FROM dbo.Process WHERE IDApplication=2 AND ProcessName=@sourceProcess;
IF @@ROWCOUNT <> 1 THROW 50000, 'Expected one source process.', 1;
IF COLUMNPROPERTY(OBJECT_ID('dbo.Process'),'IDProcess','IsIdentity')=1 SET IDENTITY_INSERT dbo.Process OFF;
INSERT dbo.Fields (IDApplication,IDDocument,Serial,Name,Label,Description,CharType,Picture,FEnabled,FVisible,FRequired,MaxLength,Source,OnCheck,PreProc,PostProc,DocField,BatchField,[List])
OUTPUT INSERTED.IDField, INSERTED.Name, INSERTED.BatchField
SELECT @app,IDDocument,Serial,Name,Label,Description,CharType,Picture,FEnabled,FVisible,FRequired,MaxLength,Source,@oncheck,@pre,@post,DocField,0,N''
FROM dbo.Fields WHERE IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'BOX_CODE',N'Box code',N'Three-digit synthetic box code',N'R',N'^[0-9]{3}$',1,1,1,3,N'',N'',N'',N'',0,0,N''
FROM dbo.Fields WHERE @withMultipleFields=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1+@demo,N'DOCUMENT_TYPE',N'Document type',N'Synthetic document list',N'L',N'',1,1,@required,20,N'',N'',N'',N'',1,0,N'Invoice~Delivery note~Other'
FROM dbo.Fields WHERE (@withJobFields=1 OR @withDependentList=1) AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+2,N'DOCUMENT_SUBTYPE',N'Document subtype',N'Synthetic dependent document list',N'L',N'',1,1,1,24,N'',N'',N'',N'',1,0,
       N'DEPENDENT~DOCUMENT_TYPE~Invoice|Standard invoice|Credit note~Delivery note|Signed|Unsigned~Other|Other document'
FROM dbo.Fields WHERE @withDependentList=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+2+@demo,N'BATCH_DATE',N'Batch date',N'Synthetic batch date',N'D',N'DD/MM/YYYY',1,1,@required,10,N'',N'',N'',N'',0,1,N''
FROM dbo.Fields WHERE @withJobFields=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+3+@demo,N'DOCUMENT_DATE',N'Document date',N'Synthetic per-document date',N'D',N'YYYY-MM-DD',1,1,1,10,N'',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @withFieldScopes=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+4+@demo,N'BATCH_CATEGORY',N'Batch category',N'Synthetic shared batch list',N'L',N'',1,1,1-@demo,20,N'',N'',N'',N'',0,1,N'Standard~Urgent'
FROM dbo.Fields WHERE @withFieldScopes=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+6,N'DOCUMENT_NOTE',N'Document note',N'Optional delivery note text',N'S',N'',1,1,0,24,N'',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @demo=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+3,N'DOCUMENT_NOTE',N'Document note',N'Synthetic document text',N'S',N'',1,1,@required,24,N'',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @withTextFields=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+4,N'BATCH_NOTE',N'Batch note',N'Synthetic batch text',N'S',N'',1,1,@required,16,N'',N'',N'',N'',0,1,N''
FROM dbo.Fields WHERE @withTextFields=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'DOCUMENT_AMOUNT',N'Document amount',N'Synthetic decimal number',N'N',N'',1,1,@required,8,N'',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @withNumericFields=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'DOCUMENT_NUMBER',N'Document number',N'Synthetic fixed-length document number',N'N',N'',1,1,1,9,N'M',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @withNumericCodes=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+2,N'BATCH_NUMBER',N'Batch number',N'Synthetic shared number with zero padding',N'N',N'',1,1,1,3,N'M',N'',N'BATCH_NUMBER=PADL(BATCH_NUMBER,3,0)',N'',0,1,N''
FROM dbo.Fields WHERE @withNumericCodes=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'BARCODECOMPLETO',N'Complete barcode',N'Synthetic 12 or 20 digit barcode',N'R',N'^([0-9]{12}|[0-9]{20})$',1,1,1,20,N'',N'',N'',N'IF(LEN(BARCODECOMPLETO)=20;BARCODE=MID(BARCODECOMPLETO,3,17);BARCODE=BARCODECOMPLETO)',1,0,N''
FROM dbo.Fields WHERE @barcode=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+2,N'BARCODE',N'Derived barcode',N'Review the automatically derived barcode',N'S',N'',1,1,1,17,N'',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @barcode=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+1,N'DOCUMENT_YEAR',N'Document year',N'Synthetic per-document year',N'D',N'YYYY',1,1,1,4,N'M',N'',N'',N'',1,0,N''
FROM dbo.Fields WHERE @withCompactDates=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,IDDocument,Serial+2,N'BATCH_STAMP',N'Batch date',N'Synthetic shared compact date',N'D',N'DDMMYY',1,1,1,6,N'M',N'',N'',N'',0,1,N''
FROM dbo.Fields WHERE @withCompactDates=1 AND IDApplication=2 AND Name=N'REFERENCE'
UNION ALL
SELECT @app,f.IDDocument,f.Serial+c.position,c.name,c.label,N'',c.type,c.picture,1,1,c.required,c.length,N'',
       CASE WHEN c.name=N'LOOKUP_BARCODE' THEN @customerRule ELSE N'' END,N'',
       CASE WHEN c.name=N'LOOKUP_BARCODE' THEN @customerMapping ELSE N'' END,1,0,c.choices
FROM dbo.Fields f
CROSS JOIN (VALUES
    (1,N'BOX_NUMBER',N'Box number',N'S',N'',0,16,N''),
    (2,N'RECEIPT_DATE',N'Receipt date',N'D',N'DD/MM/YYYY',1,10,N''),
    (3,N'DOCUMENT_TYPE',N'Document type',N'L',N'',1,24,N'Letter~Delivery receipt~Other'),
    (4,N'FULL_BARCODE',N'Full barcode',N'S',N'',1,40,N''),
    (5,N'LOOKUP_BARCODE',N'Lookup barcode',N'S',N'',0,40,N''),
    (6,N'CUSTOMER_CODE',N'Customer code',N'S',N'',1,24,N''),
    (7,N'CUSTOMER_NAME',N'Customer or company name',N'S',N'',1,80,N''),
    (8,N'CONTACT_NAME',N'Contact name',N'S',N'',0,60,N''),
    (9,N'TAX_ID',N'Tax or VAT ID',N'S',N'',0,24,N''),
    (10,N'STREET_ADDRESS',N'Street address',N'S',N'',0,80,N''),
    (11,N'CITY',N'City',N'S',N'',0,50,N''),
    (12,N'PROVINCE',N'Province',N'S',N'',0,30,N''),
    (13,N'POSTAL_CODE',N'Postal code',N'S',N'',0,12,N''),
    (14,N'INTERNAL_CUSTOMER_ID',N'Internal customer ID',N'S',N'',0,24,N'')
) c(position,name,label,type,picture,required,length,choices)
WHERE @customer=1 AND f.IDApplication=2 AND f.Name=N'REFERENCE';
'@ @{
        app=$Application; oncheck=$onCheck; pre=$pre; post=$post; process=$Workflow.id;
        withPicker=$WithPicker; withFill=$withFill; withScript=$WithScript; withMultipleFields=$WithMultipleFields; withJobFields=$WithJobFields; withFieldScopes=$WithFieldScopes;
        barcode=[bool]$Workflow.barcode; withTextFields=$WithTextFields; withNumericFields=$WithNumericFields; withNumericCodes=$WithNumericCodes;
        withCompactDates=$WithCompactDates; required=(-not $WithOptionalFields); withDependentList=$WithDependentList;
        processName=$processName; sourceProcess=$defaultProcess; ready=$Workflow.ready;
        active=$Workflow.active; paused=$Workflow.paused; done=$Workflow.done;
        demo=[int][bool]$Workflow.demo; customer=[int][bool]$Workflow.customer
        customerRule=$customerLookupRule; customerMapping=$customerLookupMapping
    }
    $fieldIds = @(Read-Rows $cmd)
    $pairedFields = [int]$WithJobFields + [int]$WithFieldScopes + [int]$WithTextFields + [int]$WithNumericCodes + [int]$WithCompactDates + [int]$WithDependentList
    $expectedFields = 1 + [int]$WithMultipleFields + 2 * $pairedFields + [int]$WithNumericFields +
                      [int][bool]$Workflow.demo + 14 * [int][bool]$Workflow.customer + 2 * [int][bool]$Workflow.barcode
    if ($fieldIds.Count -ne $expectedFields) { throw 'Unexpected cloned field definitions.' }
    if ($WithNumericFields) {
        $numberField = $fieldIds | Where-Object Name -CEQ 'DOCUMENT_AMOUNT'
        $cmd = New-Command "UPDATE dbo.Fields SET Decimals=2,DecimalSeparator=N',' WHERE IDApplication=@app AND IDField=@field" `
            @{app=$Application; field=[int]$numberField.IDField}
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not configure the cloned numeric field.' }
    }
    if ($WithNumericCodes) {
        $cmd = New-Command @'
UPDATE dbo.Fields SET Decimals=0, FixedLength=MaxLength,
    PostProc=CASE WHEN @setRight=0 THEN N''
        WHEN Name=N'BATCH_NUMBER' THEN N'SETRIGHT(BATCH_NUMBER)~SETRIGHT(DOCUMENT_NUMBER)'
        ELSE N'SETRIGHT(BATCH_NUMBER)' END
WHERE IDApplication=@app AND Name IN (N'DOCUMENT_NUMBER',N'BATCH_NUMBER')
'@ @{app=$Application; setRight=$WithSetRight}
        try {
            if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Could not configure the cloned numeric codes.' }
        } finally { $cmd.Dispose() }
    }
    if (-not $DataPath) { return $fieldIds }
    $jet = Open-Jet $DataPath $true
    try {
        $tx = $jet.BeginTransaction()
        try {
            $cmd = $jet.CreateCommand()
            $cmd.Transaction = $tx
            $cmd.CommandText = "UPDATE [Data] SET IDField=? WHERE FieldName='REFERENCE'"
            $reference = $fieldIds | Where-Object Name -CEQ 'REFERENCE'
            $null = $cmd.Parameters.AddWithValue('field',[int]$reference.IDField)
            if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected to map both copied records to their new SQL field.' }
            if ($WithMultipleFields) {
                $box = $fieldIds | Where-Object Name -CEQ 'BOX_CODE'
                $cmd.Parameters.Clear()
                $cmd.CommandText = "INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName,OCRValue,OCRStatus) SELECT RecNum,IDDoc,?,'BOX_CODE','BAD',1,ImageName,'BAD',1 FROM [Data] WHERE FieldName='REFERENCE'"
                $null = $cmd.Parameters.AddWithValue('field',[int]$box.IDField)
                if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected one box field per copied document.' }
            }
            if ($WithJobFields -or $WithNumericFields -or $WithNumericCodes -or $WithCompactDates -or $WithDependentList -or $Workflow.customer -or $Workflow.barcode) {
                foreach ($field in $fieldIds | Where-Object { $_.Name -cne 'REFERENCE' -and (-not $WithMultipleFields -or $_.Name -cne 'BOX_CODE') }) {
                    $cmd.Parameters.Clear()
                    $cmd.CommandText = if ($field.BatchField) {
                        "INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName) VALUES (0,0,?,?,'',1,'')"
                    } else {
                        "INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName) SELECT RecNum,IDDoc,?,?,'',1,ImageName FROM [Data] WHERE FieldName='REFERENCE'"
                    }
                    $null = $cmd.Parameters.AddWithValue('field',[int]$field.IDField)
                    $null = $cmd.Parameters.AddWithValue('name',[string]$field.Name)
                    $expected = if ($field.BatchField) { 1 } else { 2 }
                    if ($cmd.ExecuteNonQuery() -ne $expected) { throw 'Could not seed the configured field.' }
                }
            }
            $tx.Commit()
        } finally { $tx.Dispose() }
    } finally { $jet.Dispose() }
}

function Get-ExportFileHash([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
        finally { $sha.Dispose() }
    } finally { $stream.Dispose() }
}

function Save-OcrRerun($Scans, $ScanPaths, [string]$Destination) {
    $entries = @($Scans.PSObject.Properties)
    if ($entries.Count -ne $ScanPaths.Count) {
        throw [ArgumentException]::new('The batch scan list changed during OCR. Run OCR again.')
    }
    foreach ($entry in $entries) {
        $path = $ScanPaths[$entry.Name]
        if (-not $path -or -not $entry.Value.frames) {
            throw [ArgumentException]::new('The batch scan list changed during OCR. Run OCR again.')
        }
        Assert-LocalItem $path
        if ((Get-ExportFileHash $path) -ne $entry.Value.sha256) {
            throw [ArgumentException]::new('A TIFF changed during OCR. Run OCR again.')
        }
    }
    $staged = "$Destination.$([Guid]::NewGuid().ToString('N')).tmp"
    $backup = "$staged.bak"
    try {
        ConvertTo-Json -InputObject $Scans -Depth 9 -Compress |
            Set-Content -LiteralPath $staged -Encoding UTF8
        if (Test-Path -LiteralPath $Destination) {
            Assert-LocalItem $Destination
            [IO.File]::Replace($staged, $Destination, $backup)
        } else {
            [IO.File]::Move($staged, $Destination)
        }
    } finally {
        foreach ($path in $staged, $backup) {
            if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
        }
    }
}

function Record-Export($Batch, $Phase, $Documents) {
    if ($Phase -notin 'DONE','EXPORTED' -or $Batch.LockUser -or $Batch.LockStation -or
        ($Documents | Where-Object status -ne 0)) {
        throw [ArgumentException]::new('Complete and unlock the batch before recording export.')
    }
    $pdfRoot = Join-Path $local 'legacy-pdf'
    $folder = Join-Path $pdfRoot $id
    $logPath = Join-Path $folder 'export-log.json'
    if (-not (Test-Path -LiteralPath $logPath -PathType Leaf)) {
        throw [ArgumentException]::new('The published PDF set and export log are required before recording export.')
    }
    Assert-LocalItem $pdfRoot
    Assert-LocalItem $folder
    Assert-LocalItem $logPath
    $log = Get-Content -LiteralPath $logPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($log.version -ne 1 -or [string]$log.batch_id -cne $id -or $log.event -cne 'pdfs_saved' -or
        @($log.documents).Count -ne $Documents.Count -or
        @(Get-ChildItem -LiteralPath $folder -Force).Count -ne ($Documents.Count + 1)) {
        throw [ArgumentException]::new('The export log does not describe the complete batch.')
    }
    foreach ($document in $Documents) {
        $name = 'document-{0:D4}.pdf' -f [int]$document.position
        $entries = @($log.documents | Where-Object document -eq $document.document)
        $pdfPath = Join-Path $folder $name
        if ($entries.Count -ne 1 -or $entries[0].pdf -cne $name -or
            $entries[0].source -cne [IO.Path]::GetFileName($document.image) -or
            $entries[0].pages -lt $document.images.Count -or
            -not (Test-Path -LiteralPath $pdfPath -PathType Leaf)) {
            throw [ArgumentException]::new('The export log is missing an expected document PDF.')
        }
        $approvedMissing = [bool]@($document.fields | Where-Object { $_.name -ceq 'REFERENCE' -and $_.ocr_status -eq 3 }).Count
        if (($approvedMissing -and ($entries[0].reference_missing -isnot [bool] -or -not $entries[0].reference_missing)) -or
            (-not $approvedMissing -and $null -ne $entries[0].reference_missing)) {
            throw [ArgumentException]::new('The export log does not match the missing-reference review.')
        }
        Assert-LocalItem $pdfPath
        if ((Get-ExportFileHash $pdfPath) -ne $entries[0].pdf_sha256 -or
            (Get-ExportFileHash $document.image) -ne $entries[0].source_sha256) {
            throw [ArgumentException]::new('A published PDF or its source scan does not match the export log.')
        }
        if ($document.images.Count -gt 1) {
            $scans = @($entries[0].sources)
            if ($scans.Count -ne $document.images.Count) {
                throw [ArgumentException]::new('The export log is missing grouped source scans.')
            }
            for ($i = 0; $i -lt $scans.Count; $i++) {
                $image = $document.images[$i]
                if ($scans[$i].source -cne [IO.Path]::GetFileName($image) -or
                    $scans[$i].source_sha256 -ne (Get-ExportFileHash $image)) {
                    throw [ArgumentException]::new('A grouped source scan does not match the export log.')
                }
            }
        }
        if (($document.page_order -join ',') -cne ($entries[0].page_order -join ',')) {
            throw [ArgumentException]::new('The PDF page order does not match the published batch.')
        }
        $logged = $entries[0].page_rotations
        $expected = $document.page_rotations
        if (@($logged.PSObject.Properties | Where-Object MemberType -eq 'NoteProperty').Count -ne $expected.Count -or
            @($expected.Keys | Where-Object { $logged.$_ -isnot [int] -or $logged.$_ -ne $expected[$_] }).Count) {
            throw [ArgumentException]::new('The PDF page rotations do not match the published batch.')
        }
        if (($document.page_group -join ',') -cne ($entries[0].page_group -join ',') -or
            ($document.page_group -and $entries[0].pages -ne $document.page_group.Count)) {
            throw [ArgumentException]::new('The PDF page grouping does not match the published batch.')
        }
        $stream = [IO.File]::OpenRead($pdfPath)
        try {
            $header = New-Object byte[] 5
            if ($stream.Read($header,0,5) -ne 5 -or [Text.Encoding]::ASCII.GetString($header) -cne '%PDF-') {
                throw [ArgumentException]::new('A published document does not have a PDF header.')
            }
        } finally { $stream.Dispose() }
    }
    if ($Phase -eq 'DONE') {
        $cmd = New-Command "UPDATE dbo.Batches SET Status=N'EXPORTED',ExportDate=GETUTCDATE(),ExportUser=@owner,ExportStation=@station WHERE IDBatch=@id AND Status=@done AND LockUser=N'' AND LockStation=N''" @{id=$id; done=$Batch.EndCor; owner=$operator; station=$station}
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not record exactly one exported batch.' }
    }
    return @{state='EXPORTED'}
}

function Import-TiffFolder($ScanPaths, $References, $DocumentIds, $ScanOcr, $ArchiveHash, $Archive, $DocumentBarcodes, $BarcodeLocations) {
    $barcodeFields = $null -ne $DocumentBarcodes
    if ($barcodeFields -and $null -ne $ArchiveHash) {
        throw [ArgumentException]::new('Barcode field review is available for TIFF imports with CodeReader results.')
    }
    if ($null -ne $ArchiveHash) {
        if ($ArchiveHash -isnot [string] -or $ArchiveHash -cnotmatch '\A[0-9a-f]{64}\z') {
            throw [ArgumentException]::new('Invalid ZIP archive fingerprint.')
        }
        Enter-ZipIntakeLock
        $cmd = New-Command @'
IF OBJECT_ID(N'dbo.ReaStandaloneZipIntake', N'U') IS NULL
    CREATE TABLE dbo.ReaStandaloneZipIntake (Sha256 char(64) NOT NULL PRIMARY KEY, IDBatch int NOT NULL UNIQUE);
'@
        try { $null = $cmd.ExecuteNonQuery() } finally { $cmd.Dispose() }
        $cmd = New-Command 'SELECT IDBatch FROM dbo.ReaStandaloneZipIntake WHERE Sha256=@hash' @{hash=$ArchiveHash}
        try { $existing = $cmd.ExecuteScalar() } finally { $cmd.Dispose() }
        if ($null -ne $existing) {
            if ($null -ne $Archive) { Write-ZipIntakeStatus $Archive 'Imported' $existing '' }
            return @{id=[int]$existing; created=$false}
        }
    }
    $scans = @($ScanPaths)
    if (-not $scans.Count -or @($scans | Where-Object {
            $_ -isnot [string] -or $_ -notmatch '^[A-Za-z]:[\\/].+\.tiff?$' -or
            -not (Test-Path -LiteralPath $_ -PathType Leaf)
        }).Count) {
        throw [ArgumentException]::new('Choose existing local TIFF files to import.')
    }
    $groups = @(1..$scans.Count)
    if ($null -ne $DocumentIds) {
        $groups = @($DocumentIds)
        if ($groups.Count -ne $scans.Count -or $groups[0] -ne 1) {
            throw [ArgumentException]::new('Invalid barcode document grouping.')
        }
        $previous = 0
        foreach ($group in $groups) {
            if ($group -isnot [int] -or $group -lt $previous -or $group -gt ($previous + 1)) {
                throw [ArgumentException]::new('Invalid barcode document grouping.')
            }
            $previous = $group
        }
    }
    $documentCount = $groups[-1]
    if ($barcodeFields -and ($null -eq $DocumentIds -or
        @($DocumentBarcodes).Count -ne $documentCount -or @($DocumentBarcodes | Where-Object {
            $_ -isnot [string] -or $_.Length -gt 255 -or
            $_ -cnotmatch '\A(?:(?:[0-9]{12}|[0-9]{20})(?:\|(?:[0-9]{12}|[0-9]{20}))*)?\z'
        }).Count)) {
        throw [ArgumentException]::new('Barcode field review requires one valid or blank barcode per document.')
    }
    if ($null -ne $BarcodeLocations) {
        if (-not $barcodeFields -or @($BarcodeLocations).Count -ne $scans.Count) {
            throw [ArgumentException]::new('Barcode locations must identify every source TIFF.')
        }
        Add-Type -AssemblyName System.Drawing
        for ($i=0; $i -lt $scans.Count; $i++) {
            Assert-LocalItem $scans[$i]
            $scan = [Drawing.Image]::FromFile($scans[$i])
            try {
                $frameCount = $scan.GetFrameCount([Drawing.Imaging.FrameDimension]::Page)
                foreach ($hit in $BarcodeLocations[$i]) {
                    if ($hit.frame -isnot [int] -or $hit.frame -lt 0 -or $hit.frame -ge $frameCount -or
                        $hit.value -isnot [string] -or $hit.value -cnotmatch '\A(?:[0-9]{12}|[0-9]{20})\z' -or
                        $hit.value -cnotin $DocumentBarcodes[$groups[$i]-1].Split('|')) {
                        throw [ArgumentException]::new('Invalid barcode source frame.')
                    }
                }
            } finally { $scan.Dispose() }
        }
    }
    $combined = $null -ne $DocumentIds -and $null -ne $References
    if (($combined -and ($null -eq $ScanOcr -or @($ScanOcr).Count -ne $scans.Count)) -or
        (-not $combined -and $null -ne $ScanOcr)) {
        throw [ArgumentException]::new('Grouped OCR must identify every source TIFF.')
    }
    if ($null -ne $References) {
        if (@($References).Count -ne $documentCount) { throw 'OCR results must match the document count.' }
        foreach ($reference in $References) {
            if ($reference.value -isnot [string] -or $reference.ocr_value -isnot [string] -or
                $reference.missing -isnot [bool] -or
                ($reference.missing -and ($reference.value -ne '' -or $reference.ocr_value -ne '')) -or
                $reference.value -cnotmatch '^(?:[0-9]{4})?$' -or $reference.ocr_value.Length -gt 255 -or
                $reference.ocr_value -match '[\r\n\x00]' -or
                ($reference.value -ne '' -and $reference.value -cne $reference.ocr_value)) {
                throw 'Invalid pending OCR reference.'
            }
        }
    }
    $extraScan = $documentCount
    $template = Join-Path $sourceDir 'Data.mdb'
    Assert-LocalItem $sourceDir
    Assert-LocalItem $template
    $templateRows = @(Read-Documents $template)
    if ($templateRows.Count -ne 2 -or @($templateRows | Where-Object FieldName -cne 'REFERENCE').Count) {
        throw [ArgumentException]::new('The reference fixture template is missing its document fields.')
    }
    $stage = Join-Path $copies ('.import-' + [Guid]::NewGuid().ToString('N'))
    $installed = $false
    $null = New-Item -ItemType Directory -Path $stage
    try {
        $ocrLocations = @{}
        $ocrScans = @{}
        $barcodeLocationsByScan = @{}
        $application = 2
        $referenceId = [int]$templateRows[0].IDField
        $barcodeDefinitions = @()
        if ($barcodeFields) {
            $application = [int]$id
            $workflow = @{id=$application; ready='READY'; active='IN_VALIDATION'; paused='PAUSED'; done='DONE'; barcode=$true}
            $definitions = @(New-ClonedDefinition -Application $application -Workflow $workflow)
            $referenceId = [int]($definitions | Where-Object Name -CEQ 'REFERENCE').IDField
            $barcodeDefinitions = @($definitions | Where-Object Name -CNE 'REFERENCE')
        }
        $database = Join-Path $stage 'Data.mdb'
        Copy-Item -LiteralPath $template -Destination $database
        $jet = Open-Jet $database $true
        try {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = 'DELETE FROM [Data]'
            $null = $cmd.ExecuteNonQuery()
            $cmd.CommandText = 'INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName,OCRValue,OCRStatus) VALUES (?,?,?,?,?,?,?,?,?)'
            $record = $cmd.Parameters.AddWithValue('record',1)
            $document = $cmd.Parameters.AddWithValue('document',1)
            $fieldId = $cmd.Parameters.AddWithValue('field',$referenceId)
            $fieldName = $cmd.Parameters.Add('fieldName',[Data.OleDb.OleDbType]::VarWChar,255)
            $value = $cmd.Parameters.Add('value',[Data.OleDb.OleDbType]::VarWChar,255)
            $status = $cmd.Parameters.Add('status',[Data.OleDb.OleDbType]::Integer)
            $image = $cmd.Parameters.Add('image',[Data.OleDb.OleDbType]::VarWChar,255)
            $ocrValue = $cmd.Parameters.Add('ocrValue',[Data.OleDb.OleDbType]::VarWChar,255)
            $ocrStatus = $cmd.Parameters.Add('ocrStatus',[Data.OleDb.OleDbType]::Integer)
            for ($i=0; $i -lt $scans.Count; $i++) {
                Assert-LocalItem $scans[$i]
                $document.Value = $groups[$i]
                $primary = $i -eq 0 -or $groups[$i] -ne $groups[$i-1]
                $record.Value = if ($primary) { $groups[$i] } else { (++$extraScan) }
                $fieldId.Value = if ($primary) { $referenceId } else { 0 }
                $fieldName.Value = if ($primary) { 'REFERENCE' } else { 'PAGE' }
                $status.Value = [int]$primary
                $reference = if ($primary -and $null -ne $References) { $References[$groups[$i]-1] }
                $value.Value = [string]$reference.value
                $ocrValue.Value = [string]$reference.ocr_value
                $ocrStatus.Value = if ($reference.missing) { 2 } else { 1 }
                if ($reference.locations) {
                    $ocrLocations[[string]$record.Value] = @($reference.locations)
                }
                if ($combined) {
                    $ocrScans[[string]$record.Value] = $ScanOcr[$i]
                }
                $image.Value = 'import-page-{0}.tif' -f $record.Value
                if ($null -ne $BarcodeLocations) {
                    $barcodeLocationsByScan[[string]$record.Value] = @($BarcodeLocations[$i])
                }
                Copy-Item -LiteralPath $scans[$i] -Destination (Join-Path $stage $image.Value)
                if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not create the imported Jet document.' }
                if ($primary) {
                    foreach ($field in $barcodeDefinitions) {
                        $fieldId.Value = [int]$field.IDField
                        $fieldName.Value = [string]$field.Name
                        $digits = $DocumentBarcodes[$groups[$i]-1]
                        $value.Value = ''
                        $ocrValue.Value = [DBNull]::Value
                        $ocrStatus.Value = [DBNull]::Value
                        if ($field.Name -ceq 'BARCODECOMPLETO') {
                            if (-not $digits.Contains('|')) { $value.Value = $digits }
                            $ocrValue.Value = $digits
                        }
                        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not seed the imported barcode field.' }
                    }
                }
            }
            $cmd.Dispose()
        } finally { $jet.Dispose() }
        if ($barcodeLocationsByScan.Count) {
            ConvertTo-Json -InputObject $barcodeLocationsByScan -Depth 6 -Compress |
                Set-Content -LiteralPath (Join-Path $stage 'barcode-locations.json') -Encoding UTF8
        }
        if ($ocrLocations.Count) {
            ConvertTo-Json -InputObject $ocrLocations -Depth 6 -Compress |
                Set-Content -LiteralPath (Join-Path $stage 'ocr-locations.json') -Encoding UTF8
        }
        if ($combined) {
            ConvertTo-Json -InputObject $ocrScans -Depth 9 -Compress |
                Set-Content -LiteralPath (Join-Path $stage 'ocr-import-scans.json') -Encoding UTF8
        }
        [IO.Directory]::Move($stage,$directory)
        $installed = $true
        $note = if ($null -eq $References) { $importMarker } else { $ocrImportMarker }
        $cmd = New-Command @'
INSERT dbo.Batches (IDBatch,IDApplication,Customer,Job,Name,Status,Path,NDoc,NPag,NImg,Note,DestUser)
SELECT @id,@app,Customer,CASE WHEN @app=2 THEN Job ELSE N'Barcode review fixture' END,@name,N'READY',
       @path,@documents,@count,@count,@note,DestUser
FROM dbo.Batches WHERE IDBatch=N'1001' AND IDApplication=2
'@ @{id=$id; app=$application; path="$directory\"; documents=$documentCount; count=$scans.Count; note=$note;
     name=$(if ($null -eq $ArchiveHash) { 'Imported TIFF batch' } else { 'Imported ZIP batch' })}
        try {
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not register the imported batch.' }
        } finally { $cmd.Dispose() }
        if ($null -ne $ArchiveHash) {
            $cmd = New-Command 'INSERT dbo.ReaStandaloneZipIntake (Sha256,IDBatch) VALUES (@hash,@id)' @{
                hash=$ArchiveHash; id=[int]$id
            }
            try {
                if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not record the ZIP intake receipt.' }
            } finally { $cmd.Dispose() }
            if ($null -ne $Archive) { Write-ZipIntakeStatus $Archive 'Imported' $id '' }
        }
    } catch {
        $discard = if ($installed) { $directory } else { $stage }
        foreach ($file in (Get-ChildItem -LiteralPath $discard -File -Force)) {
            Remove-Item -LiteralPath $file.FullName -Force
        }
        [IO.Directory]::Delete($discard)
        throw
    }
    return @{id=[int]$id; created=$true}
}

function Invoke-Batch($Request) {
    if ($Request.action -eq 'validation-profiles') { return @{profiles=@(Read-ValidationProfiles $Request.review_login)} }
    if ($Request.action -eq 'validation-queue') {
        return @{batches=@(Read-ValidationQueue -ProfileId (Get-ValidationProfileId $Request.picker_profile_id) -Login $Request.review_login)}
    }
    if ($Request.action -eq 'monitor-zip-intake') { return Read-ZipIntakeStatus }
    if ($Request.action -eq 'record-zip-intake') {
        if ($Request.state -cnotin 'Waiting','Failed') { throw [ArgumentException]::new('Invalid ZIP intake state.') }
        Enter-ZipIntakeLock
        Write-ZipIntakeStatus $Request.archive $Request.state $null ([string]$Request.detail)
        return @{}
    }
    if ($Request.action -eq 'monitor-statistics') { return Read-MonitorStatistics $Request }
    if ($Request.action -eq 'monitor-production') { return Read-MonitorProduction $Request }
    if ($Request.action -eq 'monitor-processing-log') { return Read-MonitorProcessingLog $Request }
    if ($Request.action -eq 'monitor-batch') { return Read-MonitorBatch ([string]$Request.id) -IncludeScanAnnotations }
    if ($Request.action -eq 'monitor-batch-folder') {
        $folder = (Read-MonitorBatchHeader ([string]$Request.id)).directory
        if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
            throw [ArgumentException]::new('The local batch folder is missing.')
        }
        Assert-LocalItem $folder
        return @{directory=$folder}
    }
    if ($Request.action -eq 'monitor-job') { return Read-MonitorJob ([string]$Request.id) }
    if ($Request.action -eq 'monitor-status-history') { return Read-MonitorStatusHistory ([string]$Request.id) }
    if ($Request.action -eq 'monitor-batch-history') { return Read-MonitorBatchHistory ([string]$Request.id) }
    if ($Request.action -eq 'monitor-stations') { return Read-MonitorBatchLocks $false }
    if ($Request.action -eq 'monitor-users') { return Read-MonitorBatchLocks $true }
    if ($Request.action -eq 'monitor-sessions') { return Read-MonitorSessions $Request }
    if ($Request.action -eq 'monitor-storici') { return Read-MonitorStorici $Request }
    if ($Request.action -eq 'monitor-set-priority') { return Set-MonitorPriority $Request }
    if ($Request.action -eq 'monitor-edit-field') { return Set-MonitorField $Request $monitorPublication }
    if ($Request.action -eq 'monitor-set-status') { return Set-MonitorStatus $Request }
    if ($Request.action -eq 'monitor-status-options') { return Read-MonitorStatusOptions $Request }
    if ($Request.action -eq 'monitor-unlock') { return Unlock-MonitorBatch $Request }
    if ($Request.action -eq 'monitor-assign') { return Set-MonitorAssignee $Request }
    if ($Request.action -eq 'monitor-route') { return Set-MonitorRoute $Request }
    if ($Request.action -eq 'monitor-routing-options') { return Read-MonitorRoutingOptions ([string]$Request.id) }
    if ($Request.action -eq 'monitor-reviewers') {
        $header = (Read-MonitorBatchHeader ([string]$Request.id)).batch
        return @{reviewers=@(Find-FixtureReviewers $header.IDApplication '' $false '' $header.DestLine | ForEach-Object UserName)}
    }
    if ($Request.action -in 'monitor-list','monitor-export-batches') {
        $export = $Request.action -eq 'monitor-export-batches'
        $filters = @{}
        foreach ($filter in 'status', 'client', 'job', 'batch_search', 'batch_name') {
            $value = $Request.$filter
            $maxLength = if ($filter -eq 'status') { 128 } else { 255 }
            if ($null -ne $value -and ($value -isnot [string] -or [string]::IsNullOrWhiteSpace($value) -or $value.Length -gt $maxLength)) {
                $label = if ($filter -eq 'batch_search') { 'batch ID' } else { $filter }
                throw [ArgumentException]::new("Enter a valid $label filter.")
            }
            $filters[$filter] = if ($null -eq $value) { [DBNull]::Value } else { $value }
        }
        $siteLine = $Request.site_line
        if ($null -ne $siteLine -and ($siteLine -isnot [string] -or $siteLine.Length -gt 255)) {
            throw [ArgumentException]::new('Choose a valid site / line filter.')
        }
        $filters.site_line = if ($null -eq $siteLine) { [DBNull]::Value } else { $siteLine }
        foreach ($bound in 'date_from', 'date_to') {
            $value = $Request.$bound
            if ($null -ne $value) {
                $parsed = [datetime]::MinValue
                if ($value -isnot [string] -or -not [datetime]::TryParseExact(
                        $value, 'yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture,
                        [Globalization.DateTimeStyles]::None, [ref]$parsed)) {
                    throw [ArgumentException]::new('Enter dates as YYYY-MM-DD.')
                }
            }
            $filters[$bound] = if ($null -eq $value) { [DBNull]::Value } else { $value }
        }
        if ($Request.date_from -and $Request.date_to -and $Request.date_from -gt $Request.date_to) {
            throw [ArgumentException]::new('The start date must be on or before the end date.')
        }
        if ($null -ne $Request.descending -and $Request.descending -isnot [bool]) {
            throw [ArgumentException]::new('Choose a valid Batch ID sort direction.')
        }
        $filters.descending = [bool]$Request.descending
        $listFields = if (-not $export) {
@'
, sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) AS row_version,
  CONVERT(bit,CASE WHEN (IDBatch=N'1001' AND IDApplication=2) OR
      (Note IN (@clone,@import,@ocrImport) AND IDApplication IN (2,TRY_CONVERT(int,IDBatch)))
      THEN 1 ELSE 0 END) AS inspection_available,
  CASE WHEN Note IN (@clone,@import,@ocrImport) THEN N'' ELSE COALESCE(Note,N'') END AS note,
  CONVERT(bit,CASE WHEN LockUser=N'' AND LockStation=N'' AND
      (Note=@clone OR Note=@import OR Note=@ocrImport) THEN 1 ELSE 0 END) AS priority_available,
  CONVERT(bit,CASE WHEN (LockUser<>N'' OR LockStation<>N'') AND
      (Note=@clone OR Note=@import OR Note=@ocrImport) AND
      EXISTS(SELECT 1 FROM dbo.Process p WHERE p.IDApplication=b.IDApplication AND p.Exe=b.Status)
      THEN 1 ELSE 0 END) AS unlock_available
'@
        }
        $query = @"
SELECT COUNT(*) OVER() AS total_count,
       IDBatch AS id,Name AS name,COALESCE(Customer,N'') AS client,COALESCE(Job,N'') AS job,
       Status AS sql_status,NDoc AS documents,NPag AS pages,NImg AS images,Priority AS priority,
       COALESCE(DestUser,N'') AS assignee,COALESCE(DestLine,N'') AS site_line,
       COALESCE(CONVERT(nvarchar(255),Box),N'') AS box,
       COALESCE(CONVERT(nvarchar(255),Supporto),N'') AS support,
       COALESCE(CONVERT(nvarchar(50),Dimensione),N'') AS dimension,
       COALESCE(CONVERT(char(10),InsDate,103) + ' ' + CONVERT(char(5),InsDate,108),N'') AS batch_date,
       COALESCE(CONVERT(nvarchar(500),Note),N'') AS note_value,
       COALESCE(CONVERT(nvarchar(500),Message),N'') AS message,
       COALESCE(CONVERT(nvarchar(255),Tipologia5),N'') AS data_received,
       COALESCE(CONVERT(nvarchar(255),Tipologia6),N'') AS source,
       COALESCE(CONVERT(nvarchar(255),LockUser),N'') AS lock_user,
       COALESCE(CONVERT(nvarchar(255),LockStation),N'') AS lock_station,
       COALESCE(CONVERT(nvarchar(50),NDocExp),N'') AS documents_exported,
       COALESCE(CONVERT(nvarchar(50),NPagExp),N'') AS pages_exported,
       COALESCE(CONVERT(nvarchar(50),NImgExp),N'') AS images_exported,
       COALESCE(CONVERT(nvarchar(255),InsUser),N'') AS ins_user,
       COALESCE(CONVERT(nvarchar(255),InsStation),N'') AS ins_station,
       COALESCE(CONVERT(char(10),ModDate,103) + ' ' + CONVERT(char(5),ModDate,108),N'') AS mod_date,
       COALESCE(CONVERT(nvarchar(255),ModUser),N'') AS mod_user,
       COALESCE(CONVERT(nvarchar(255),ModStation),N'') AS mod_station,
       COALESCE(CONVERT(char(10),ExportDate,103) + ' ' + CONVERT(char(5),ExportDate,108),N'') AS export_date,
       COALESCE(CONVERT(nvarchar(255),ExportUser),N'') AS export_user,
       COALESCE(CONVERT(nvarchar(255),ExportStation),N'') AS export_station,
       COALESCE(CONVERT(nvarchar(255),Path),N'') AS path,
       COALESCE(CONVERT(nvarchar(50),Inviato),N'') AS sent,
       COALESCE(CONVERT(nvarchar(50),Convertito),N'') AS converted,
       COALESCE(CONVERT(nvarchar(500),Tipologia1),N'') AS groupon,
       COALESCE(CONVERT(nvarchar(500),Tipologia2),N'') AS h3g,
       COALESCE(CONVERT(nvarchar(500),Tipologia3),N'') AS snam,
       COALESCE(CONVERT(nvarchar(500),Tipologia4),N'') AS fastweb_nomatch$listFields
FROM dbo.Batches b
CROSS APPLY (VALUES (CONVERT(date, CASE WHEN @status=N'EXPORTED' THEN ExportDate ELSE InsDate END))) dates(batch_day)
WHERE (@status IS NULL OR Status=@status)
  AND ((@client IS NULL OR Customer=@client) AND (@job IS NULL OR Job=@job)
       OR EXISTS (SELECT 1 FROM dbo.Applications a WHERE a.IDApplication=b.IDApplication AND a.Active=1
          AND (@client IS NULL OR a.Customer=@client OR b.Customer=@client)
          AND (@job IS NULL OR a.Name=@job OR b.Job=@job)))
  AND (@site_line IS NULL OR b.DestLine=@site_line OR (@site_line=N'' AND b.DestLine IS NULL))
  AND (@batch_search IS NULL OR CHARINDEX(@batch_search,IDBatch)>0)
  AND (@batch_name IS NULL OR CHARINDEX(@batch_name,b.Name)>0)
  AND (@date_from IS NULL OR dates.batch_day>=CONVERT(date,@date_from,23))
  AND (@date_to IS NULL OR dates.batch_day<=CONVERT(date,@date_to,23))
ORDER BY CASE WHEN @descending=0 THEN IDBatch END ASC,
         CASE WHEN @descending=1 THEN IDBatch END DESC
"@
        if ($export) { return @{batches=@(Read-Rows (New-Command $query $filters))} }
        $page = $Request.page
        $pageSize = $Request.page_size
        if ($page -isnot [int] -or $page -lt 1 -or $pageSize -isnot [int] -or $pageSize -lt 1 -or $pageSize -gt 1000) {
            throw [ArgumentException]::new('Choose a valid Monitor page.')
        }
        $filters.offset = ([long]$page - 1) * $pageSize
        $filters.limit = $pageSize + 1
        $pagedQuery = $query + "`nOFFSET @offset ROWS FETCH NEXT @limit ROWS ONLY"
        $rows = @(Read-Rows (New-Command $pagedQuery ($filters + @{clone=$marker; import=$importMarker; ocrImport=$ocrImportMarker})))
        $result = @{batches=@($rows | Select-Object -First $pageSize); has_next=($rows.Count -gt $pageSize);
            total_count=if ($rows.Count) { [int]$rows[0].total_count } else { 0 }}
        # Manual PDF export has a fixed fixture status even on jobs with no matching Status row.
        $catalogs = @{
            clients = "SELECT DISTINCT Customer AS name FROM dbo.Applications WHERE Active=1 AND Customer<>N'' ORDER BY name"
            jobs = "SELECT DISTINCT Name AS name FROM dbo.Applications WHERE Active=1 AND Name<>N'' ORDER BY name"
            statuses = "SELECT s.Name AS name FROM dbo.Status s JOIN dbo.Applications a ON a.IDApplication=s.IDApplication WHERE a.Active=1 AND s.Name<>N'' UNION SELECT N'EXPORTED' ORDER BY name"
            site_lines = "SELECT DISTINCT Description AS name FROM dbo.Lines WHERE Description<>N'' ORDER BY name"
        }
        foreach ($catalog in $catalogs.GetEnumerator()) {
            $result[$catalog.Key] = @(Read-Rows (New-Command $catalog.Value) | ForEach-Object name)
        }
        return $result
    }
    if ($Request.action -in 'create','create-scripted','create-hooks','create-workflow','create-picker','create-multi','create-fill','create-grouped','create-fields','create-field-scopes','create-text-fields','create-optional-fields','create-dependent-list','create-numeric-fields','create-numeric-codes','create-compact-dates','create-setright','create-barcode-fields','create-demo-review','create-customer-review') {
        $demo = $Request.action -eq 'create-demo-review'
        $customer = $Request.action -eq 'create-customer-review'
        $grouped = $demo -or $Request.action -eq 'create-grouped'
        $states = @('READY','IN_VALIDATION','PAUSED','DONE')
        if ($Request.action -eq 'create-workflow') {
            $states = @($Request.statuses | ForEach-Object { [string]$_ })
            Assert-WorkflowStatuses $states
        }
        $newProcessId = if ($Request.action -eq 'create-workflow') {
            if ($processId) { $processId } else { [int]$id + 100000000 }
        } else { [int]$id }
        $source = @(Read-Rows (New-Command "SELECT Path,Status,LockUser,LockStation,NDoc,NPag,NImg FROM dbo.Batches WITH (UPDLOCK,HOLDLOCK) WHERE IDBatch=N'1001' AND IDApplication=2"))
        if ($source.Count -ne 1 -or $source[0].Status -ne 'READY' -or $source[0].LockUser -or $source[0].LockStation -or $source[0].NDoc -ne 2 -or $source[0].NPag -ne 2 -or $source[0].NImg -ne 2 -or $source[0].Path.TrimEnd('\') -ne $sourceDir) {
            throw [ArgumentException]::new('Batch 1001 must be the ready, unlocked two-document fixture.')
        }
        Assert-LocalItem $sourceDir
        foreach ($name in 'Data.mdb', 'reference.tif', 'reference-2.tif') {
            Assert-LocalItem (Join-Path $sourceDir $name)
        }
        $null = New-Item -ItemType Directory -Path $directory
        foreach ($name in 'Data.mdb', 'reference.tif', 'reference-2.tif') {
            Copy-Item -LiteralPath (Join-Path $sourceDir $name) -Destination $directory
        }
        if ($customer) { Write-CustomerReviewScans $directory }
        if ($Request.action -eq 'create-barcode-fields') { Write-CustomerReviewScans $directory -Barcode }
        # New demonstration clones start pending even when the source retains
        # an earlier accepted edit. Only this newly copied Jet file is changed.
        $cloneData = Join-Path $directory 'Data.mdb'
        $cloneRows = @(Read-Documents $cloneData)
        if ($cloneRows.Count -ne 2 -or ($cloneRows.RecNum -join ',') -ne '1,2' -or
            ($cloneRows.IDDoc -join ',') -ne '1,2' -or @($cloneRows | Where-Object FieldName -cne 'REFERENCE').Count) {
            throw [ArgumentException]::new('Expected two reference records in the demonstration source.')
        }
        $jet = Open-Jet $cloneData $true
        try {
            $cmd = $jet.CreateCommand()
            $cmd.CommandText = "UPDATE [Data] SET FieldValue=IIF(RecNum=1,'ABCD','WXYZ'),Status=1 WHERE FieldName='REFERENCE'"
            if ($cmd.ExecuteNonQuery() -ne 2) { throw 'Expected two pending demonstration records.' }
            if ($grouped) {
                Copy-Item -LiteralPath (Join-Path $directory 'reference-2.tif') -Destination (Join-Path $directory 'reference-page-3.tif')
                $cmd.CommandText = "INSERT INTO [Data] (RecNum,IDDoc,IDField,FieldName,FieldValue,Status,ImageName) VALUES (3,?,0,'PAGE','',0,'reference-page-3.tif')"
                $null = $cmd.Parameters.AddWithValue('document', (1 + [int]$demo))
                if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not add the grouped fixture scan.' }
            }
            $cmd.Dispose()
        } finally { $jet.Dispose() }
        $application = 2
        if ($Request.action -notin 'create','create-grouped') {
            $application = [int]$id
            $workflow = @{id=[int]$newProcessId; ready=$states[0]; active=$states[1]; paused=$states[2]; done=$states[3]; demo=$demo; customer=$customer; barcode=($Request.action -eq 'create-barcode-fields')}
            New-ClonedDefinition $application (Join-Path $directory 'Data.mdb') $workflow `
                ($Request.action -in 'create-scripted','create-hooks') ($Request.action -eq 'create-hooks') `
                ($demo -or $Request.action -in 'create-picker','create-fill') ($demo -or $Request.action -in 'create-multi','create-fill') `
                ($demo -or $Request.action -in 'create-fields','create-field-scopes','create-text-fields','create-optional-fields') `
                ($demo -or $Request.action -eq 'create-field-scopes') ($Request.action -in 'create-text-fields','create-optional-fields') `
                ($Request.action -in 'create-numeric-fields','create-optional-fields') ($Request.action -in 'create-numeric-codes','create-setright') `
                ($Request.action -eq 'create-compact-dates') ($Request.action -eq 'create-setright') `
                ($Request.action -eq 'create-optional-fields') ($Request.action -eq 'create-dependent-list')
        }
        $name = if ($customer) {'Customer correspondence'} elseif ($demo) {'Delivery note review'} else {'Reference review'}
        $cmd = New-Command @'
INSERT dbo.Batches (IDBatch,IDApplication,Customer,Job,Name,Status,Path,NDoc,NPag,NImg,Note,DestUser)
SELECT @id,@app,Customer,CASE WHEN @namedJob=1 THEN @name ELSE Job END,@name,@ready,@path,NDoc,NPag+@extra,NImg+@extra,@note,DestUser
FROM dbo.Batches WHERE IDBatch=N'1001' AND IDApplication=2
'@ @{id=$id; app=$application; ready=$states[0]; name=$name; path="$directory\"; note=$marker; extra=[int]$grouped; namedJob=($demo -or $customer)}
        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Batch clone insert failed.' }
        return @{ id = [int]$id }
    }

    if ($Request.action -eq 'import-tiff-folder') {
        return Import-TiffFolder $Request.scan_paths $Request.references $Request.document_ids $Request.scan_ocr $Request.archive_sha256 $Request.archive $Request.document_barcodes $Request.barcode_locations
    }
    $batch = @(Read-Rows (New-Command @'
SELECT b.Name,b.Status,b.Path,b.LockUser,b.LockStation,b.NDoc,b.NPag,b.NImg,b.IDApplication,b.Note,
       COALESCE(NULLIF(LTRIM(RTRIM(b.Job)),N''),a.Name) AS job_name,
       COALESCE(b.DestUser,N'') AS DestUser,COALESCE(b.DestLine,N'') AS DestLine,
       sys.fn_varbintohexstr(CONVERT(varbinary(max),b.RowVersion)) AS review_version,
       p.IDProcess,p.[Start] AS StartStatus,p.Exe,p.EndInt,p.EndCor,p.EndErr,a.Name AS application_name
FROM dbo.Batches b WITH (UPDLOCK,HOLDLOCK)
JOIN dbo.Applications a ON a.IDApplication=b.IDApplication
JOIN dbo.Process p ON p.IDApplication=b.IDApplication AND p.ProcessName=@processName
WHERE b.IDBatch=@id AND b.IDApplication IN (2,@app) AND b.Note IN (@note,@importNote,@ocrImportNote)
'@ @{id=$id; app=[int]$id; note=$marker; importNote=$importMarker; ocrImportNote=$ocrImportMarker; processName=$processName}))
    if ($batch.Count -ne 1 -or $batch[0].Path.TrimEnd('\') -ne $directory) {
        throw [ArgumentException]::new('Expected an app-created fixture batch and one matching named process.')
    }
    $batch = $batch[0]
    $ocrImported = $batch.Note -ceq $ocrImportMarker
    $imported = $ocrImported -or $batch.Note -ceq $importMarker
    if ($processId -and $batch.IDProcess -ne $processId) {
        throw [ArgumentException]::new('The named process does not match the configured process ID.')
    }
    Assert-WorkflowStatuses @($batch.StartStatus,$batch.Exe,$batch.EndInt,$batch.EndCor)
    $demo = $batch.IDApplication -eq [int]$id -and $batch.application_name -ceq 'Delivery note review fixture'
    $customerReview = $batch.IDApplication -eq [int]$id -and $batch.application_name -ceq 'Customer correspondence fixture'
    if ($demo -and ([string]::IsNullOrWhiteSpace($batch.EndErr) -or $batch.EndErr -cne $batch.EndErr.Trim() -or
        $batch.EndErr -in @($batch.StartStatus,$batch.Exe,$batch.EndInt,$batch.EndCor,'EXPORTED'))) {
        throw [ArgumentException]::new('Configure a distinct error exit for the delivery note job.')
    }
    $phase = if ($batch.Status -eq $batch.StartStatus) { 'READY' }
             elseif ($batch.Status -eq $batch.Exe) { 'IN_VALIDATION' }
             elseif ($batch.Status -eq $batch.EndInt) { 'PAUSED' }
             elseif ($batch.Status -eq $batch.EndCor) { 'DONE' }
             elseif ($demo -and $batch.Status -eq $batch.EndErr) { 'REVIEW_ERROR' }
             elseif ($batch.Status -eq 'EXPORTED') { 'EXPORTED' }
    if (-not $phase) { throw [ArgumentException]::new('The batch status does not belong to the selected validation process.') }
    Assert-LocalItem $directory
    $server = Join-Path $directory 'Data.mdb'
    $work = Join-Path $directory "$id.mdb"
    Assert-LocalItem $server
    if (Test-Path -LiteralPath $work) { Assert-LocalItem $work }
    # The row version changes on unlock and acquisition, even on the same station.
    $owned = $batch.Status -eq $batch.Exe -and $batch.LockUser -and
        $batch.LockStation -eq $station -and $Request.review_version -eq $batch.review_version
    if ($owned) { $operator = [string]$batch.LockUser }
    $unlockedActive = $phase -eq 'IN_VALIDATION' -and -not ($batch.LockUser -or $batch.LockStation)
    $resumeWorking = $unlockedActive -and $Request.action -eq 'open'
    if ($resumeWorking -and -not (Test-Path -LiteralPath $work -PathType Leaf)) {
        throw [ArgumentException]::new('The unpublished working copy is missing. The published batch is still available in Monitor.')
    }
    if ($Request.action -notin 'read','published','open','reopen','record-export','record-ocr-rerun' -and -not $owned) {
        throw [ArgumentException]::new('Open the batch before making changes.')
    }
    $data = if (($owned -and $Request.action -ne 'published') -or $resumeWorking) { $work } else { $server }
    $fields = @(Read-Rows (New-Command "SELECT IDField,Name,Label,Picture,CharType,Source,OnCheck,PreProc,PostProc,MaxLength,FixedLength,Uppercase,Decimals,DecimalSeparator,DocField,BatchField,FRequired,DefaultStatus,[List],COALESCE(DATALENGTH(CompiledScript),0) AS CompiledSize FROM dbo.Fields WHERE IDApplication=@app AND FEnabled=1 AND FVisible=1 ORDER BY Serial,IDField" @{app=[int]$batch.IDApplication}))
    if (-not $fields.Count -or $fields[0].Name -cne 'REFERENCE' -or $fields[0].Picture -cne '^[0-9]{4}$' -or $fields[0].CharType -ne 'R' -or $fields[0].MaxLength -ne 4 -or $fields[0].BatchField -or $fields[0].Source -or $fields[0].CompiledSize) {
        throw [ArgumentException]::new('This batch requires a field definition or script the app does not support.')
    }
    $multi = $fields.Count -gt 1
    $options = @{}
    $dependentList = $null
    $dateFormats = @{}
    $numberFormats = @{}
    $setRightTargets = @{}
    $barcodeTargets = @{}
    $fill = $fields[0].OnCheck -ceq $fillRule
    if ($fill -and ($fields.Count -lt 2 -or (-not $demo -and $fields.Count -ne 2) -or $fields[1].Name -cne 'BOX_CODE' -or
        $fields[0].PostProc -cne $fillMapping -or $fields[0].PreProc)) {
        throw [ArgumentException]::new('The lookup is missing its supported field mapping.')
    }
    $customerLookupField = $null
    foreach ($field in ($fields | Select-Object -Skip 1)) {
        if ($customerReview -and $field.Name -ceq 'LOOKUP_BARCODE' -and $field.OnCheck) {
            # Accept only the exact configured customer lookup; never evaluate supplied hook text.
            $targets = @($customerLookupColumns.Keys | ForEach-Object { $name = $_; $fields | Where-Object Name -CEQ $name })
            if ($customerLookupField -or $field.OnCheck -cne $customerLookupRule -or $field.PostProc -cne $customerLookupMapping -or
                $field.PreProc -or $field.CharType -cne 'S' -or -not $field.DocField -or $targets.Count -ne $customerLookupColumns.Count -or
                @($targets | Where-Object { $_.CharType -cne 'S' -or -not $_.DocField }).Count) {
                throw [ArgumentException]::new('The customer lookup is missing its supported field mapping.')
            }
            $customerLookupField = $field
        }
        # Bounded visual-demo rule only. Never evaluate configured script text.
        $barcodeRule = 'IF(LEN(BARCODECOMPLETO)=20;BARCODE=MID(BARCODECOMPLETO,3,17);BARCODE=BARCODECOMPLETO)'
        $barcodeHook = $field.Name -ceq 'BARCODECOMPLETO' -and $field.PostProc -ceq $barcodeRule -and
            $field.CharType -ceq 'R' -and $field.Picture -ceq '^([0-9]{12}|[0-9]{20})$' -and
            $field.MaxLength -eq 20 -and $field.DocField -and -not $field.BatchField
        if ($barcodeHook) {
            $destination = @($fields | Where-Object Name -CEQ 'BARCODE')
            if ($destination.Count -ne 1 -or $destination[0].CharType -cne 'S' -or
                -not $destination[0].DocField -or $destination[0].BatchField -or
                $destination[0].MaxLength -ne 17 -or $destination[0].PreProc -or $destination[0].PostProc -or
                $destination[0].OnCheck) {
                throw [ArgumentException]::new('The barcode rule requires one plain document BARCODE target.')
            }
            $barcodeTargets[$field.IDField] = [int]$destination[0].IDField
        }
        $lookupHook = $customerLookupField -and $field.IDField -eq $customerLookupField.IDField
        $manualNumber = $field.CharType -ceq 'N' -and $field.Source -ceq 'M'
        $manualDate = $field.CharType -ceq 'D' -and $field.Source -ceq 'M'
        # Recognize a self-assignment to PADL only. Never execute supplied hook text.
        $padNumber = $manualNumber -and $field.BatchField -and $field.Decimals -eq 0 -and
            $field.FixedLength -gt 0 -and $field.Name -cmatch '\A[A-Z][A-Z0-9_]*\z' -and
            $field.PreProc -ceq ('{0}=PADL({0},{1},0)' -f $field.Name,$field.FixedLength)
        if ($batch.IDApplication -eq 2 -or ($field.Source -and -not ($manualNumber -or $manualDate)) -or $field.CompiledSize -or
            ($field.OnCheck -and -not $lookupHook) -or ($field.PreProc -and -not $padNumber) -or
            ($field.PostProc -and -not $manualNumber -and -not $lookupHook -and -not $barcodeHook) -or
            ($fields[0].OnCheck -and -not $fill)) {
            throw [ArgumentException]::new('This batch requires an unsupported additional field definition.')
        }
        if ($field.CharType -ceq 'L' -and ([bool]$field.DocField -xor [bool]$field.BatchField)) {
            $choices = ([string]$field.List).Split('~')
            if ($choices[0] -ceq 'DEPENDENT' -and $choices.Count -gt 1) {
                # One required document child may depend on an earlier required literal document list.
                $parent = $fields | Where-Object Name -CEQ $choices[1]
                if ($dependentList -or -not $field.DocField -or -not $field.FRequired -or
                    $field.MaxLength -notin (1..255) -or @($parent).Count -ne 1 -or
                    -not $parent.DocField -or -not $parent.FRequired -or
                    -not $options.ContainsKey($parent.IDField) -or
                    $choices.Count -ne ($options[$parent.IDField].Count + 2)) {
                    throw [ArgumentException]::new('The dependent list needs one earlier required document list as its parent.')
                }
                $mapping = Read-FixtureDependentChoices @($choices | Select-Object -Skip 2) $options[$parent.IDField] $field.MaxLength
                $dependentList = @{child_id=[int]$field.IDField; parent_id=[int]$parent.IDField; choices=$mapping}
                continue
            }
            if (-not (Test-FixtureListChoices $choices $field.MaxLength)) {
                throw [ArgumentException]::new('The configured list must contain literal choices within the field length.')
            }
            $options[$field.IDField] = $choices
        } elseif ($field.CharType -ceq 'D' -and ([bool]$field.DocField -xor [bool]$field.BatchField) -and
            $field.Picture -cin 'DD/MM/YYYY','YYYY-MM-DD','DDMMYY','YYYY' -and
            $field.MaxLength -eq $field.Picture.Length) {
            $dateFormats[$field.IDField] = $field.Picture.Replace('D','d').Replace('Y','y')
        } elseif ($field.CharType -ceq 'S') {
            if ((-not ([bool]$field.DocField -xor [bool]$field.BatchField)) -or
                $field.MaxLength -notin (1..255) -or $field.FixedLength -or $field.Uppercase -or $field.Picture -or $field.List) {
                throw [ArgumentException]::new('Text fields require one scope, a maximum length of 1 to 255, and plain text settings.')
            }
        } elseif ($field.CharType -ceq 'N') {
            if ((-not ([bool]$field.DocField -xor [bool]$field.BatchField)) -or
                $field.MaxLength -notin (1..255) -or $field.Picture -or $field.List -or
                ($field.FixedLength -and ($field.FixedLength -notin (1..$field.MaxLength) -or $field.Decimals -ne 0)) -or
                $field.Decimals -isnot [int] -or $field.Decimals -lt 0 -or
                ($field.Decimals -gt 0 -and ($field.DecimalSeparator -cnotin ',', '.' -or
                    $field.Decimals + 2 -gt $field.MaxLength))) {
                throw [ArgumentException]::new('The number has unsupported length, precision, separator or field settings.')
            }
            $numberFormats[$field.IDField] = @{decimals=$field.Decimals; separator=[string]$field.DecimalSeparator}
            if ($field.FixedLength) {
                $numberFormats[$field.IDField].fixed_length = [int]$field.FixedLength
                $numberFormats[$field.IDField].zero_pad = $padNumber
            }
            if ($field.PostProc) {
                $targets = @(foreach ($command in $field.PostProc.Split('~')) {
                    if ($command -cnotmatch '\ASETRIGHT\(([A-Z][A-Z0-9_]{0,63})\)\z') {
                        throw [ArgumentException]::new('The number has an unsupported postprocess command.')
                    }
                    $destination = @($fields | Where-Object Name -CEQ $Matches[1])
                    if ($destination.Count -ne 1 -or $destination[0].CharType -cne 'N' -or
                        $destination[0].Source -cne 'M' -or -not $destination[0].FixedLength -or $destination[0].Decimals -ne 0) {
                        throw [ArgumentException]::new('SETRIGHT requires a configured fixed-length whole number.')
                    }
                    [int]$destination[0].IDField
                })
                if (@($targets | Select-Object -Unique).Count -ne $targets.Count) {
                    throw [ArgumentException]::new('SETRIGHT targets must be unique.')
                }
                $setRightTargets[$field.IDField] = $targets
            }
        } elseif ($barcodeHook) {
            # The exact digit-length rule above is validated before writes.
        } elseif ((-not $demo -and $fields.Count -ne 2) -or $field.Name -cne 'BOX_CODE' -or $field.BatchField -or
            $field.Picture -cne '^[0-9]{3}$' -or $field.CharType -ne 'R' -or $field.MaxLength -ne 3) {
            throw [ArgumentException]::new('This batch requires an unsupported additional field definition.')
        }
    }
    $documentFields = @($fields | Where-Object { -not $_.BatchField })
    $batchFields = @($fields | Where-Object BatchField)
    $scripted = $fields[0].OnCheck -ceq $lookupRule
    $picker = $fields[0].OnCheck -ceq $pickerRule
    if (($fields[0].OnCheck -and ($batch.IDApplication -eq 2 -or (-not $scripted -and -not $picker -and -not $fill))) -or
        (-not $scripted -and -not $fill -and ($fields[0].PreProc -or $fields[0].PostProc))) {
        throw [ArgumentException]::new('The field has an unsupported lookup rule or message hook.')
    }
    $pre = Read-MessageHook ([string]$fields[0].PreProc)
    $post = if (-not $fill) { Read-MessageHook ([string]$fields[0].PostProc) }
    $rows = @(Read-Documents $data)
    $batchRows = @($rows | Where-Object { $_.IDDoc -eq 0 -and $_.RecNum -eq 0 -and $_.IDField -ne 0 })
    if ($batchRows.Count -ne $batchFields.Count) {
        throw [ArgumentException]::new('The Jet batch fields do not match the job definition.')
    }
    $hasOcrResults = $ocrImported -or ($imported -and ($rows | Where-Object {
        $_.FieldName -ceq 'REFERENCE' -and $_.OCRValue -isnot [DBNull] -and $_.OCRValue
    } | Select-Object -First 1))
    # The standalone fixture reserves field ID 0 for additional scans of an existing document.
    $pageRows = @($rows | Where-Object IDField -eq 0)
    $initialDocuments = if ($imported) { [int]$batch.NImg - $pageRows.Count } else { 2 }
    $ocrLocations = @{}
    $locationFile = Join-Path $directory 'ocr-locations.json'
    if ($ocrImported -and (Test-Path -LiteralPath $locationFile -PathType Leaf)) {
        Assert-LocalItem $locationFile
        $locations = Get-Content -LiteralPath $locationFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($property in $locations.PSObject.Properties) {
            $ocrLocations[$property.Name] = @($property.Value)
        }
    }
    $barcodeLocations = @{}
    $barcodeFile = Join-Path $directory 'barcode-locations.json'
    if ($imported -and (Test-Path -LiteralPath $barcodeFile -PathType Leaf)) {
        Assert-LocalItem $barcodeFile
        $locations = Get-Content -LiteralPath $barcodeFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($property in $locations.PSObject.Properties) {
            $barcodeLocations[$property.Name] = @($property.Value)
        }
    }
    $scanCount = $initialDocuments + $pageRows.Count
    if ($initialDocuments -lt 1 -or $batch.NPag -ne $scanCount -or $batch.NImg -ne $scanCount) {
        throw [ArgumentException]::new('The fixture scan count does not match its Jet records.')
    }
    $seenPages = @{}
    $pageName = if ($imported) { 'import-page-{0}.tif' } else { 'reference-page-{0}.tif' }
    foreach ($page in $pageRows) {
        if ($page.IDDoc -lt 1 -or $page.IDDoc -gt $initialDocuments -or
            $page.RecNum -le $initialDocuments -or $page.RecNum -gt $scanCount -or $seenPages.ContainsKey($page.RecNum) -or
            $page.FieldName -cne 'PAGE' -or $page.ImageName -cne ($pageName -f $page.RecNum)) {
            throw [ArgumentException]::new('The Jet page record does not match a local fixture scan.')
        }
        $seenPages[$page.RecNum] = $true
    }
    $pageOrders = Read-PageOrders $data
    $rotations = @(Read-ScanRotations $data)
    $scanNotes = @(Read-ScanNotes $data)
    $scanHighlights = @(Read-ScanHighlights $data)
    $scanPaths = @{}
    if ($imported) {
        for ($scanId=1; $scanId -le $initialDocuments; $scanId++) {
            $scanPaths[[string]$scanId] = Join-Path $directory ('import-page-{0}.tif' -f $scanId)
        }
    } else {
        $scanPaths['1'] = Join-Path $directory 'reference.tif'
        $scanPaths['2'] = Join-Path $directory 'reference-2.tif'
    }
    foreach ($page in $pageRows) {
        $scanPaths[[string]$page.RecNum] = Join-Path $directory $page.ImageName
    }
    $rerunPath = Join-Path $directory 'ocr-rerun.json'
    if ($Request.action -eq 'record-ocr-rerun') {
        if (-not $owned -and (($batch.LockUser -or $batch.LockStation) -or $unlockedActive)) {
            throw [ArgumentException]::new('Open the batch before rerunning OCR in this review.')
        }
        Save-OcrRerun $Request.scans $scanPaths $rerunPath
        return @{}
    }
    $savedGroups = @(if ($pageOrders[0]) { $pageOrders[0].Split(';') })
    $documentCount = if ($savedGroups) { @($savedGroups).Count } else { $initialDocuments }
    # A saved grouping is the active document list. Merge keeps the retired
    # field rows for scan identity, OCR history and stable document IDs.
    if ($documentCount -lt 1 -or ($data -eq $server -and $batch.NDoc -ne $documentCount) -or
        (-not $savedGroups -and
         ($rows.Count - $pageRows.Count - $batchRows.Count) -ne ($documentCount * $documentFields.Count))) {
        throw [ArgumentException]::new('The fixture document count does not match its Jet fields.')
    }
    $documentIds = @{}
    $documents = @(foreach ($position in (1..$documentCount)) {
        $encoded = @(if ($savedGroups) { $savedGroups[$position-1] -split '=',2 })
        $documentId = if (@($encoded).Count -eq 2) { [int]$encoded[0] } else { $position }
        if ($documentIds.ContainsKey($documentId)) { throw [ArgumentException]::new('The grouping repeats a document ID.') }
        $documentIds[$documentId] = $true
        $fieldRows = @($rows | Where-Object { $_.IDDoc -eq $documentId -and $_.IDField -ne 0 })
        $records = @($fieldRows.RecNum | Select-Object -Unique)
        if ($records.Count -ne 1 -or $fieldRows.Count -ne $documentFields.Count) {
            throw [ArgumentException]::new('The grouping does not match the document field records.')
        }
        $items = @(foreach ($field in $fields) {
            $entries = if ($field.BatchField) { $batchRows | Where-Object IDField -eq $field.IDField }
                       else { $fieldRows | Where-Object IDField -eq $field.IDField }
            $entries = @($entries | Where-Object { $null -ne $_ })
            $referenceError = $demo -and $fill -and $entries.Count -eq 1 -and $field.Name -ceq 'REFERENCE' -and
                $entries[0].Status -eq -1 -and $entries[0].FieldValue -cmatch '\A[0-9]{4}\z'
            # Status 99 marks a deleted record, as in the original CancellazioneRecord.
            if ($entries.Count -ne 1 -or $entries[0].FieldName -cne $field.Name -or
                ($entries[0].Status -notin 0,1 -and -not $referenceError -and
                 -not ($entries[0].Status -eq 99 -and -not $field.BatchField))) {
                throw [ArgumentException]::new('The Jet data does not match the expected document, field or image.')
            }
            if ($field.Name -ceq 'REFERENCE' -and $entries[0].OCRStatus -in 2,3 -and
                ([string]$entries[0].FieldValue -cne '' -or
                 ($entries[0].OCRStatus -eq 2 -and $entries[0].Status -notin 1,99) -or
                 ($entries[0].OCRStatus -eq 3 -and $entries[0].Status -notin 0,99))) {
                throw [ArgumentException]::new('The missing-reference review state is inconsistent.')
            }
            @{id=[int]$field.IDField; name=$field.Name; label=$field.Label; digits=[int]$field.MaxLength;
                required=([bool]$field.FRequired -or $field.Name -ceq 'REFERENCE');
                batch_field=[bool]$field.BatchField; options=$options[$field.IDField]; date_format=$dateFormats[$field.IDField];
                text_max_length=$(if ($field.CharType -ceq 'S') { [int]$field.MaxLength });
                number_format=$numberFormats[$field.IDField];
                setright_targets=$setRightTargets[$field.IDField];
                barcode_target=$barcodeTargets[$field.IDField];
                lookup_targets=$(if ($customerLookupField -and $field.IDField -eq $customerLookupField.IDField) {
                    @($customerLookupColumns.Keys | ForEach-Object { $name = $_; [int]($fields | Where-Object Name -CEQ $name).IDField }) });
                value=[string]$entries[0].FieldValue; status=[int]$entries[0].Status
                ocr_value=[string]$entries[0].OCRValue
                ocr_status=$(if ($entries[0].OCRStatus -is [DBNull]) { $null } else { [int]$entries[0].OCRStatus })}
        })
        if ($dependentList) {
            $parentItem = $items | Where-Object id -eq $dependentList.parent_id
            $childItem = $items | Where-Object id -eq $dependentList.child_id
            $childItem.dependent_list = $dependentList
            $childItem.options = @(if ($parentItem.status -eq 0 -and $parentItem.value -cin $parentItem.options) {
                $dependentList.choices[$parentItem.value]
            })
            if ($childItem.status -ne 99 -and $childItem.value -cnotin $childItem.options) { $childItem.status = 1 }
        }
        $deletedFields = @($items | Where-Object { -not $_.batch_field -and $_.status -eq 99 }).Count
        $deleted = $deletedFields -gt 0
        if ($deleted -and $deletedFields -ne $documentFields.Count) {
            throw [ArgumentException]::new('The deleted document has fields that are not marked deleted.')
        }
        $status = if ($deleted) { 99 }
                  elseif ($items | Where-Object { $_.status -eq 1 -and ($_.required -or $_.value -cne '') }) { 1 } else { 0 }
        $ocrOutcome = if ($imported -and $documentId -le $initialDocuments) {
            $recognized = $items[0].ocr_value
            if ($recognized -cmatch '^[0-9]{4}$') { 'Prefilled' }
            elseif ($recognized) { 'Ambiguous' }
            elseif ($hasOcrResults) { 'Missing' }
            else { '' }
        } else { '' }
        $order = $pageOrders[$documentId]
        $group = $null
        $pages = $null
        $scanIds = $null
        if ($savedGroups) {
            $group = $encoded[-1].Split(',')
            $pages = @(foreach ($key in $group) {
                $parts = $key.Split(':')
                $scan = $scanPaths[$parts[0]]
                Assert-LocalItem $scan
                @{image=$scan; frame=[int]$parts[1]}
            })
            $images = @($pages.image | Select-Object -Unique)
            $order = $null
        } else {
            $primary = $scanPaths[[string]$documentId]
            if ($records[0] -ne $documentId -or
                @($fieldRows | Where-Object ImageName -cne ([IO.Path]::GetFileName($primary))).Count) {
                throw [ArgumentException]::new('The Jet record does not match its primary fixture scan.')
            }
            $scanIds = @($documentId) + @($pageRows | Where-Object IDDoc -eq $documentId | ForEach-Object { [int]$_.RecNum })
            $images = @(foreach ($scanId in $scanIds) {
                $scan = $scanPaths[[string]$scanId]
                Assert-LocalItem $scan
                $scan
            })
        }
        $barcodeHits = @(foreach ($scanKey in $barcodeLocations.Keys) {
            $scan = $scanPaths[$scanKey]
            if ($scan -and $scan -cin $images) {
                foreach ($hit in $barcodeLocations[$scanKey]) {
                    if ($null -eq $group -or ($scanKey + ':' + $hit.frame) -cin $group) {
                        @{value=[string]$hit.value; image=$scan; frame=[int]$hit.frame}
                    }
                }
            }
        })
        if ($barcodeLocations.Count) {
            $completeBarcode = $items | Where-Object { $_.name -ceq 'BARCODECOMPLETO' -and $_.barcode_target }
            if ($completeBarcode) {
                # Preserve the stored fields. Present only reads on the document's current pages.
                $completeBarcode.ocr_value = @($barcodeHits | ForEach-Object { $_.value } | Select-Object -Unique) -join '|'
            }
        }
        @{position=$position; document=$documentId; recnum=[int]$records[0]; value=$items[0].value; status=$status; deleted=$deleted; image=$images[0];
          images=$images; scan_ids=$scanIds; fields=$items; page_order=$order; page_group=$group; pages=$pages;
          page_rotations=(Get-DocumentRotations $rotations $scanPaths $images $group); barcode_locations=$barcodeHits;
          scan_notes=(Get-DocumentScanNotes $scanNotes $scanPaths $images $group);
          scan_highlights=(Get-DocumentScanHighlights $scanHighlights $scanPaths $images $group);
          ocr_outcome=$ocrOutcome; ocr_image=$scanPaths[[string]$documentId]; ocr_locations=$ocrLocations[[string]$documentId]}
    })
    $referenceErrors = @($rows | Where-Object {
        $documentIds.ContainsKey([int]$_.IDDoc) -and $_.FieldName -ceq 'REFERENCE' -and $_.Status -eq -1
    }).Count
    $activeDocuments = @($documents | Where-Object { -not $_.deleted })
    $positionDocument = if ($Request.position -is [int]) { $documents | Where-Object position -eq $Request.position }
    if (($positionDocument.deleted -and $Request.action -notin 'read','published','restore-document') -or
        ($Request.action -in 'regroup-pages','split-document','merge-document' -and $activeDocuments.Count -ne $documents.Count)) {
        throw [ArgumentException]::new('Restore the deleted document before changing it or regrouping pages.')
    }
    switch ($Request.action) {
        'record-export' { return (Record-Export $batch $phase $activeDocuments) }
        { $_ -in 'delete-document','restore-document' } {
            $restore = $_ -eq 'restore-document'
            $document = $positionDocument
            if (-not $document -or $Request.document -isnot [int] -or $document.document -ne $Request.document -or
                $document.deleted -ne $restore) {
                throw [ArgumentException]::new('This document changed. Refresh the batch before deleting or restoring it.')
            }
            if (-not $restore -and $activeDocuments.Count -eq 1) {
                throw [ArgumentException]::new('Keep at least one document in the batch.')
            }
            $restoredFields = @(if ($restore) {
                $reference = $document.fields | Where-Object name -ceq 'REFERENCE'
                foreach ($field in $documentFields) {
                    $status = $field.DefaultStatus
                    if ($field.Name -ceq 'REFERENCE' -and $reference.ocr_status -in 2,3) {
                        $status = if ($reference.ocr_status -eq 3) { 0 } else { 1 }
                    }
                    if ($status -notin 0,1) {
                        throw [ArgumentException]::new("Cannot restore $($field.Name). Its configured default status must be 0 or 1.")
                    }
                    @{id=[int]$field.IDField; status=[int]$status}
                }
            })
            $jet = Open-Jet $work $true
            try {
                $cmd = $jet.CreateCommand()
                $cmd.CommandText = if ($restore) {
                    'UPDATE [Data] SET Status=?,ModUser=? WHERE IDDoc=? AND RecNum=? AND IDField=? AND Status=99'
                } else {
                    'UPDATE [Data] SET Status=99,ModUser=? WHERE IDDoc=? AND RecNum=? AND IDField<>0 AND Status<>99'
                }
                if ($restore) { $statusParameter = $cmd.Parameters.Add('status',[Data.OleDb.OleDbType]::Integer) }
                $null = $cmd.Parameters.AddWithValue('user',$operator)
                $null = $cmd.Parameters.AddWithValue('doc',[int]$document.document)
                $null = $cmd.Parameters.AddWithValue('rec',[int]$document.recnum)
                if ($restore) { $fieldParameter = $cmd.Parameters.Add('field',[Data.OleDb.OleDbType]::Integer) }
                $tx = $jet.BeginTransaction()
                $cmd.Transaction = $tx
                try {
                    if ($restore) {
                        foreach ($item in $restoredFields) {
                            $statusParameter.Value = $item.status
                            $fieldParameter.Value = $item.id
                            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'The document fields changed during the update.' }
                        }
                    } elseif ($cmd.ExecuteNonQuery() -ne $documentFields.Count) {
                        throw 'The document fields changed during the update.'
                    }
                    $tx.Commit()
                } catch { $tx.Rollback(); throw } finally { $cmd.Dispose() }
            } finally { $jet.Dispose() }
            return @{}
        }
        { $_ -in 'save-page-rotation','save-sticky-note','delete-sticky-note','save-highlight' } {
            $document = $positionDocument
            $stickyNote = $_ -in 'save-sticky-note','delete-sticky-note'
            if (($stickyNote -or $_ -eq 'save-highlight') -and $null -ne $Request.document -and
                (-not $document -or $Request.document -isnot [int] -or $document.document -ne $Request.document)) {
                throw [ArgumentException]::new($(if ($stickyNote) { 'This document changed. Reopen the sticky note before editing it.' }
                    else { 'This document changed. Refresh the batch before editing the highlight.' }))
            }
            $scanId = [string]$Request.scan_id
            $frame = $Request.frame
            $key = "${scanId}:$frame"
            $image = $scanPaths[$scanId]
            if (-not $document -or -not $image -or $frame -isnot [int] -or $frame -lt 0 -or
                $(if ($document.page_group) { $key -cnotin $document.page_group } else { $image -cnotin $document.images })) {
                throw [ArgumentException]::new('Choose a valid page in the current document.')
            }
            Add-Type -AssemblyName System.Drawing
            $scan = [Drawing.Image]::FromFile($image)
            try {
                if ($frame -ge $scan.GetFrameCount([Drawing.Imaging.FrameDimension]::Page)) {
                    throw [ArgumentException]::new('Choose an existing TIFF frame.')
                }
                $null = $scan.SelectActiveFrame([Drawing.Imaging.FrameDimension]::Page, $frame)
                $scanWidth, $scanHeight = $scan.Width, $scan.Height
            } finally { $scan.Dispose() }
            $pageKey = '{0}:{1}' -f [IO.Path]::GetFileName($image),$frame
            if ($stickyNote) {
                $text = $Request.text
                if ($_ -eq 'save-sticky-note' -and ($text -isnot [string] -or [string]::IsNullOrWhiteSpace($text) -or
                    $text.Length -gt 255 -or $text -match '[\x00-\x08\x0B-\x1F\x7F]')) {
                    throw [ArgumentException]::new('Enter a sticky note of up to 255 characters.')
                }
                $previous = [string]$document.scan_notes[$pageKey]
                if ($Request.previous -isnot [string] -or $previous -cne $Request.previous) {
                    throw [ArgumentException]::new('The saved sticky note changed. Refresh the batch before editing it.')
                }
                if ($_ -eq 'delete-sticky-note') {
                    if (-not $previous) {
                        throw [ArgumentException]::new('There is no saved sticky note on this page.')
                    }
                    Remove-ScanNote $work $scanId $frame $previous
                } elseif ($previous -cne $text) { Write-ScanNote $work $scanId $frame $text $previous }
                return @{}
            }
            if ($_ -eq 'save-highlight') {
                $box = $Request.box
                if ($null -ne $box -and ($box -isnot [array] -or $box.Count -ne 4 -or
                    @($box | Where-Object { $_ -isnot [int] }).Count -or
                    $box[0] -lt 0 -or $box[1] -lt 0 -or $box[2] -le $box[0] -or $box[3] -le $box[1] -or
                    $box[2] -gt $scanWidth -or $box[3] -gt $scanHeight)) {
                    throw [ArgumentException]::new('Draw the highlight inside the scan page.')
                }
                $previous = $document.scan_highlights[$pageKey]
                if (($previous -join ',') -cne ($Request.previous -join ',')) {
                    throw [ArgumentException]::new('The saved highlight changed. Refresh the batch before editing it.')
                }
                if ($null -eq $box -and -not $previous) {
                    throw [ArgumentException]::new('There is no saved highlight on this page.')
                }
                if (($previous -join ',') -cne ($box -join ',')) { Write-ScanHighlight $work $scanId $frame $box $previous }
                return @{}
            }
            if ($Request.turns -isnot [int] -or $Request.turns -notin 0,1,2,3) {
                throw [ArgumentException]::new('Choose a valid page in the current document.')
            }
            $previous = [int]$document.page_rotations[$pageKey]
            if ($Request.previous -isnot [int] -or $previous -ne $Request.previous) {
                throw [ArgumentException]::new('The saved rotation changed. Refresh the batch before editing it.')
            }
            if ($previous -ne $Request.turns) { Write-ScanRotation $work $scanId $frame $Request.turns $previous }
            return @{}
        }
        { $_ -in 'regroup-pages','split-document','merge-document' } {
            if ([string]$pageOrders[0] -cne [string]$Request.previous_groups) {
                throw [ArgumentException]::new('The grouping changed. Reopen the batch before changing documents.')
            }
            $mergePosition = 0
            if ($_ -eq 'merge-document') {
                $mergePosition = $Request.position
                if ($mergePosition -isnot [int] -or $mergePosition -lt 2 -or $mergePosition -gt $documents.Count) {
                    throw [ArgumentException]::new('Choose a document with a previous document to merge into.')
                }
            }
            $scanFrames = @{}
            Add-Type -AssemblyName System.Drawing
            $expected = @(foreach ($scanId in $scanPaths.Keys) {
                $scan = [Drawing.Image]::FromFile($scanPaths[$scanId])
                try {
                    $count = $scan.GetFrameCount([Drawing.Imaging.FrameDimension]::Page)
                    $scanFrames[$scanId] = @(for ($i = 0; $i -lt $count; $i++) { "${scanId}:$i" })
                    $scanFrames[$scanId]
                } finally { $scan.Dispose() }
            })
            $groups = @($Request.groups)
            $documentOrder = @($documents | ForEach-Object document)
            if ($_ -eq 'regroup-pages' -and $null -ne $Request.document_order) {
                $requestedOrder = @($Request.document_order)
                if (@($requestedOrder | Where-Object { $_ -isnot [int] }).Count -or
                    (($requestedOrder | Sort-Object) -join ',') -cne (($documentOrder | Sort-Object) -join ',')) {
                    throw [ArgumentException]::new('The order must include every current document exactly once.')
                }
                $documentOrder = $requestedOrder
            }
            if ($mergePosition) {
                # Read the current order from Jet, including batches with only
                # per-document ordering. The caller supplies only the selection.
                $groups = @(foreach ($document in $documents) {
                    if ($document.page_group) { ,@($document.page_group); continue }
                    $pages = @(foreach ($scanId in $document.scan_ids) { $scanFrames[[string]$scanId] })
                    if ($document.page_order) { $pages = @($pages[$document.page_order]) }
                    ,$pages
                })
            }
            if ($groups.Count -ne $documents.Count -or @($groups | Where-Object { -not $_ -or $_ -isnot [array] }).Count) {
                throw [ArgumentException]::new('Each document must keep at least one page.')
            }
            $actual = @(foreach ($group in $groups) { $group })
            if ((($actual | Sort-Object) -join ',') -cne (($expected | Sort-Object) -join ',')) {
                throw [ArgumentException]::new('The grouping must include every scan page exactly once.')
            }
            $split = $null
            if ($_ -eq 'split-document') {
                $source = $documents | Where-Object position -eq $Request.position
                $at = $Request.split_at
                if (-not $source -or $at -isnot [int] -or $at -lt 1 -or
                    $at -ge $groups[$source.position-1].Count) {
                    throw [ArgumentException]::new('Choose a page after the first page to split the document.')
                }
                $split = @{document=1+($rows.IDDoc | Measure-Object -Maximum).Maximum;
                           record=1+($rows.RecNum | Measure-Object -Maximum).Maximum;
                           sourceRecord=$source.recnum; sourceDocument=$source.document; fieldCount=$documentFields.Count}
            }
            $sections = @(for ($i=0; $i -lt $documents.Count; $i++) {
                if ($mergePosition -and $i -eq ($mergePosition-1)) { continue }
                $docId = $documentOrder[$i]
                $pagesToSave = $groups[$i]
                if ($mergePosition -and $i -eq ($mergePosition-2)) {
                    $pagesToSave += $groups[$i+1]
                }
                if ($split -and $docId -eq $split.sourceDocument) {
                    '{0}={1}' -f $docId, ($pagesToSave[0..($at-1)] -join ',')
                    '{0}={1}' -f $split.document, ($pagesToSave[$at..($pagesToSave.Count-1)] -join ',')
                } else {
                    '{0}={1}' -f $docId, ($pagesToSave -join ',')
                }
            })
            Write-PageOrder $work 0 ($sections -join ';') ([bool]$pageOrders[0]) $split
            return @{document=$(if ($split) { $split.document })}
        }
        'reorder-pages' {
            $document = $documents | Where-Object position -eq $Request.position
            $order = @($Request.order)
            if ($savedGroups -or -not $document -or $order.Count -lt 2 -or $order.Count -gt 10000 -or
                @($order | Where-Object { $_ -isnot [int] }).Count -or
                (($order | Sort-Object) -join ',') -cne ((0..($order.Count-1)) -join ',') -or
                ($document.page_order -and $document.page_order.Count -ne $order.Count)) {
                throw [ArgumentException]::new('Select a valid page order for this document.')
            }
            if (($document.page_order -join ',') -cne ($Request.previous_order -join ',')) {
                throw [ArgumentException]::new('The page order changed. Reopen the batch to see the current order.')
            }
            Write-PageOrder $work $document.document ($order -join ',') ([bool]$document.page_order)
            return @{page_order=$order}
        }
        { $_ -in 'read','published' } {
            $corrections = Read-OcrCorrections $data
            foreach ($document in $documents) {
                if ($corrections.ContainsKey($document.document)) {
                    $document['ocr_corrections'] = $corrections[$document.document].ToArray()
                }
            }
            $ocrRerun = if (Test-Path -LiteralPath $rerunPath) {
                Assert-LocalItem $rerunPath
                [IO.File]::ReadAllText($rerunPath, [Text.Encoding]::UTF8)
            } else { '' }
            $importOcrFile = Join-Path $directory 'ocr-import-scans.json'
            $importOcr = if ($ocrImported -and -not $ocrRerun -and (Test-Path -LiteralPath $importOcrFile)) {
                Assert-LocalItem $importOcrFile
                [IO.File]::ReadAllText($importOcrFile, [Text.Encoding]::UTF8)
            }
            $confirmed = @($documents | Where-Object { $_.status -in 0,99 }).Count  # a deleted document needs no review
            $next = $activeDocuments | Where-Object status -ne 0 | Select-Object -First 1
            if (-not $next) { $next = $activeDocuments[-1] }
            return @{batch=@{id=[int]$id; name=$batch.Name; job=$batch.job_name; state=$phase; sql_state=$batch.Status; application_id=$batch.IDApplication;
                process_id=$batch.IDProcess; position=$next.position; total=$documents.Count; confirmed=$confirmed;
                locked=[bool]($batch.LockUser -or $batch.LockStation); editable=$owned; resumable=$unlockedActive;
                assignee=$batch.DestUser; site_line=$batch.DestLine;
                scripted=$scripted; grouping=[string]$pageOrders[0];
                hooks=[bool]($pre -or $post); picker=$picker; lookup_fill=$fill; can_mark_reference_error=($demo -and $fill);
                reference_errors=$referenceErrors; customer_review=($batch.application_name -ceq 'Customer correspondence fixture')}; documents=$documents;
                scan_paths=$scanPaths; ocr_rerun=$ocrRerun; ocr_import=$importOcr}
        }
        { $_ -in 'open','reopen' } {
            if ($null -ne $Request.picker_version) {
                $profileId = Get-ValidationProfileId $Request.picker_profile_id
                if ($_ -ne 'open' -or $Request.picker_version -cne $batch.review_version -or -not $processId -or
                    -not (Read-ValidationQueue $id $profileId $Request.review_login | Where-Object process_id -eq $processId)) {
                    throw [ArgumentException]::new('This batch changed or is no longer eligible. Refresh the batch picker.')
                }
            }
            if ($_ -eq 'open' -and $owned) { return @{review_version=$batch.review_version} }
            $canAcquire = if ($_ -eq 'reopen') { $phase -eq 'DONE' }
                          else { $resumeWorking -or $batch.Status -in @($batch.StartStatus,$batch.EndInt) }
            if (-not $canAcquire -or $batch.LockUser -or $batch.LockStation) {
                throw [ArgumentException]::new('This batch is unavailable or locked.')
            }
            if ($batch.DestUser -or $batch.DestLine -or $null -ne $Request.picker_version) {
                $login = $Request.review_login
                if ($null -eq $login) {
                    $credentials = Get-Content -LiteralPath (Join-Path $local 'fixture/credentials.json') -Raw | ConvertFrom-Json
                    $login = @{username=$credentials.app_user; password=$credentials.app_password}
                }
                $valid = $login.username -is [string] -and (-not $batch.DestUser -or $login.username -eq $batch.DestUser) -and
                    $login.password -is [string] -and $login.password.Length -in (1..255)
                if ($valid) {
                    $eligible = @(Find-FixtureReviewers $batch.IDApplication $login.username $true $login.password $batch.DestLine)
                    $valid = $eligible.Count -eq 1
                }
                if (-not $valid) {
                    return @{assignment_required=$true; assignee=[string]$batch.DestUser}
                }
                $operator = [string]$eligible[0].UserName
            }
            if (-not $resumeWorking) { Copy-Item -LiteralPath $server -Destination $work -Force }
            $parameters = @{state=$batch.Exe; owner=$operator; station=$station; id=$id}
            $cmd = New-Command @'
UPDATE dbo.Batches SET Status=@state,LockUser=@owner,LockStation=@station
WHERE IDBatch=@id;
SELECT sys.fn_varbintohexstr(CONVERT(varbinary(max),RowVersion)) FROM dbo.Batches WHERE IDBatch=@id;
'@ $parameters
            try { return @{review_version=[string]$cmd.ExecuteScalar()} } finally { $cmd.Dispose() }
        }
        'approve-missing' {
            $row = $documents | Where-Object position -eq ([int]$Request.position)
            $target = $row.fields | Where-Object name -CEQ 'REFERENCE'
            if (-not $row -or -not $target -or $target.ocr_status -notin 2,3 -or $target.value -cne '') {
                throw [ArgumentException]::new('Only a reference explicitly marked missing and left blank can be approved as missing.')
            }
            $jet = Open-Jet $work $true
            try {
                $cmd = $jet.CreateCommand()
                $cmd.CommandText = "UPDATE [Data] SET Status=0,OCRStatus=3,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=? AND FieldValue='' AND OCRStatus IN (2,3)"
                $null = $cmd.Parameters.AddWithValue('user',$operator)
                $null = $cmd.Parameters.AddWithValue('rec',[int]$row.recnum)
                $null = $cmd.Parameters.AddWithValue('doc',[int]$row.document)
                $null = $cmd.Parameters.AddWithValue('field',[int]$target.id)
                if ($cmd.ExecuteNonQuery() -ne 1) { throw 'The missing-reference approval did not match exactly one field.' }
            } finally { $jet.Dispose() }
            return @{}
        }
        'mark-reference-error' {
            $row = $documents | Where-Object position -eq ([int]$Request.position)
            $target = $row.fields | Where-Object name -CEQ 'REFERENCE'
            if (-not ($demo -and $fill -and $target) -or $Request.value -isnot [string] -or
                $Request.value -cnotmatch '\A[0-9]{4}\z') {
                throw [ArgumentException]::new('Enter the four-digit unmatched reference for this delivery note.')
            }
            $check = New-Command 'SELECT 1 FROM dbo.ReaStandaloneFillResults WHERE Code=@code' @{code=$Request.value}
            try {
                if ($check.ExecuteScalar() -eq 1) {
                    throw [ArgumentException]::new('This reference has a lookup match. Use Find and fill to confirm it.')
                }
            } finally { $check.Dispose() }
            $jet = Open-Jet $work $true
            try {
                $cmd = $jet.CreateCommand()
                $cmd.CommandText = 'UPDATE [Data] SET FieldValue=?,Status=-1,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=?'
                $null = $cmd.Parameters.AddWithValue('value',[string]$Request.value)
                $null = $cmd.Parameters.AddWithValue('user',$operator)
                $null = $cmd.Parameters.AddWithValue('rec',[int]$row.recnum)
                $null = $cmd.Parameters.AddWithValue('doc',[int]$row.document)
                $null = $cmd.Parameters.AddWithValue('field',[int]$target.id)
                try {
                    if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Expected exactly one reference field for the review error.' }
                } finally { $cmd.Dispose() }
            } finally { $jet.Dispose() }
            return @{}
        }
        'confirm' {
            if ($Request.value -isnot [string]) { throw [ArgumentException]::new('Enter a field value.') }
            $value = [string]$Request.value
            $message = Get-HookMessage $pre $value
            $row = $documents | Where-Object position -eq ([int]$Request.position)
            if (-not $row) { throw [ArgumentException]::new('Document position is invalid.') }
            if ($multi -and $null -eq $Request.field_id) {
                throw [ArgumentException]::new('Choose a field to confirm.')
            }
            $targetId = if ($null -eq $Request.field_id) { $fields[0].IDField } else { [int]$Request.field_id }
            $target = $row.fields | Where-Object id -eq $targetId
            if (-not $target) { throw [ArgumentException]::new('That field is not available on this document.') }
            if ($target.name -ceq 'REFERENCE' -and $target.ocr_status -in 2,3) {
                return @{error='Reference missing on this document. A number cannot be confirmed; use the missing-reference review action.'; field_message=''}
            }
            $fillsRow = $fill -and $target.name -ceq 'REFERENCE'
            if ($picker -or $fillsRow) {
                if (-not [regex]::IsMatch($value, '\A[0-9]{1,4}\z')) {
                    return @{error='Enter one to four digits to search for a reference.'; field_message=$message}
                }
                $lookupSql = if ($fillsRow) {
                    'SELECT Code AS code, BoxCode AS box_code, Description AS description FROM dbo.ReaStandaloneFillResults WHERE Code LIKE @prefix ORDER BY Code'
                } else {
                    'SELECT Code AS code, Description AS description FROM dbo.ReaStandaloneLookupResults WHERE Code LIKE @prefix ORDER BY Code'
                }
                $choices = @(Read-Rows (New-Command $lookupSql @{prefix=($value + '%')}))
                if (-not $choices.Count) {
                    return @{error='No matching references. Check the digits and try again.'; field_message=$message}
                }
                if ($Request.selection) {
                    $selected = $choices | Where-Object code -ceq ([string]$Request.selection)
                    if (-not $selected) {
                        return @{error='That result is no longer available. Search again.'; field_message=$message}
                    }
                    if ($fillsRow -and $Request.selection_box -cne $selected.box_code) {
                        return @{error='That result changed. Search again to review the new box code.'; field_message=$message}
                    }
                } elseif ($choices.Count -gt 1) {
                    return @{choices=$choices}
                } else {
                    $selected = $choices[0]
                }
                $value = [string]$selected.code
            }
            $customerRow = $null
            if ($customerLookupField -and $target.id -eq $customerLookupField.IDField -and $value -cne '') {
                if (-not (Test-PlainFixtureText $value $target.text_max_length)) {
                    return @{error=('Enter a lookup barcode on one line (maximum {0} characters).' -f $target.text_max_length); field_message=$message}
                }
                $columns = ($customerLookupColumns.Values | ForEach-Object { "[$_]" }) -join ','
                $lookupRows = @(Read-Rows (New-Command "SELECT $columns FROM dbo.ReaStandaloneCustomerLookup WHERE LookupBarcode=@barcode ORDER BY CustomerCode" @{barcode=$value}))
                $choices = @(foreach ($match in $lookupRows) {
                    $version = ($customerLookupColumns.Values | ForEach-Object { [string]$match.$_ }) -join [char]31
                    @{code=[string]$match.CustomerCode; description=('{0}, {1} {2}' -f $match.CustomerName,$match.PostalCode,$match.City);
                      version=$version; row=$match}
                })
                if (-not $choices.Count) {
                    return @{error='No customer matches this lookup barcode. Entered values were kept.'; field_message=$message}
                }
                if ($Request.selection) {
                    $chosen = $choices | Where-Object code -ceq ([string]$Request.selection)
                    if (-not $chosen) {
                        return @{error='That customer is no longer available for this barcode. Search again.'; field_message=$message}
                    }
                    if ($Request.selection_version -cne $chosen.version) {
                        return @{error='That customer changed. Search again to review the new values.'; field_message=$message}
                    }
                } elseif ($choices.Count -gt 1) {
                    return @{choices=@($choices | ForEach-Object {
                        @{code=$_.code; description=$_.description; version=$_.version; details=$_.row}
                    })}
                } else {
                    $chosen = $choices[0]
                }
                $customerRow = $chosen.row
            }
            $blankOptional = -not $target.required -and $value -ceq ''
            if ($blankOptional) {
                # Keep the same Jet write path when clearing a saved optional value.
            } elseif ($target.dependent_list) {
                if ($value -cnotin $target.options) {
                    return @{error='Confirm the parent field and choose an available subtype.'; field_message=$message}
                }
            } elseif ($target.options) {
                if ($value -cnotin $target.options) {
                    return @{error='Choose a value from the configured list.'; field_message=$message}
                }
            } elseif ($target.date_format) {
                $parsedDate = [datetime]::MinValue
                $culture = if ($target.date_format -ceq 'ddMMyy') { [Globalization.CultureInfo]::GetCultureInfo('it-IT') }
                           else { [Globalization.CultureInfo]::InvariantCulture }
                if ($value.Length -ne $target.date_format.Length -or -not [datetime]::TryParseExact(
                    $value, $target.date_format, $culture,
                    [Globalization.DateTimeStyles]::None, [ref]$parsedDate)) {
                    return @{error=('Enter a valid date in {0} format.' -f $target.date_format.ToUpperInvariant()); field_message=$message}
                }
            } elseif ($target.text_max_length) {
                if (-not (Test-PlainFixtureText $value $target.text_max_length)) {
                    $textKind = if ($target.required) { 'required ' } else { '' }
                    return @{error=('Enter {0}text on one line (maximum {1} characters).' -f $textKind,$target.text_max_length); field_message=$message}
                }
            } elseif ($target.barcode_target) {
                if (-not [regex]::IsMatch($value, '\A(?:[0-9]{12}|[0-9]{20})\z')) {
                    return @{error='Enter a complete barcode of exactly 12 or 20 digits.'; field_message=$message}
                }
            } elseif ($target.number_format) {
                $format = $target.number_format
                $pattern = '\A[0-9]+'
                $hint = 'Enter a whole number using digits 0-9.'
                if ($format.decimals) {
                    $pattern += '(?:' + [regex]::Escape($format.separator) + '[0-9]{1,' + $format.decimals + '})?'
                    $hint = "Enter a number with up to $($format.decimals) decimal places using '$($format.separator)'."
                }
                if ($value.Length -gt $target.digits) {
                    return @{error="Enter a number of at most $($target.digits) characters."; field_message=$message}
                }
                if (-not [regex]::IsMatch($value, $pattern + '\z')) {
                    return @{error=$hint; field_message=$message}
                }
                if ($format.fixed_length) {
                    if ($format.zero_pad) { $value = $value.PadLeft($format.fixed_length, [char]'0') }
                    if ($value.Length -ne $format.fixed_length) {
                        return @{error="Enter a number with exactly $($format.fixed_length) digits."; field_message=$message}
                    }
                }
            } elseif (-not [regex]::IsMatch($value, '\A[0-9]{' + $target.digits + '}\z')) {
                $errorText = if ($target.name -eq 'BOX_CODE') { 'Box code must contain exactly three digits (0–9).' }
                             else { 'Reference must contain exactly four digits (0–9).' }
                return @{error=$errorText; field_message=$message}
            }
            if ($scripted) {
                $check = New-Command 'SELECT 1 FROM dbo.ReaStandaloneBlockedReferenceCodes WHERE Code=@code' @{code=[string]$Request.value}
                if ($check.ExecuteScalar() -eq 1) {
                    return @{error='Reference is blocked by the SQL lookup rule.'; field_message=$message}
                }
            }
            if ($post) { $message = Get-HookMessage $post $value }
            $referenceCheck = $Request.reference_check
            if ($null -ne $referenceCheck -and
                ($target.name -cne 'REFERENCE' -or $target.status -ne 0 -or
                 $referenceCheck.value -cne $target.value -or $referenceCheck.mismatch -isnot [bool])) {
                throw [ArgumentException]::new('The confirmed reference changed. Reopen the batch before confirming again.')
            }
            $recordCorrection = $null -ne $referenceCheck -and $referenceCheck.mismatch -and $target.value -cne $value
            if ($recordCorrection) {
                if ($null -eq $Request.correction_reason) { return @{reason_required=$true} }
                $reason = ([string]$Request.correction_reason).Trim()
                if ($Request.correction_reason -isnot [string] -or -not $reason -or
                    $reason.Length -gt 255 -or $reason -match '[\x00-\x1F\x7F]') {
                    return @{error='Enter a correction reason of 1 to 255 characters on one line.'; field_message=$message}
                }
            }
            $updates = @(@{field=$target; value=$value; status=0})
            if ($dependentList -and $target.id -eq $dependentList.parent_id) {
                $child = $row.fields | Where-Object id -eq $dependentList.child_id
                if ($child.value -cnotin $dependentList.choices[$value] -and $child.value -cne '') {
                    $updates += @{field=$child; value=''; status=1}
                }
            }
            if ($customerRow) {
                foreach ($mapped in $customerLookupColumns.GetEnumerator()) {
                    $mappedField = $row.fields | Where-Object name -CEQ $mapped.Key
                    $mappedValue = [string]$customerRow.($mapped.Value)
                    if ($mappedValue -cne '' -and -not (Test-PlainFixtureText $mappedValue $mappedField.text_max_length)) {
                        return @{error="The customer row has an invalid $($mappedField.label). No fields were saved."; field_message=$message}
                    }
                    $updates += @{field=$mappedField; value=$mappedValue; status=0}
                }
            }
            if ($fillsRow) {
                $boxField = $row.fields | Where-Object name -CEQ 'BOX_CODE'
                $boxValue = [string]$selected.box_code
                if (-not [regex]::IsMatch($boxValue, '\A[0-9]{3}\z')) {
                    return @{error='The lookup row has an invalid box code. No fields were saved.'; field_message=$message}
                }
                $updates += @{field=$boxField; value=$boxValue; status=0}
            }
            if ($target.barcode_target) {
                $destination = @($row.fields | Where-Object id -eq $target.barcode_target)
                $derived = if ($value.Length -eq 20) { $value.Substring(3,17) } else { $value }
                if ($destination.Count -ne 1 -or -not (Test-PlainFixtureText $derived $destination[0].text_max_length)) {
                    return @{error='The derived barcode is invalid. No fields were saved.'; field_message=$message}
                }
                # Unlike the vendor's UI-only assignment, stage the value durably as
                # pending. Changing a source must never silently approve new output.
                $status = if ($destination[0].value -ceq $derived) { $destination[0].status } else { 1 }
                $updates += @{field=$destination[0]; value=$derived; status=$status}
            }
            $destinations = if (-not $blankOptional) { $target.setright_targets }
            foreach ($destinationId in $destinations) {
                # The ordinary confirmation already saves a self-target and its normalized input.
                if ($destinationId -eq $target.id) { continue }
                $destination = $row.fields | Where-Object id -eq $destinationId
                $draft = if ($null -ne $Request.setright_drafts) {
                    $Request.setright_drafts.PSObject.Properties[[string]$destinationId]
                }
                $destinationValue = if ($null -ne $draft) { $draft.Value } else { $destination.value }
                $digits = $destination.number_format.fixed_length
                if ($destinationValue -isnot [string] -or
                    -not [regex]::IsMatch($destinationValue, ('\A[0-9]{{{0}}}\z' -f $digits))) {
                    return @{error="Enter exactly $digits digits for $($destination.label) before confirming this field."; field_message=$message}
                }
                $status = if ($destination.batch_field) { $destination.status } else { 0 }
                $updates += @{field=$destination; value=$destinationValue; status=$status}
            }
            $jet = Open-Jet $work $true
            try {
                $cmd = $jet.CreateCommand()
                if ($recordCorrection) { Ensure-OcrCorrectionMetadata $jet $cmd }
                $cmd.CommandText = 'UPDATE [Data] SET FieldValue=?,Status=?,ModUser=? WHERE RecNum=? AND IDDoc=? AND IDField=?'
                $valueParameter = $cmd.Parameters.AddWithValue('value',$value)
                $statusParameter = $cmd.Parameters.AddWithValue('status',[int]0)
                $null = $cmd.Parameters.AddWithValue('user',$operator)
                $recordParameter = $cmd.Parameters.AddWithValue('rec',[int]$row.recnum)
                $documentParameter = $cmd.Parameters.AddWithValue('doc',[int]$row.document)
                $idParameter = $cmd.Parameters.AddWithValue('field',[int]$target.id)
                $jetTx = $jet.BeginTransaction()
                $cmd.Transaction = $jetTx
                try {
                    foreach ($update in $updates) {
                        $valueParameter.Value = $update.value
                        $statusParameter.Value = [int]$update.status
                        $recordParameter.Value = if ($update.field.batch_field) { 0 } else { [int]$row.recnum }
                        $documentParameter.Value = if ($update.field.batch_field) { 0 } else { [int]$row.document }
                        $idParameter.Value = [int]$update.field.id
                        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Jet update did not match exactly one field.' }
                    }
                    if ($recordCorrection) {
                        $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
                        try { $correctedBy = $identity.Name } finally { $identity.Dispose() }
                        if ([string]::IsNullOrWhiteSpace($correctedBy)) { throw 'Could not identify the Windows account.' }
                        $cmd.Parameters.Clear()
                        $cmd.CommandText = 'INSERT INTO [StandaloneOcrCorrection] (IDDoc,PreviousReference,NewReference,CorrectedBy,CorrectedUtc,CorrectionReason) VALUES (?,?,?,?,?,?)'
                        $null = $cmd.Parameters.AddWithValue('doc',[int]$row.document)
                        $null = $cmd.Parameters.AddWithValue('previous',$target.value)
                        $null = $cmd.Parameters.AddWithValue('current',$value)
                        $null = $cmd.Parameters.AddWithValue('correctedBy',$correctedBy)
                        $cmd.Parameters.Add('correctedUtc',[Data.OleDb.OleDbType]::Date).Value = [DateTime]::UtcNow
                        $null = $cmd.Parameters.AddWithValue('correctionReason',$reason)
                        if ($cmd.ExecuteNonQuery() -ne 1) { throw 'Could not save the OCR correction history.' }
                    }
                    $jetTx.Commit()
                } finally { $jetTx.Dispose(); $cmd.Dispose() }
            } finally { $jet.Dispose() }
            return @{field_message=$message}
        }
        { $_ -in 'pause','finish' } {
            if ($_ -eq 'finish' -and ($activeDocuments | Where-Object status -ne 0)) {
                throw [ArgumentException]::new('Confirm every document before completing the batch.')
            }
            $withErrors = $_ -eq 'finish' -and $demo -and $referenceErrors -gt 0
            $state = if ($_ -eq 'pause') { $batch.EndInt } elseif ($withErrors) { $batch.EndErr } else { $batch.EndCor }
            $publication = Join-Path $directory ([Guid]::NewGuid().ToString('N'))
            $monitorPublication.published = $server
            $monitorPublication.staged = "$publication.pending"
            $monitorPublication.backup = "$publication.backup.mdb"
            Copy-Item -LiteralPath $work -Destination $monitorPublication.staged
            [IO.File]::Replace($monitorPublication.staged, $server, $monitorPublication.backup)
            $parameters = @{state=$state; owner=$operator; station=$station; id=$id; count=$documents.Count}
            $cmd = New-Command "UPDATE dbo.Batches SET Status=@state,NDoc=@count,LockUser=N'',LockStation=N'',ModDate=GETDATE(),ModUser=@owner,ModStation=@station WHERE IDBatch=@id" $parameters
            if ($cmd.ExecuteNonQuery() -ne 1) { throw 'The review publication did not update exactly one batch.' }
            # NDoc keeps every document like the original; NDocDel counts deleted ones where the schema has it.
            $cmd = New-Command @'
IF COL_LENGTH(N'dbo.Batches', N'NDocDel') IS NOT NULL
    EXEC sp_executesql N'UPDATE dbo.Batches SET NDocDel=@deleted WHERE IDBatch=@id', N'@deleted int, @id nvarchar(50)', @deleted, @id;
'@ @{deleted=($documents.Count - $activeDocuments.Count); id=[string]$id}
            $null = $cmd.ExecuteNonQuery()
            return @{with_errors=[bool]$withErrors; sql_state=$state}
        }
        default { throw [ArgumentException]::new('Unknown legacy batch operation.') }
    }
}

function Invoke-FixtureRequest([string]$RequestJson) {
try {
    if ([Environment]::Is64BitProcess) { throw 'Jet requires 32-bit PowerShell.' }
    $request = $RequestJson | ConvertFrom-Json
    $id = [string]$request.id
    $withoutBatch = $request.action -in 'validation-profiles','validation-queue','monitor-statistics','monitor-production','monitor-list','monitor-export-batches','monitor-stations','monitor-users','monitor-sessions','monitor-storici','monitor-zip-intake','record-zip-intake'
    if ((-not $withoutBatch -and $id -notmatch '^[1-9][0-9]{7}$' -and
         -not ($request.action -in 'monitor-batch','monitor-batch-folder','monitor-processing-log','monitor-job','monitor-status-history','monitor-batch-history' -and $id -eq '1001')) -or $request.action -notin 'validation-profiles','validation-queue','monitor-statistics','monitor-production','monitor-list','monitor-export-batches','monitor-stations','monitor-users','monitor-sessions','monitor-storici','monitor-batch','monitor-batch-folder','monitor-processing-log','monitor-job','monitor-status-history','monitor-batch-history','monitor-set-priority','monitor-edit-field','monitor-set-status','monitor-status-options','monitor-unlock','monitor-assign','monitor-route','monitor-routing-options','monitor-reviewers','monitor-zip-intake','record-zip-intake','create','create-scripted','create-hooks','create-workflow','create-picker','create-multi','create-fill','create-grouped','create-fields','create-field-scopes','create-text-fields','create-optional-fields','create-dependent-list','create-numeric-fields','create-numeric-codes','create-compact-dates','create-setright','create-barcode-fields','create-demo-review','create-customer-review','import-tiff-folder','read','published','open','reopen','confirm','approve-missing','mark-reference-error','pause','finish','save-page-rotation','save-sticky-note','delete-sticky-note','save-highlight','reorder-pages','regroup-pages','split-document','merge-document','delete-document','restore-document','record-export','record-ocr-rerun') {
        throw [ArgumentException]::new('Invalid legacy fixture request.')
    }
    $defaultProcess = 'REA Validation'
    $processName = if ($null -eq $request.process_name) { $defaultProcess } else { [string]$request.process_name }
    $processId = 0
    if ([string]::IsNullOrWhiteSpace($processName) -or $processName.Length -gt 128 -or
        ($null -ne $request.process_id -and (-not [int]::TryParse([string]$request.process_id,[ref]$processId) -or $processId -le 0))) {
        throw [ArgumentException]::new('Provide a nonempty process name and an optional positive process ID.')
    }
    $root = Split-Path -Parent $PSScriptRoot
    $local = Join-Path $root '.local'
    Assert-LocalItem $local
    Assert-LocalItem (Join-Path $local 'documents')
    $sourceDir = Join-Path $local 'documents\1001'
    $copies = Join-Path $local 'legacy-validation'
    if (-not $withoutBatch -and $request.action -notin 'monitor-batch','monitor-batch-folder','monitor-processing-log','monitor-job','monitor-status-history','monitor-batch-history','monitor-status-options') {
        $null = New-Item -ItemType Directory -Path $copies -Force
    }
    if (Test-Path -LiteralPath $copies) { Assert-LocalItem $copies }
    $directory = Join-Path $copies $id
    $marker = 'Optimo standalone legacy fixture copy of batch 1001'
    $importMarker = 'Optimo standalone legacy TIFF folder import'
    $ocrImportMarker = 'Optimo standalone legacy TIFF folder import with OCR'
    $lookupRule = 'SCRIPTSQL~SQLSERVER~~SELECT Code FROM dbo.ReaStandaloneBlockedReferenceCodes WHERE Code=''{REFERENCE}''~EXISTS'
    $pickerRule = 'SQLSERVER~~dbo.ReaStandaloneLookupResults~Code~LIKE'
    $fillRule = 'SQLSERVER~~dbo.ReaStandaloneFillResults~Code~LIKE'
    $fillMapping = 'BOX_CODE=GETTABLE(0,"BoxCode")'
    # This fixture uses '=' for exact match. The original SQLSERVER lookup spells its equality mode EXACT.
    $customerLookupRule = 'SQLSERVER~~dbo.ReaStandaloneCustomerLookup~LookupBarcode~='
    $customerLookupColumns = [ordered]@{CUSTOMER_CODE='CustomerCode'; CUSTOMER_NAME='CustomerName'; CONTACT_NAME='ContactName';
        TAX_ID='TaxId'; STREET_ADDRESS='StreetAddress'; CITY='City'; PROVINCE='Province'; POSTAL_CODE='PostalCode';
        INTERNAL_CUSTOMER_ID='InternalCustomerId'}
    $customerLookupMapping = (@($customerLookupColumns.GetEnumerator() | ForEach-Object { '{0}=GETTABLE(0,"{1}")' -f $_.Key,$_.Value }) -join '~')
    $operator = 'Optimo Legacy Fixture'
    $station = [Environment]::MachineName
    $connection = New-FixtureSqlConnection -Database CoreReaDvFixture
    $connection.Open()
    $transaction = $connection.BeginTransaction()
    $monitorPublication = @{}
    try {
        $cmd = New-Command "SELECT Value FROM dbo.ReaDocumentFixture WHERE Name=N'Owner'"
        if ($cmd.ExecuteScalar() -ne 'optimocore synthetic document test') { throw 'Wrong fixture marker.' }
        $result = Invoke-Batch $request
        $transaction.Commit()
        $monitorPublication.Clear()
        @{result=$result} | ConvertTo-Json -Compress -Depth 9
    } catch {
        Undo-MonitorFieldPublication $monitorPublication
        throw
    } finally { $transaction.Dispose(); $connection.Dispose() }
} catch [ArgumentException] {
    $message = if ($_.InvocationInfo.Line.TrimStart().StartsWith('throw [ArgumentException]::new(')) {
        $_.Exception.Message
    } else {
        'The isolated SQL Server or Jet provider rejected a batch operation.'
    }
    @{error=$message} | ConvertTo-Json -Compress
} catch {
    # Provider errors may contain file paths or database settings.
    @{error='Cannot access the isolated SQL Server or Jet batch. Check that the marked fixture is running and the batch files are available.';
      diagnostic=@{line=$_.InvocationInfo.ScriptLineNumber; type=$_.Exception.GetBaseException().GetType().Name;
                   number=$_.Exception.GetBaseException().Number}} | ConvertTo-Json -Compress
}
}

if ($Serve) {
    while ($null -ne ($requestLine = [Console]::ReadLine())) {
        Invoke-FixtureRequest $requestLine
    }
} else {
    Invoke-FixtureRequest ([Console]::In.ReadToEnd())
}
