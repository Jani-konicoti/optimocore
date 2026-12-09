"""Reference candidates from OCR results files or the local Windows recognizer."""

import csv
import json
import os
import re
import subprocess
from pathlib import Path

from datavalidation_app.store import WorkflowError

WINDOWS_OCR = Path(__file__).resolve().parents[1] / 'scripts' / 'Read-WindowsOcr.ps1'


def reference_candidates(text):
    return list(dict.fromkeys(re.findall(r'(?<!\w)[0-9]{4}(?!\w)', text)))


def document_ocr_text(document):
    if 'ocr_text' in document:
        return document['ocr_text']
    if document.get('ocr_outcome') in ('Prefilled', 'Ambiguous'):
        return document['fields'][0].get('ocr_value', '')
    return ''


def reference_differs_from_ocr(document):
    candidates = reference_candidates(document_ocr_text(document))
    return bool(document['value'] and candidates and document['value'] not in candidates)


def reference_with_locations(pages):
    candidates = reference_candidates('\n'.join(page['text'] for page in pages))
    # Jet stores up to 255 characters, which fits 51 pipe-delimited candidates.
    saved_candidates = candidates[:51]
    locations = []
    for page in pages:
        width, height = page['width'], page['height']
        for word in page['words']:
            left, top, right, bottom = word['box']
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                continue
            for value in reference_candidates(word['text']):
                if value in saved_candidates:
                    locations.append({'value': value, 'frame': page['frame'], 'width': width,
                                      'height': height, 'box': word['box']})
    return {'ocr_value': '|'.join(saved_candidates),
            'value': candidates[0] if len(candidates) == 1 else '',
            'locations': locations}


