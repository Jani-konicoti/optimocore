"""Toolbar layout and existing action contracts without SQL writes."""

import tempfile
import unittest
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.review_preferences import load_preferences
from datavalidation_app.store import Workspace
from datavalidation_app.store import WorkflowError
from datavalidation_app.ui import ValidationApp


def check_toolbar_layout(app):
    controls = (app.previous, app.next, app.previous_scan_page, app.next_scan_page,
                app.fit_selector, app.rotate_button, app.ruler_button)
    band = app.review_toolbar
    left, top = band.winfo_rootx(), band.winfo_rooty()
    right, bottom = left + band.winfo_width(), top + band.winfo_height()
    rectangles = []
    for control in controls:
        assert control.winfo_viewable(), str(control)
        x, y = control.winfo_rootx(), control.winfo_rooty()
        width, height = control.winfo_width(), control.winfo_height()
        assert width >= control.winfo_reqwidth() and height >= control.winfo_reqheight()
        assert left <= x and x + width <= right and top <= y and y + height <= bottom
        rectangles.append((x, y, x + width, y + height))
    for index, (x, y, right, bottom) in enumerate(rectangles):
        for other in rectangles[index + 1:]:
            assert min(right, other[2]) <= max(x, other[0]) or min(bottom, other[3]) <= max(y, other[1])
    assert app.preview.winfo_viewable() and app.preview.winfo_width() > 100
    assert app.preview.winfo_height() > 50
    assert app.scan_status.winfo_viewable()


class ReviewToolbarTest(unittest.TestCase):
    def test_layout_fit_drafts_and_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', folder / 'preferences.json'):
                root = Tk()
                try:
                    app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                    root.geometry('900x620')
                    root.update()
                    self.assertTrue(app.rotate_button.instate(('disabled',)))
                    self.assertTrue(app.fit_selector.instate(('disabled',)))
                    self.assertTrue(app.previous_scan_page.instate(('disabled',)))
                    self.assertTrue(app.next_scan_page.instate(('disabled',)))
                    app.open_batch()
                    root.update()
                    check_toolbar_layout(app)
                    self.assertTrue(app.previous.instate(('disabled',)))
                    self.assertTrue(app.next.instate(('!disabled',)))
                    self.assertTrue(app.previous_scan_page.instate(('disabled',)))
                    self.assertTrue(app.next_scan_page.instate(('disabled',)))
                    app.value.set('4321')
                    for fit in ('Fit width', 'Fit height', 'Fit page'):
                        app.fit_selector.set(fit)
                        app.fit_selector.event_generate('<<ComboboxSelected>>')
                        root.update()
                        self.assertEqual(load_preferences().image_fit, fit)
                        self.assertEqual(app.value.get(), '4321')
                        self.assertIn('Zoom ', app.scan_status.cget('text'))
                    with patch('datavalidation_app.ui.save_preferences', side_effect=OSError('read-only settings')):
                        app.fit_selector.set('Fit width')
                        with self.assertRaises(WorkflowError):
                            app.choose_image_fit()
                    self.assertEqual(app.fit_selector.get(), 'Fit page')
                    self.assertEqual(load_preferences().image_fit, 'Fit page')
                    self.assertEqual(app.value.get(), '4321')
                    for geometry in ('1120x720', '900x620'):
                        root.geometry(geometry)
                        root.update()
                        check_toolbar_layout(app)
                    app.next.invoke()
                    root.update()
                    self.assertTrue(app.next.instate(('disabled',)))
                    self.assertIn('Document 2/2', app.scan_status.cget('text'))
                    app.previous.invoke()
                    root.update()
                    self.assertEqual(app.value.get(), '4321')
                    self.assertIn('Document 1/2', app.scan_status.cget('text'))
                    app.ruler_button.invoke()
                    root.update()
                    self.assertTrue(app.preview.find_withtag('reading-ruler'))
                    before = app.preview.coords('reading-ruler')
                    app.preview.focus_force()
                    root.update()
                    app.preview.event_generate('<Down>')
                    root.update()
                    self.assertGreater(app.preview.coords('reading-ruler')[1], before[1])
                    app.rotation_menu.invoke('Rotate right')
                    root.update()
                    self.assertEqual(app.value.get(), '4321')
                    app.rotation_menu.invoke('Reset rotation')
                    root.update()
                    check_toolbar_layout(app)
                finally:
                    root.destroy()


if __name__ == '__main__':
    unittest.main()
