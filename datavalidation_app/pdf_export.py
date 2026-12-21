"""Publish a set of scan PDFs from a completed, isolated legacy batch."""

import hashlib
import json
import math
import os
from contextlib import ExitStack
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from datavalidation_app.scan_pages import order_pages, rotate_image, rotation_key
from datavalidation_app.store import WorkflowError

OUTPUT_ROOT = Path(__file__).resolve().parents[1] / '.local' / 'legacy-pdf'


def export_batch(workspace):
    published = workspace.request('published')
    batch = published['batch']
    total = len(published['documents'])
    # Deleted documents stay in the batch but produce no PDF.
    documents = [d for d in published['documents'] if not d.get('deleted')]
    if (batch['state'] not in ('DONE', 'EXPORTED') or batch['locked'] or not documents
            or total != batch['total'] or any(d['status'] != 0 for d in documents)):
        raise WorkflowError('Complete and unlock the batch before exporting its PDFs.')

    destination = OUTPUT_ROOT / str(int(batch['id']))
    try:
        for path in (OUTPUT_ROOT.parent, OUTPUT_ROOT):
            if path.is_symlink() or path.is_junction():
                raise WorkflowError('The isolated PDF output directory cannot be a link.')
        OUTPUT_ROOT.mkdir(exist_ok=True)
        if destination.is_symlink() or destination.is_junction():
            raise WorkflowError('The batch PDF output directory cannot be a link.')
        if destination.is_dir():
            workspace.request('record-export')
            return destination
        if batch['state'] == 'EXPORTED':
            raise WorkflowError('The saved PDF set is missing. Restore it before retrying export.')

        try:
            from PIL import Image
            from reportlab.lib.utils import ImageReader
            from reportlab.pdfgen.canvas import Canvas
        except ImportError as error:
            raise WorkflowError('PDF export requires Pillow and ReportLab in this Python environment.') from error

        with TemporaryDirectory(dir=OUTPUT_ROOT, prefix='.export-') as temporary:
            staging = Path(temporary) / 'batch'
            staging.mkdir()
            entries = []
            for document in documents:
                position = int(document['position'])
                sources = [Path(source) for source in document.get('images') or (document['image'],)]
                source_entries = []
                path = staging / f'document-{position:04d}.pdf'
                with ExitStack() as stack, path.open('wb') as stream:
                    pdf = Canvas(stream, pageCompression=1)
                    pdf.setTitle(f'Batch {batch["id"]} / Document {position}')
                    frames = []
                    scans = {}
                    for source in sources:
                        source_bytes = source.read_bytes()
                        source_entries.append({'source': source.name,
                                               'source_sha256': hashlib.sha256(source_bytes).hexdigest()})
                        scan = stack.enter_context(Image.open(BytesIO(source_bytes)))
                        if scan.format != 'TIFF':
                            raise WorkflowError('The batch contains a scan that is not a TIFF.')
                        scans[source] = scan
                        frames.extend((source, index) for index in range(scan.n_frames))
                    page_order = document.get('page_order')
                    page_group = document.get('page_group')
                    rotations = document.get('page_rotations') or {}
                    pages = ([(Path(page['image']), page['frame']) for page in document['pages']]
                             if page_group else order_pages(frames, page_order))
                    if rotations.keys() - {rotation_key(source, index) for source, index in pages}:
                        raise WorkflowError('The saved page rotations do not match the document scans.')
                    for source, index in pages:
                        scan = scans[source]
                        scan.seek(index)
                        dpi_x, dpi_y = scan.info.get('dpi', (96, 96))
                        if not all(math.isfinite(dpi) and 36 <= dpi <= 2400 for dpi in (dpi_x, dpi_y)):
                            dpi_x = dpi_y = 96
                        turns = rotations.get(rotation_key(source, index), 0)
                        rgb = rotate_image(scan.convert('RGB'), turns)
                        if turns % 2:
                            dpi_x, dpi_y = dpi_y, dpi_x
                        width = rgb.width * 72 / dpi_x
                        height = rgb.height * 72 / dpi_y
                        pdf.setPageSize((width, height))
                        pdf.drawImage(ImageReader(rgb), 0, 0, width=width, height=height)
                        pdf.showPage()
                    pdf.save()
                    stream.flush()
                    os.fsync(stream.fileno())
                with path.open('rb') as stream:
                    pdf_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
                entry = {'document': int(document['document']), **source_entries[0],
                         'pdf': path.name, 'pages': len(pages), 'pdf_sha256': pdf_sha}
                if any(field.get('name') == 'REFERENCE' and field.get('ocr_status') == 3
                       for field in document.get('fields', [])):
                    entry['reference_missing'] = True
                if page_order:
                    entry['page_order'] = page_order
                if page_group:
                    entry['page_group'] = page_group
                if rotations:
                    entry['page_rotations'] = rotations
                if len(source_entries) > 1:
                    entry['sources'] = source_entries
                entries.append(entry)
            log = {
                'version': 1, 'batch_id': batch['id'], 'event': 'pdfs_saved',
                'saved_at_utc': datetime.now(timezone.utc).isoformat(), 'documents': entries,
            }
            with (staging / 'export-log.json').open('w', encoding='utf-8') as stream:
                json.dump(log, stream, indent=2)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            staging.rename(destination)
    except WorkflowError:
        raise
    except (OSError, ValueError, TypeError) as error:
        raise WorkflowError('Could not export the batch PDFs. Check the scan files and output directory.') from error
    try:
        workspace.request('record-export')
    except WorkflowError as error:
        raise WorkflowError(f'PDFs and log were saved, but SQL did not mark the batch exported. Retry export. {error}') from error
    return destination
