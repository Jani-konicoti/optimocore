"""Document IDs from CodeReader's ordered filename|barcode output."""

from pathlib import Path

from datavalidation_app.store import WorkflowError


def read_document_ids(results, scans):
    try:
        rows = Path(results).read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeError) as error:
        raise WorkflowError('Choose a readable CodeReader results file.') from error
    if len(rows) != len(scans):
        raise WorkflowError('CodeReader results must contain one row per TIFF.')

    document_id = 1
    previous = ''
    document_ids = []
    for row, scan in zip(rows, scans, strict=True):
        columns = row.split('|', 2)
        if len(columns) < 2 or columns[0].casefold() != scan.name.casefold():
            raise WorkflowError(f'Expected a CodeReader row for {scan.name} in TIFF filename order.')
        barcode = columns[1]
        if document_ids and barcode and barcode != previous:
            document_id += 1
        document_ids.append(document_id)
        previous = barcode
    return document_ids
