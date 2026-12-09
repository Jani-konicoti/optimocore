import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageTk

from datavalidation_app.scan_pages import rotated_box
from datavalidation_app.store import Workspace
from datavalidation_app.ui import ValidationApp


class ScanRotationTest(unittest.TestCase):
    def test_box_edges_follow_each_rotation(self):
        size = (40, 60)
        box = (4, 7, 13, 17)
        self.assertEqual([rotated_box(box, size, turns) for turns in range(4)],
                         [box, (43, 4, 53, 13), (27, 43, 36, 53), (7, 27, 17, 36)])

    def test_rotation_follows_the_tiff_frame_and_keeps_ocr_aligned(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            scan = folder / 'scan.tif'
            first = Image.new('RGB', (40, 60), 'white')
            box = (4, 7, 13, 17)
            ImageDraw.Draw(first).rectangle(box, fill='black')
            second = Image.new('RGB', (40, 60), 'blue')
            first.save(scan, save_all=True, append_images=[second])
            before = sha256(scan.read_bytes()).hexdigest()
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', folder / 'preferences.json'):
                root = Tk()
                try:
                    app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                    self.assertTrue(app.rotate_button.instate(('disabled',)))
                    app.open_batch()
                    root.update()
                    app.scan_pages = [(str(scan), 0), (str(scan), 1)]
                    app.page_count = 2
                    app.show_scan_page(0)
                    app.ocr_highlight = (app.scan_pages[0], {'width': 40, 'height': 60, 'box': box})
                    app.ruler_button.invoke()
                    app.rotation_menu.invoke(1)
                    clockwise = first.transpose(Image.Transpose.ROTATE_270)
                    self.assertEqual(ImageTk.getimage(app.scan_preview).convert('RGB').tobytes(),
                                     clockwise.tobytes())
                    scan_left, scan_top, _, _ = app.preview.bbox('scan-image')
                    highlight = app.preview.coords('ocr-highlight')
                    self.assertEqual(highlight, [scan_left + 41, scan_top + 2, scan_left + 55, scan_top + 15])
                    self.assertTrue(app.preview.find_withtag('reading-ruler'))

                    app.show_scan_page(1)
                    self.assertEqual(ImageTk.getimage(app.scan_preview).convert('RGB').tobytes(), second.tobytes())
                    self.assertFalse(app.preview.find_withtag('ocr-highlight'))
                    app.show_scan_page(0)
                    self.assertEqual(ImageTk.getimage(app.scan_preview).convert('RGB').tobytes(),
                                     clockwise.tobytes())
                    app.rotation_menu.invoke(2)
                    counterclockwise = first.transpose(Image.Transpose.ROTATE_90)
                    self.assertEqual(ImageTk.getimage(app.scan_preview).convert('RGB').tobytes(),
                                     counterclockwise.tobytes())
                    app.rotation_menu.invoke(4)
                    self.assertEqual(ImageTk.getimage(app.scan_preview).convert('RGB').tobytes(), first.tobytes())
                    self.assertEqual(app.rotation_menu.entrycget('Reset rotation', 'state'), 'disabled')
                finally:
                    root.destroy()
            self.assertEqual(sha256(scan.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
