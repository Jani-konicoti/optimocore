"""Read CodeReader output and group the local barcode review job."""

import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from datavalidation_app.store import WorkflowError

ROOT = Path(__file__).resolve().parents[1]
READER_SCRIPT = ROOT / 'scripts/Read-CodeReader.ps1'
BARCODE = re.compile(r'(?:[0-9]{12}|[0-9]{20})')


def read_document_ids(results, scans):
    return group_barcode_reads((row[0],) for row in read_barcode_rows(results, scans))[0]


def read_barcode_groups(results, scans):
    rows = read_barcode_rows(results, scans)
    if any(code and not BARCODE.fullmatch(code) for row in rows for code in row):
        raise WorkflowError('CodeReader results must use 12 or 20 digits, or a blank barcode, for this job.')
    return group_barcode_reads(rows)


def read_barcode_rows(results, scans):
    try:
        rows = Path(results).read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeError) as error:
        raise WorkflowError('Choose a readable CodeReader results file.') from error
    if len(rows) != len(scans):
        raise WorkflowError('CodeReader results must contain one row per TIFF.')

    barcodes = []
    for row, scan in zip(rows, scans, strict=True):
        columns = row.split('|')
        if len(columns) < 2 or columns[0].casefold() != scan.name.casefold():
            raise WorkflowError(f'Expected a CodeReader row for {scan.name} in TIFF filename order.')
        barcodes.append(columns[1:])
    return barcodes


def group_barcode_reads(rows):
    previous = ''
    document_ids = []
    barcodes = []
    for row in rows:
        # Twelve 20-digit values plus delimiters fit in the 255-character Jet OCR field.
        barcode = '|'.join(list(dict.fromkeys(code for code in row if code))[:12])
        if not barcodes or '|' in barcode or (barcode and barcode != previous):
            barcodes.append(barcode)
        document_ids.append(len(barcodes))
        previous = barcode
    return document_ids, barcodes


def recognize_barcode_groups(scans, frame_counts):
    from PIL import Image

    if not (ROOT / '.local/runtime/codereader-new/4SERVICE_CodeReader.exe').is_file():
        raise WorkflowError('Set up the local CodeReader.NEW runtime or import an existing results file.')
    powershell = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    with TemporaryDirectory(prefix='barcode-frames-', dir=ROOT / '.local') as directory:
        frames = []
        try:
            for scan, count in zip(scans, frame_counts, strict=True):
                with Image.open(scan) as source:
                    for index in range(count):
                        source.seek(index)
                        frame = Path(directory) / f'{len(frames):08d}.tif'
                        source.convert('RGB').save(frame)
                        frames.append(frame)
            subprocess.run(
                [str(powershell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
                 '-File', str(READER_SCRIPT), '-FrameDirectory', directory],
                cwd=directory, capture_output=True, check=True, timeout=60 + 10 * len(frames),
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            rows = iter(read_barcode_rows(Path(directory) / '4ServiceBarcodeRecognition.txt', frames))
            return group_barcode_reads(
                [code for _ in range(count) for code in next(rows) if BARCODE.fullmatch(code)]
                for count in frame_counts
            )
        except (OSError, EOFError, ValueError, subprocess.SubprocessError) as error:
            raise WorkflowError('CodeReader could not read the TIFFs. Check the local reader runtime or import saved results.') from error
