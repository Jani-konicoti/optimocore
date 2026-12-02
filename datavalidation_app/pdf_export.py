"""Publish a set of scan PDFs from a completed, isolated legacy batch."""

import hashlib
import json
import math
import os
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from datavalidation_app.store import WorkflowError

OUTPUT_ROOT = Path(__file__).resolve().parents[1] / '.local' / 'legacy-pdf'


def export_batch(workspace):
    published = workspace.request('published')
    batch = published['batch']
    documents = published['documents']
    if (batch['state'] not in ('DONE', 'EXPORTED') or batch['locked'] or not documents
            or len(documents) != batch['total'] or any(d['status'] != 0 for d in documents)):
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
            from PIL import Image, ImageSequence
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
                source = Path(document['image'])
                source_bytes = source.read_bytes()
                path = staging / f'document-{position:04d}.pdf'
                with Image.open(BytesIO(source_bytes)) as scan, path.open('wb') as stream:
                    if scan.format != 'TIFF':
                        raise WorkflowError('The batch contains a scan that is not a TIFF.')
                    pdf = Canvas(stream, pageCompression=1)
                    pdf.setTitle(f'Batch {batch["id"]} / Document {position}')
                    pages = 0
                    for frame in ImageSequence.Iterator(scan):
                        dpi_x, dpi_y = frame.info.get('dpi', (96, 96))
                        if not all(math.isfinite(dpi) and 36 <= dpi <= 2400 for dpi in (dpi_x, dpi_y)):
                            dpi_x = dpi_y = 96
                        rgb = frame.convert('RGB')
                        width = rgb.width * 72 / dpi_x
                        height = rgb.height * 72 / dpi_y
                        pdf.setPageSize((width, height))
                        pdf.drawImage(ImageReader(rgb), 0, 0, width=width, height=height)
                        pdf.showPage()
                        pages += 1
                    pdf.save()
                    stream.flush()
                    os.fsync(stream.fileno())
                with path.open('rb') as stream:
                    pdf_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
                entries.append({
                    'document': int(document['document']), 'source': source.name, 'pdf': path.name, 'pages': pages,
                    'source_sha256': hashlib.sha256(source_bytes).hexdigest(), 'pdf_sha256': pdf_sha,
                })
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
