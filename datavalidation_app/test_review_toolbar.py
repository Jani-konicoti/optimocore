"""Toolbar layout and existing action contracts without SQL writes."""

import tempfile
import unittest
from pathlib import Path
from tkinter import BooleanVar, Tk, ttk
from unittest.mock import patch

from datavalidation_app.review_preferences import load_preferences
from datavalidation_app.review_toolbar import Image, ReviewToolbar
from datavalidation_app.store import Workspace
from datavalidation_app.store import WorkflowError
from datavalidation_app.ui import ValidationApp


def check_toolbar_layout(app):
    controls = (app.first_document, app.previous, app.next, app.last_document,
                app.first_pending_button,
                app.previous_scan, app.next_scan,
                app.previous_scan_page, app.next_scan_page, app.first_tiff_frame, app.last_tiff_frame,
                app.fit_selector, app.fit_width, app.fit_height, app.zoom_in, app.zoom_out,
                *app.rotation_buttons, app.rotate_button, app.ruler_button)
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
    def test_tooltip_hover_focus_and_dismissal(self):
        root = Tk()
        try:
            toolbar = ReviewToolbar(root)
            toolbar.pack(fill='x')
            group = toolbar.group()
            button = ttk.Button(group, text='First document', state='disabled')
            button.pack(side='left')
            ruler_state = BooleanVar(root)
            ruler = ttk.Checkbutton(group, text='Reading ruler', variable=ruler_state)
            ruler.pack(side='left')
            toolbar.label_tool(button, 'First document', icon='first-document')
            toolbar.label_tool(ruler, 'Reading ruler', icon='ruler')
            root.update()
            if Image is not None:
                self.assertEqual(str(button.cget('compound')), 'image')
                self.assertIn('disabled', tuple(map(str, button.cget('image'))))

            def tooltip_text():
                done = BooleanVar(root)
                root.after(375, done.set, True)
                root.wait_variable(done)
                return toolbar.tooltip.winfo_children()[0].cget('text')

            button.event_generate('<Enter>')
            button.event_generate('<Leave>')
            self.assertIsNone(toolbar.tooltip_timer)
            button.event_generate('<Enter>')
            self.assertEqual(tooltip_text(), 'First document')
            button.event_generate('<Leave>')
            self.assertIsNone(toolbar.tooltip)
            ruler.focus_force()
            self.assertEqual(tooltip_text(), 'Reading ruler')
            self.assertEqual(root.focus_get(), ruler)
            ruler.event_generate('<Escape>')
            self.assertIsNone(toolbar.tooltip)
        finally:
            root.destroy()

    def test_layout_fit_drafts_and_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with patch('datavalidation_app.review_preferences.PREFERENCES_PATH', folder / 'preferences.json'):
                root = Tk()
                try:
                    app = ValidationApp(root, Workspace(folder / 'workspace.sqlite'))
                    root.geometry('900x620')
                    root.update()
                    self.assertTrue(app.first_document.instate(('disabled',)))
                    self.assertTrue(app.last_document.instate(('disabled',)))
                    self.assertTrue(app.first_pending_button.instate(('disabled',)))
                    app.first_document.invoke()
                    app.last_document.invoke()
                    self.assertIsNone(app.position)
                    self.assertTrue(app.rotate_button.instate(('disabled',)))
                    self.assertTrue(all(button.instate(('disabled',)) for button in app.rotation_buttons))
                    self.assertTrue(app.fit_selector.instate(('disabled',)))
                    self.assertTrue(app.previous_scan_page.instate(('disabled',)))
                    self.assertTrue(app.next_scan_page.instate(('disabled',)))
                    self.assertTrue(app.first_tiff_frame.instate(('disabled',)))
                    self.assertTrue(app.last_tiff_frame.instate(('disabled',)))
                    app.open_batch()
                    root.update()
                    check_toolbar_layout(app)
                    self.assertTrue(app.first_document.instate(('disabled',)))
                    self.assertTrue(app.last_document.instate(('!disabled',)))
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
                    band = app.review_toolbar
                    width_before_ruler = sum(group.winfo_reqwidth() for group in band.groups[:-1])
                    band.pack_configure(padx=(0, max(0, band.winfo_width() - width_before_ruler)))
                    root.update()
                    check_toolbar_layout(app)
                    self.assertGreater(band.groups[-1].winfo_y(), band.groups[0].winfo_y())
                    band.pack_configure(padx=0)
                    root.update()
                    app.entry.focus_force()
                    root.update()
                    for modifiers, key in (('', 'F5'), ('', 'F8'),
                                           ('Control-Shift-', 'F6'), ('Control-Shift-', 'F7')):
                        app.entry.event_generate(f'<{modifiers}KeyPress-{key}>')
                        app.entry.event_generate(f'<{modifiers}KeyRelease-{key}>')
                    root.update()
                    self.assertEqual(app.position, 1)
                    self.assertEqual(app.value.get(), '4321')
                    app.last_document.invoke()
                    root.update()
                    self.assertTrue(app.first_document.instate(('!disabled',)))
                    self.assertTrue(app.last_document.instate(('disabled',)))
                    self.assertTrue(app.next.instate(('disabled',)))
                    self.assertIn('Document 2/2', app.scan_status.cget('text'))
                    app.first_document.invoke()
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
                    app.records = app.records[:1]
                    app.render_record()
                    self.assertTrue(app.first_document.instate(('disabled',)))
                    self.assertTrue(app.last_document.instate(('disabled',)))
                finally:
                    root.destroy()


if __name__ == '__main__':
    unittest.main()
