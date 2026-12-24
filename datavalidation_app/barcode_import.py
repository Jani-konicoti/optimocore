"""Read CodeReader output and group the local barcode review job."""

import re
from pathlib import Path

from datavalidation_app.store import WorkflowError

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


def group_frame_reads(rows, frame_counts):
    """Retain physical frame identity before grouping TIFFs into documents."""
    rows = iter(rows)
    locations = []
    for count in frame_counts:
        hits = []
        for frame in range(count):
            hits.extend({'value': code, 'frame': frame}
                        for code in dict.fromkeys(next(rows)) if BARCODE.fullmatch(code))
        locations.append(hits)
    ids, values = group_barcode_reads([hit['value'] for hit in hits] for hits in locations)
    # Match the bounded candidate set retained in Jet, including its twelve-value limit.
    locations = [[hit for hit in hits if hit['value'] in values[doc - 1].split('|')]
                 for hits, doc in zip(locations, ids, strict=True)]
    return ids, values, locations


def read_barcode_frames(scans, frame_counts):
    from PIL import Image, ImageOps

    try:
        from zxingcpp import BarcodeFormat, TextMode, read_barcodes
    except ImportError as error:
        raise WorkflowError('Install zxing-cpp in this Python environment to recognize barcodes, or import saved results.') from error

    # The generic Code39 selector also enables Code32/PZN reinterpretation.
    formats = (BarcodeFormat.Code39Std, BarcodeFormat.Code128)
    rows = []
    for scan, count in zip(scans, frame_counts, strict=True):
        try:
            with Image.open(scan) as source:
                for frame in range(count):
                    source.seek(frame)
                    with source.convert('L') as image:
                        reads = read_barcodes(image, formats=formats, text_mode=TextMode.Plain, try_invert=False)
                        # Decode both polarities even when the first pass finds a symbol.
                        with ImageOps.invert(image) as inverted:
                            reads.extend(read_barcodes(inverted, formats=formats, text_mode=TextMode.Plain,
                                                       try_invert=False))
                    # A stable visual order for multiple symbols on the same frame.
                    reads.sort(key=lambda hit: (hit.position.top_left.y, hit.position.top_left.x, hit.text))
                    rows.append([hit.text for hit in reads])
        except (OSError, EOFError, ValueError, RuntimeError) as error:
            raise WorkflowError(f'Could not recognize barcodes in {scan.name}. Check the TIFF and try again.') from error
    return rows


def recognize_barcode_groups(scans, frame_counts, *, include_locations=False):
    result = group_frame_reads(read_barcode_frames(scans, frame_counts), frame_counts)
    return result if include_locations else result[:2]


def write_codereader_results(folder):
    """Produce the first-frame, one-row-per-TIF exchange file."""
    import locale

    try:
        scans = sorted((path for path in folder.iterdir()
                        if path.is_file() and path.suffix.casefold() == '.tif'),
                       key=lambda path: locale.strxfrm(path.name))
    except OSError as error:
        raise WorkflowError('Choose a readable folder containing TIF files.') from error
    if not scans:
        return None
    destination = folder / '4ServiceBarcodeRecognition.txt'
    rows = read_barcode_frames(scans, [1] * len(scans))
    lines = ''.join(f'{scan.name}|{"|".join(row)}\r\n' for scan, row in zip(scans, rows, strict=True))
    try:
        with destination.open('x', encoding='utf-8', newline='') as stream:
            stream.write(lines)
    except FileExistsError as error:
        raise WorkflowError(f'{destination.name} already exists. Choose a fresh results folder.') from error
    except OSError as error:
        raise WorkflowError('Could not save the CodeReader results file.') from error
    return destination


if __name__ == '__main__':
    from argparse import ArgumentParser
    import locale

    parser = ArgumentParser(description='Write CodeReader-compatible results for a folder of TIF files.')
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    locale.setlocale(locale.LC_COLLATE, '')
    try:
        result = write_codereader_results(args.folder)
    except WorkflowError as error:
        parser.exit(1, f'{error}\n')
    print(result if result else 'No TIF files found.')
