from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
import unittest
from unittest.mock import patch

from PIL import Image

from datavalidation_app.review_exceptions import review_issues
from datavalidation_app.store import Workspace
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.ui import ValidationApp


class ReviewExceptionsTest(unittest.TestCase):
    def test_missing_conflicting_and_pending_fields_have_actionable_reasons(self):
        record = {'status': 1, 'fields': [
            {'name': 'REFERENCE', 'value': '', 'status': 1, 'ocr_status': 2},
            {'name': 'BARCODECOMPLETO', 'value': '', 'status': 1, 'barcode_target': 3,
             'ocr_value': '000000123456|00123456789012345679'},
            {'name': 'BARCODE', 'label': 'Derived barcode', 'value': '', 'status': 1},
        ]}
        self.assertEqual(review_issues(record), ('Reference missing', 'Conflicting barcodes',
                                                'Derived barcode needs confirmation'))
        record['fields'][1]['ocr_value'] = ''
        self.assertIn('Barcode missing', review_issues(record))
        record['fields'][0]['ocr_status'] = 1
        record['ocr_outcome'] = 'Ambiguous'
        self.assertIn('Ambiguous reference', review_issues(record))

    def test_resolved_approved_deleted_and_blank_optional_fields_are_excluded(self):
        record = {'status': 0, 'ocr_outcome': 'Ambiguous', 'fields': [
            {'name': 'REFERENCE', 'value': '', 'status': 0, 'ocr_status': 3},
            {'name': 'NOTE', 'value': '', 'status': 1, 'required': False},
            {'name': 'ACCEPTED_ERROR', 'value': '1234', 'status': -1},
        ]}
        self.assertEqual(review_issues(record), ())
        record['fields'][1]['value'] = 'unsaved review'
        self.assertEqual(review_issues(record), ('NOTE needs confirmation',))
        record['deleted'] = True
        self.assertEqual(review_issues(record), ())

    def test_queue_navigation_preserves_drafts_and_tracks_confirmation(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            Image.new('RGB', (288, 224), 'white').save(folder / 'reference.tif')
            with patch('datavalidation_app.ui.FIXTURE_IMAGES', folder), patch(
                'datavalidation_app.review_preferences.PREFERENCES_PATH', folder / 'preferences.json'
            ):
                root = Tk()
                try:
                    workspace = Workspace(folder / 'workspace.sqlite')
                    app = ValidationApp(root, workspace)
                    root.geometry('900x620')
                    self.assertEqual(str(app.tools_menu.entrycget('Unresolved documents…', 'state')), 'disabled')
                    invoke(app, 'Open batch')
                    before = workspace.documents(app.batch_id)
                    app.value.set('draft one')
                    invoke(app, 'Unresolved documents…')
                    queue = app.exceptions_window
                    self.assertIsNone(root.grab_current())
                    self.assertEqual(len(queue.positions), 2)
                    self.assertTrue(queue.previous.instate(('disabled',)))
                    queue.next.invoke()
                    self.assertEqual(app.position, 2)
                    self.assertTrue(queue.next.instate(('disabled',)))
                    app.value.set('draft two')
                    queue.table.selection_set('1')
                    queue.table.focus_force()
                    root.update()
                    queue.table.event_generate('<Return>')
                    root.update()
                    self.assertEqual(app.position, 1)
                    self.assertEqual(app.value.get(), 'draft one')
                    self.assertEqual(workspace.documents(app.batch_id), before)
                    app.value.set('1234')
                    app.confirm_button.invoke()
                    root.update()
                    self.assertEqual(tuple(queue.positions), ('2',))
                    invoke(app, 'Next unresolved document')
                    self.assertEqual(app.value.get(), 'draft two')
                    app.value.set('5678')
                    app.confirm_button.invoke()
                    root.update()
                    self.assertEqual(queue.positions, {})
                    self.assertEqual(queue.summary.cget('text'), 'No unresolved documents.')
                    self.assertTrue(queue.next.instate(('disabled',)))
                    self.assertTrue(queue.previous.instate(('disabled',)))
                    self.assertTrue(queue.open_button.instate(('disabled',)))
                    queue.destroy()
                    invoke(app, 'Unresolved documents…')
                    self.assertEqual(app.exceptions_window.positions, {})
                finally:
                    root.destroy()
