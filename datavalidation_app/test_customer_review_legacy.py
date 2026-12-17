"""Exercise the customer correspondence review form on disposable SQL/Jet data."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.review_preferences import ReviewPreferences, ReviewPreferencesDialog, load_preferences
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import open_picked_review


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(customer_review=True)
    batch_id = workspace.batch_id
    print(f'Testing customer correspondence review on {batch_id}.', flush=True)
    published = workspace.request('published')
    initial = values(published)
    scan_paths = [Path(path) for path in published['scan_paths'].values()]
    assert len(scan_paths) == 2
    for path in scan_paths:
        with Image.open(path) as scan:
            assert scan.format == 'TIFF' and scan.size == (840, 540)
    scans = {path: path.read_bytes() for path in scan_paths}
    root = Tk()
    root.withdraw()

    def open_from_picker():
        row, = [row for row in LegacyWorkspace.review_queue() if row['id'] == str(batch_id)]
        with patch('datavalidation_app.ui.load_preferences', return_value=ReviewPreferences()):
            app = open_picked_review(root, LegacyWorkspace.acquire_from_queue(row))
        app.root.geometry('900x620')
        root.update()
        return app

    try:
        app = open_from_picker()
        assert app.active and app.customer_review and app.position == 1
        assert len(app.field_inputs) == 15
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        viewport = app.field_viewport.canvas
        assert viewport.winfo_viewable() and app.preview.winfo_viewable() and app.scan_preview
        assert viewport.winfo_rootx() + viewport.winfo_width() < app.preview.winfo_rootx()
        assert viewport.yview()[1] < 1 and app.preview.winfo_width() >= 250
        first_row = app.field_buttons[ids['REFERENCE']]
        second_row = app.field_buttons[ids['BOX_NUMBER']]
        box_label, = app.multi_editor.grid_slaves(row=3)
        _, _, _, first_control_height = app.multi_editor.grid_bbox(0, 2, 2, 2)
        assert second_row.winfo_y() - first_row.winfo_y() <= first_control_height + box_label.winfo_reqheight() + 4

        def check_scan_status(document):
            zoom = min(app.scan_preview.width() / app.scan.width, app.scan_preview.height() / app.scan.height)
            assert app.scan_status.cget('text') == (
                f'Document {document}/2  ·  Image {document}/2  ·  Page 1/1  ·  Zoom {zoom:.0%}')
            assert app.scan_status.winfo_viewable()
            return zoom

        initial_zoom = check_scan_status(1)
        app.root.geometry('1120x720')
        root.update()
        assert check_scan_status(1) > initial_zoom
        app.root.geometry('900x620')
        root.update()

        class MoveForm(ReviewPreferencesDialog):
            def body(self, master):
                control = super().body(master)
                self.field_position.set('Right')
                self.after(50, self.ok)
                return control

        app.field_inputs[ids['CONTACT_NAME']].set('Temporary draft')
        with TemporaryDirectory() as settings, patch(
            'datavalidation_app.review_preferences.PREFERENCES_PATH', Path(settings) / 'preferences.json'
        ), patch('datavalidation_app.ui.ReviewPreferencesDialog', MoveForm):
            app.edit_review_preferences()
            assert load_preferences().field_position == 'Right'
        root.update()
        assert app.field_inputs[ids['CONTACT_NAME']].get() == 'Temporary draft'
        assert app.preview.winfo_rootx() + app.preview.winfo_width() < viewport.winfo_rootx()

        last_button = app.field_buttons[ids['INTERNAL_CUSTOMER_ID']]
        last_button.event_generate('<FocusIn>')
        root.update()
        assert viewport.yview()[0] > 0
        assert last_button.winfo_rooty() + last_button.winfo_height() <= viewport.winfo_rooty() + viewport.winfo_height()
        last_button.event_generate('<MouseWheel>', delta=120)
        root.update()
        assert viewport.yview()[1] < 1

        def confirm(name, value):
            app.field_inputs[ids[name]].set(value)
            app.field_buttons[ids[name]].invoke()
            root.update()
            assert app.field_inputs[ids[name]].get() == value, app.note.cget('text')

        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, '31/02/2024', field_id=ids['RECEIPT_DATE']),
                        'valid date')
        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, 'Unsupported', field_id=ids['DOCUMENT_TYPE']),
                        'configured list')
        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, 'X' * 41, field_id=ids['FULL_BARCODE']),
                        'maximum 40 characters')
        assert values(app.workspace.request('read')) == initial
        assert app.finish_button.instate(('disabled',))

        first_values = {
            'REFERENCE': '1234', 'BOX_NUMBER': 'BOX-09', 'RECEIPT_DATE': '29/02/2024',
            'DOCUMENT_TYPE': 'Delivery receipt', 'FULL_BARCODE': 'RC-00123456789', 'LOOKUP_BARCODE': '00123456789',
            'CUSTOMER_CODE': '000042', 'CUSTOMER_NAME': 'Example Trading', 'CONTACT_NAME': 'Sample Contact',
            'TAX_ID': 'TEST-0001', 'STREET_ADDRESS': '10 Sample Street', 'CITY': 'Example City', 'PROVINCE': 'EX',
            'POSTAL_CODE': '00100', 'INTERNAL_CUSTOMER_ID': 'FIX-0001',
        }
        for name, value in first_values.items():
            confirm(name, value)
        app.field_inputs[ids['CONTACT_NAME']].set('Unsaved contact draft')
        app.next.invoke()
        root.update()
        assert app.position == 2 and viewport.yview()[0] == 0
        check_scan_status(2)
        assert app.field_inputs[ids['CONTACT_NAME']].get() == ''
        app.previous.invoke()
        assert app.field_inputs[ids['CONTACT_NAME']].get() == 'Unsaved contact draft'
        assert values(app.workspace.request('published')) == initial
        app.pause_button.invoke()
        saved = values(workspace.request('published'))
        assert saved[0] == {name: (value, 0) for name, value in first_values.items()}
        assert saved[1] == initial[1]
        app.root.destroy()

        app = open_from_picker()
        assert app.position == 2 and app.scan_preview and app.field_viewport.canvas.yview()[0] == 0
        second_values = {
            'REFERENCE': '5678', 'RECEIPT_DATE': '01/03/2024', 'DOCUMENT_TYPE': 'Letter',
            'FULL_BARCODE': 'RC-00987654321', 'CUSTOMER_CODE': '000043', 'CUSTOMER_NAME': 'Sample Supplies',
        }
        for name, value in second_values.items():
            confirm(name, value)
        assert app.finish_button.instate(('!disabled',))
        app.finish_button.invoke()
        final = values(workspace.request('published'))
        assert final[0] == saved[0]
        assert final[1] == {**saved[1], **{name: (value, 0) for name, value in second_values.items()}}
        monitor = LegacyMonitor()
        row, = monitor.batches('DONE', batch_search=str(batch_id))['batches']
        assert row['documents'] == 2
        destination = export_batch(app.workspace)
        assert [len(PdfReader(file).pages) for file in sorted(destination.glob('*.pdf'))] == [1, 1]
        assert workspace.request('published')['batch']['state'] == 'EXPORTED'
        assert all(path.read_bytes() == data for path, data in scans.items())
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: side-by-side layout, scrolling, validation, drafts, resume, and export for {batch_id}.')


if __name__ == '__main__':
    exercise()