def recognize_pages(scans):
    powershell = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        completed = subprocess.run(
            [str(powershell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
             '-File', str(WINDOWS_OCR)],
            input=json.dumps([str(scan.resolve()) for scan in scans]), encoding='utf-8',
            capture_output=True, check=True, timeout=60 + 30 * len(scans),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        results = json.loads(completed.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise WorkflowError('Windows OCR could not run. Check that an OCR language is installed, '
                            'or import without Windows OCR.') from error
    if not isinstance(results, list) or len(results) != len(scans):
        raise WorkflowError('Windows OCR did not return one result per TIFF.')
    try:
        return [result['pages'] for result in results]
    except (KeyError, TypeError) as error:
        raise WorkflowError('Windows OCR returned unreadable page locations.') from error


def recognize_references(scans):
    pages_by_scan = recognize_pages(scans)
    try:
        return [reference_with_locations(pages) for pages in pages_by_scan]
    except (KeyError, TypeError, ValueError) as error:
        raise WorkflowError('Windows OCR returned unreadable page locations.') from error


def summarize_grouped_references(references):
    candidates = {}
    uncertain = False
    for reference in references:
        raw = reference['ocr_value']
        candidates.update(dict.fromkeys(reference_candidates(raw)))
        uncertain |= bool(raw and not reference['value'])

    value = next(iter(candidates)) if len(candidates) == 1 and not uncertain else ''
    text = '|'.join(list(candidates)[:51])
    if not text and uncertain:
        text = next(reference['ocr_value'] for reference in references if reference['ocr_value'])
    return {'value': value, 'ocr_value': text,
            'missing': bool(references) and all(reference.get('missing', False) for reference in references)}


def grouped_scan_references(scans, frame_counts, *, file_references=None):
    if file_references is not None:
        return [{'frame_count': count, 'reference': reference}
                for count, reference in zip(frame_counts, file_references, strict=True)]
    recognized = recognize_pages(scans)
    try:
        observations = [{'frame_count': count,
                         'frames': {str(page['frame']): reference_with_locations([page]) for page in pages}}
                        for pages, count in zip(recognized, frame_counts, strict=True)]
    except (KeyError, TypeError, ValueError) as error:
        raise WorkflowError('Windows OCR returned unreadable page locations.') from error
    if any(set(scan['frames']) != {str(frame) for frame in range(scan['frame_count'])} for scan in observations):
        raise WorkflowError('Windows OCR could not read every TIFF page. Import again without OCR if needed.')
    return observations


def apply_grouped_import_results(documents, scan_paths, scans):
    scans_by_path = {path: scans[scan_id] for scan_id, path in scan_paths.items()}
    for document in documents:
        pages = document.get('pages')
        if not pages:
            pages = [{'image': path, 'frame': frame}
                     for path in document['images'] for frame in range(scans_by_path[path]['frame_count'])]
        by_scan = {}
        for page in pages:
            by_scan.setdefault(page['image'], []).append(page['frame'])
        references = []
        locations = []
        for path, frame_indices in by_scan.items():
            scan = scans_by_path[path]
            if 'reference' in scan:
                # Text-file rows identify a TIFF. A split TIFF has no trustworthy frame attribution.
                if len(frame_indices) == scan['frame_count']:
                    reference = scan['reference']
                    references.append(reference)
                    if scan['frame_count'] == 1:
                        locations.extend({'image': path, 'frame': 0, 'value': candidate}
                                         for candidate in reference_candidates(reference['ocr_value']))
            else:
                for index in frame_indices:
                    reference = scan['frames'][str(index)]
                    references.append(reference)
                    locations.extend(dict(hit, image=path) for hit in reference['locations'])
        summary = summarize_grouped_references(references)
        document['ocr_text'] = summary['ocr_value']
        document['ocr_locations'] = locations
        if summary['value']:
            document['ocr_outcome'] = (
                'Prefilled' if document['fields'][0]['ocr_value'] == summary['value'] else 'Detected'
            )
        else:
            document['ocr_outcome'] = 'Ambiguous' if summary['ocr_value'] else 'Missing'


def apply_rerun_results(documents, scan_paths, scans):
    scans_by_path = {path: scans[scan_id]['frames'] for scan_id, path in scan_paths.items()}
    for document in documents:
        pages = document.get('pages')
        if not pages:
            pages = [{'image': path, 'frame': frame}
                     for path in document['images'] for frame in scans_by_path[path]]
        candidates = {}
        locations = []
        for page in pages:
            image = page['image']
            frame = scans_by_path[image][str(page['frame'])]
            candidates.update(dict.fromkeys(reference_candidates(frame['ocr_value'])))
            locations.extend(dict(hit, image=image) for hit in frame['locations'])
        document['ocr_text'] = '|'.join(candidates)
        document['ocr_locations'] = locations
        document['ocr_outcome'] = (
            'Missing' if not candidates else 'Detected' if len(candidates) == 1 else 'Ambiguous')


def read_reference_results(path, scans, *, result_format='reference'):
    """Read normalized reference rows or OCR_Standard output as pending results."""
    standard = result_format == 'standard'
    layout = 'filename|template|result' if standard else 'filename|reference'
    known = {scan.name.casefold() for scan in scans}
    results = {}
    source = Path(path)
    try:
        if source.is_symlink() or source.is_junction():
            raise WorkflowError('Choose an ordinary OCR results file, not a link.')
        with source.open(encoding='utf-8-sig', newline='') as stream:
            rows = ((line.rstrip('\r\n').split('|', 2) if line.strip() else [] for line in stream)
                    if standard else csv.reader(stream, delimiter='|', strict=True))
            for number, row in enumerate(rows, 1):
                if not row:
                    continue
                missing = not standard and len(row) == 3 and row[2].strip() == 'missing'
                if (standard and len(row) != 3) or (not standard and len(row) != 2 and not missing):
                    raise WorkflowError(f'OCR results row {number} must contain {layout} or filename||missing.')
                name, raw = row[0].strip(), (row[1] if missing else row[-1]).strip()
                if missing and raw:
                    raise WorkflowError(f'OCR results row {number} cannot supply a value for a missing reference.')
                key = name.casefold()
                if key not in known or key in results:
                    raise WorkflowError(f'OCR results row {number} names an unknown or duplicate TIFF.')
                if len(raw) > 255 or any(character in raw for character in '\r\n\x00'):
                    raise WorkflowError(f'OCR results row {number} has unsupported reference text.')
                results[key] = (raw, missing)
    except (OSError, UnicodeError, csv.Error) as error:
        raise WorkflowError(f'Choose a readable UTF-8 OCR results file with {layout} rows.') from error
    references = []
    for scan in scans:
        raw, missing = results.get(scan.name.casefold(), ('', False))
        references.append({'ocr_value': raw, 'value': raw if re.fullmatch(r'[0-9]{4}', raw) else '',
                           'missing': missing})
    return references
