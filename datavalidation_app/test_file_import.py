"""Selection preflight and desktop recovery without touching SQL."""

from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.store import WorkflowError, Workspace
from datavalidation_app.ui import ValidationApp
from datavalidation_app.test_review_workspace import invoke


class FileImportTest(unittest.TestCase):
    def test_selection_is_atomic_ordered_and_preserves_sources(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            scans = [folder / 'b.tiff', folder / 'A.tif']
            for scan in scans:
                Image.new('RGB', (12, 12), 'white').save(scan)
            original = [scan.read_bytes() for scan in scans]
            corrupt = folder / 'broken.tif'
            corrupt.write_text('not an image', encoding='utf-8')
            with patch.object(LegacyWorkspace, 'request', return_value={}) as request:
                for selection in ([], [scans[0], scans[0]], [*scans, corrupt], [folder / 'wrong.pdf']):
                    with self.assertRaises(WorkflowError):
                        LegacyWorkspace.import_tiff_files(selection)
                request.assert_not_called()
                LegacyWorkspace.import_tiff_files(scans)
                self.assertEqual(request.call_args.kwargs['scan_paths'],
                                 [str(scan.resolve()) for scan in reversed(scans)])
            self.assertEqual([scan.read_bytes() for scan in scans], original)

    def test_desktop_cancel_failure_and_retry(self):
        with TemporaryDirectory() as directory:
            root = tk.Tk()
            root.withdraw()
            try:
                app = ValidationApp(root, Workspace(Path(directory) / 'workspace.sqlite'))
                with patch('datavalidation_app.ui.filedialog.askopenfilenames', return_value=()):
                    invoke(app, 'Import TIFF Files')
                self.assertIsNone(app.import_pending)
                pending = Future()
                pending.set_exception(WorkflowError('Unreadable TIFF'))
                app.import_pending = pending
                app.finish_import(pending)
                self.assertIn('Unreadable TIFF', app.import_status.cget('text'))
                self.assertIn('retry', app.import_status.cget('text'))
                self.assertTrue(app.import_button.instate(('!disabled',)))
                self.assertTrue(app.import_files_button.instate(('!disabled',)))
                self.assertTrue(app.ocr_checkbox.instate(('!disabled',)))
                self.assertIsNone(app.import_pending)
                self.assertIsNone(app.batch_id)
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
