import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from tkinter import Tk
from tkinter import font as tkfont
from unittest.mock import patch

from PIL import Image

from datavalidation_app.review_preferences import RULER_COLORS, ReviewPreferences, ReviewPreferencesDialog, load_preferences
from datavalidation_app.store import Workspace
from datavalidation_app.ui import ValidationApp


class ReviewPreferencesTest(unittest.TestCase):
    def test_font_migration_validation_and_fresh_process(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'preferences.json'
            old = {'image_fit': 'Fit width', 'thumbnail_columns': 1, 'ruler_height': 8, 'ruler_color': 'Cyan'}
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', settings):
                settings.write_text(json.dumps(old), encoding='utf-8')
                self.assertEqual(load_preferences(), ReviewPreferences('Fit width', 1, 8, 'Cyan', 12))
                for invalid in (True, '18', 0, -1, 19, 100, None, []):
                    settings.write_text(json.dumps(dict(old, field_font_size=invalid)), encoding='utf-8')
                    self.assertEqual(load_preferences().field_font_size, 12)
                    self.assertEqual(load_preferences().image_fit, 'Fit width')
                settings.write_text(json.dumps(dict(old, field_font_size=18)), encoding='utf-8')
                code = ('from pathlib import Path; import datavalidation_app.review_preferences as p; '
                        f'p.PREFERENCES_PATH=Path({str(settings)!r}); print(p.load_preferences().field_font_size)')
                self.assertEqual(subprocess.check_output([sys.executable, '-c', code], text=True).strip(), '18')

    def test_font_dialog_apply_cancel_and_new_window_preserve_draft(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            settings = folder / 'preferences.json'
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', settings):
                root = Tk()
                root.withdraw()
                try:
                    app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                    app.open_batch()
                    app.value.set('4321')

                    class ApplyFont(ReviewPreferencesDialog):
                        def body(self, master):
                            control = super().body(master)
                            self.field_font_size.set('18')
                            self.field_font_family.set('Arial')
                            self.after(50, self.ok)
                            return control

                    with patch('datavalidation_app.ui.ReviewPreferencesDialog', ApplyFont):
                        app.edit_review_preferences()
                    self.assertEqual(app.value.get(), '4321')
                    self.assertEqual(tkfont.Font(root=root, font=app.entry.cget('font')).actual('size'), 18)
                    self.assertEqual(app.review_preferences.field_font_family, 'Arial')
                    self.assertEqual(root.tk.splitlist(app.entry.cget('font'))[0], 'Arial')
                    label = app.single_editor.winfo_children()[0]
                    self.assertEqual(tkfont.Font(root=root, font=label.cget('font')).actual('size'), 18)
                    saved = settings.read_bytes()

                    class CancelFont(ReviewPreferencesDialog):
                        def body(self, master):
                            control = super().body(master)
                            self.field_font_size.set('10')
                            self.field_font_family.current(0)
                            self.after(50, self.cancel)
                            return control

                    with patch('datavalidation_app.ui.ReviewPreferencesDialog', CancelFont):
                        app.edit_review_preferences()
                    self.assertEqual(settings.read_bytes(), saved)
                    self.assertEqual(app.value.get(), '4321')
                    self.assertEqual(app.review_preferences.field_font_size, 18)
                    reopened_root = Tk()
                    try:
                        reopened = ValidationApp(reopened_root, Workspace(folder / 'workspace.sqlite'))
                        self.assertEqual(reopened.review_preferences.field_font_size, 18)
                        self.assertEqual(root.tk.splitlist(reopened.entry.cget('font'))[0], 'Arial')
                        self.assertEqual(tkfont.Font(root=reopened_root, font=reopened.entry.cget('font')).actual('size'), 18)
                    finally:
                        reopened_root.destroy()
                finally:
                    root.destroy()

    def test_invalid_settings_fall_back_individually(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / 'preferences.json'
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', settings):
                self.assertEqual(load_preferences(), ReviewPreferences())
                settings.write_text('{broken', encoding='utf-8')
                self.assertEqual(load_preferences(), ReviewPreferences())
                settings.write_text(json.dumps({'image_fit': 'Fit height', 'thumbnail_columns': True}), encoding='utf-8')
                self.assertEqual(load_preferences(), ReviewPreferences('Fit height', 3))

    def test_reading_ruler_moves_and_uses_saved_appearance(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            settings = folder / 'preferences.json'
            scan = folder / 'scan.tif'
            Image.new('RGB', (720, 960), 'white').save(scan)
            original_hash = sha256(scan.read_bytes()).hexdigest()
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', settings):
                root = Tk()
                try:
                    app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                    app.open_batch()
                    root.update()
                    app.scan_pages = [(str(scan), 0)]
                    app.page_count = 1
                    app.show_scan_page(0)
                    self.assertFalse(app.preview.find_withtag('reading-ruler'))
                    with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                        dialog.return_value.result = ReviewPreferences(ruler_height=12, ruler_color='Cyan')
                        app.preferences_button.invoke()
                    self.assertEqual(load_preferences(), ReviewPreferences(ruler_height=12, ruler_color='Cyan'))

                    app.ruler_button.invoke()
                    before = app.preview.coords('reading-ruler')
                    left, top, right, bottom = app.preview.bbox('scan-image')
                    self.assertEqual(before[0::2], [left, right])
                    self.assertEqual(before[3] - before[1], 12)
                    self.assertEqual(app.preview.itemcget('reading-ruler', 'fill'), RULER_COLORS['Cyan'])
                    x, y = (left + right) // 2, (top + bottom) // 2
                    app.preview.event_generate('<Button-1>', x=x, y=y)
                    moved = app.preview.coords('reading-ruler')
                    self.assertLessEqual(abs((moved[1] + moved[3]) / 2 - y), 1)
                    self.assertEqual(app.nudge_reading_ruler(1), 'break')
                    nudged = app.preview.coords('reading-ruler')
                    self.assertGreater(nudged[1], moved[1])
                    app.draw_document()
                    self.assertEqual(app.preview.coords('reading-ruler'), nudged)
                    app.ruler_button.invoke()
                    self.assertFalse(app.preview.find_withtag('reading-ruler'))
                finally:
                    root.destroy()
            self.assertEqual(sha256(scan.read_bytes()).hexdigest(), original_hash)

    def test_controls_persist_layout_and_scroll_to_ocr_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            settings = folder / 'preferences.json'
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', settings):
                root = Tk()
                self.addCleanup(root.destroy)
                app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                app.open_batch()
                root.update_idletasks()
                app.review_tabs.select(app.thumbnail_tab)
                app.show_thumbnails()
                self.assertEqual(app.thumbnail_buttons[2, 0].grid_info()['row'], 3)
                self.assertEqual(app.thumbnail_grid.columnconfigure(1, 'weight'), 1)
                with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                    dialog.return_value.result = None
                    app.preferences_button.invoke()
                    self.assertFalse(settings.exists())
                    dialog.return_value.result = ReviewPreferences('Fit width', 1)
                    app.preferences_button.invoke()
                self.assertEqual(app.thumbnail_buttons[2, 0].grid_info()['column'], 0)
                self.assertEqual(app.thumbnail_grid.columnconfigure(1, 'weight'), 0)

                scan = folder / 'tall.tif'
                Image.new('RGB', (720, 1600), 'white').save(scan)
                app.review_tabs.select(app.scan_tab)
                root.update()
                self.assertGreater(app.preview.winfo_height(), 24)
                app.scan_pages = [(str(scan), 0)]
                app.page_count = 1
                hit = {'width': 720, 'height': 1600, 'box': (200, 1420, 320, 1460)}
                app.ocr_choices = [('1234 · Page 1', '1234', 0, hit)]
                app.ocr_candidates.configure(values=['1234 · Page 1'])
                app.ocr_candidates.current(0)
                self.assertTrue(app.pick_ocr_candidate(None))
                _, top, _, bottom = app.preview.coords('ocr-highlight')
                visible_top = app.preview.canvasy(0)
                visible_bottom = app.preview.canvasy(app.preview.winfo_height())
                self.assertGreater(visible_top, 0)
                self.assertLessEqual(visible_top, top)
                self.assertGreaterEqual(visible_bottom, bottom)
                app.ruler_button.invoke()
                layers = app.preview.find_all()
                self.assertLess(layers.index(app.preview.find_withtag('reading-ruler')[0]),
                                layers.index(app.preview.find_withtag('ocr-highlight')[0]))

                wide_scan = folder / 'wide.tif'
                Image.new('RGB', (1900, 480), 'white').save(wide_scan)
                app.scan_pages = [(str(wide_scan), 0)]
                with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                    dialog.return_value.result = ReviewPreferences('Fit height', 1)
                    app.preferences_button.invoke()
                app.show_scan_page(0)
                self.assertLess(app.preview.xview()[1], 1)
                self.assertEqual(app.preview.yview(), (0.0, 1.0))

                new_window = Tk()
                try:
                    reopened = ValidationApp(new_window, Workspace(folder / 'workspace.sqlite'))
                    self.assertEqual(reopened.review_preferences, ReviewPreferences('Fit height', 1))
                finally:
                    new_window.destroy()


if __name__ == '__main__':
    unittest.main()
