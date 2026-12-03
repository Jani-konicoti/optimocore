import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.pdf_export import export_batch
from datavalidation_app.store import WorkflowError


class PdfExportTest(unittest.TestCase):
    def test_multipage_scan_and_failed_batch_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'pdf'
            scan = root / 'scan.tif'
            pages = [Image.new('RGB', (60, 40), color) for color in ('red', 'blue')]
            pages[0].save(scan, save_all=True, append_images=pages[1:])
            documents = [
                {'position': 1, 'document': 1, 'status': 0, 'image': str(scan)},
                {'position': 2, 'document': 2, 'status': 0, 'image': str(root / 'missing.tif')},
            ]
            workspace = Mock()
            workspace.request.return_value = {
                'batch': {'id': 101, 'state': 'DONE', 'locked': False, 'total': 2},
                'documents': documents,
            }
            with patch('datavalidation_app.pdf_export.OUTPUT_ROOT', output):
                with self.assertRaisesRegex(WorkflowError, 'Could not export'):
                    export_batch(workspace)
                self.assertEqual(list(output.iterdir()), [])
                workspace.request.assert_called_once_with('published')
                documents[1]['image'] = str(scan)
                documents[1]['page_order'] = [1, 0]
                destination = export_batch(workspace)
                pdf = PdfReader(destination / 'document-0001.pdf')
                self.assertEqual(len(pdf.pages), 2)
                for actual, expected in zip(pdf.pages, pages, strict=True):
                    self.assertEqual(actual.images[0].image.convert('RGB').getpixel((0, 0)), expected.getpixel((0, 0)))
                reordered = PdfReader(destination / 'document-0002.pdf')
                for actual, expected in zip(reordered.pages, reversed(pages), strict=True):
                    self.assertEqual(actual.images[0].image.convert('RGB').getpixel((0, 0)), expected.getpixel((0, 0)))
