"""Bounded import of text recognized by an upstream OCR stage, not an OCR engine."""

import csv
import re
from pathlib import Path

from datavalidation_app.store import WorkflowError


def read_reference_results(path, scans):
    """Read UTF-8 filename|recognized-reference rows; every result remains pending."""
    known = {scan.name.casefold() for scan in scans}
    results = {}
    source = Path(path)
    try:
        if source.is_symlink() or source.is_junction():
            raise WorkflowError('Choose an ordinary OCR results file, not a link.')
        with source.open(encoding='utf-8-sig', newline='') as stream:
            for number, row in enumerate(csv.reader(stream, delimiter='|', strict=True), 1):
                if not row:
                    continue
                if len(row) not in (2, 3) or (len(row) == 3 and row[2].strip() != 'missing'):
                    raise WorkflowError(f'OCR results row {number} must contain filename|reference or filename||missing.')
                name, raw = row[0].strip(), row[1].strip()
                missing = len(row) == 3
                if missing and raw:
                    raise WorkflowError(f'OCR results row {number} cannot supply a value for a missing reference.')
                key = name.casefold()
                if key not in known or key in results:
                    raise WorkflowError(f'OCR results row {number} names an unknown or duplicate TIFF.')
                if len(raw) > 255 or any(character in raw for character in '\r\n\x00'):
                    raise WorkflowError(f'OCR results row {number} has unsupported reference text.')
                results[key] = (raw, missing)
    except (OSError, UnicodeError, csv.Error) as error:
        raise WorkflowError('Choose a readable UTF-8 OCR results file with filename|reference rows.') from error
    references = []
    for scan in scans:
        raw, missing = results.get(scan.name.casefold(), ('', False))
        references.append({'ocr_value': raw, 'value': raw if re.fullmatch(r'[0-9]{4}', raw) else '',
                           'missing': missing})
    return references
