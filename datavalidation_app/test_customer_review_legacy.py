"""Exercise the customer correspondence review form on disposable SQL/Jet data."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, Toplevel
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.review_preferences import ReviewPreferences, ReviewPreferencesDialog, load_preferences
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_toolbar import check_toolbar_layout
from datavalidation_app.test_review_workspace import check_view_round_trip, invoke
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp, open_picked_review


def press_field_enter(app, field_id):
    field = app.field_entries[field_id]
    field.focus_force()
    app.root.update()
    field.event_generate('<KeyPress-Return>')
    app.root.update()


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
        expected_header = f"Job {published['batch']['job']}  ·  Batch {published['batch']['name']}"
        assert app.batch_header.cget('text') == expected_header
        assert app.batch_header.winfo_viewable() and expected_header in app.root.title()
        assert app.preview.cget('background') == '#b4b4b4'
        assert len(app.field_inputs) == 15
        assert not app.field_buttons
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        invoke(app, 'Unresolved documents…')
        exceptions = app.exceptions_window
        assert len(exceptions.positions) == 2 and root.grab_current() is None
        original_name = app.field_inputs[ids['CONTACT_NAME']].get()
        app.field_inputs[ids['CONTACT_NAME']].set('Queue navigation draft')
        exceptions.next.invoke()
        assert app.position == 2
        exceptions.previous.invoke()
        assert app.position == 1 and app.field_inputs[ids['CONTACT_NAME']].get() == 'Queue navigation draft'
        app.field_inputs[ids['CONTACT_NAME']].set(original_name)
        assert values(app.workspace.request('read')) == initial
        root.update()
        for control in (exceptions.table, exceptions.previous, exceptions.next, exceptions.open_button):
            assert control.winfo_viewable()
            assert control.winfo_rooty() + control.winfo_height() <= exceptions.winfo_rooty() + exceptions.winfo_height()
        exceptions.destroy()
        viewport = app.field_viewport.canvas
        assert viewport.winfo_viewable() and app.preview.winfo_viewable() and app.scan_preview
        assert viewport.winfo_rootx() + viewport.winfo_width() < app.preview.winfo_rootx()
        assert viewport.yview()[1] < 1 and app.preview.winfo_width() >= 250
        reference = app.field_entries[ids['REFERENCE']]
        assert all(entry.winfo_width() == app.multi_editor.winfo_width()
                   for entry in app.field_entries.values())
        assert reference.cget('background') == '#fff0bf'
        assert sum(entry.winfo_y() + entry.winfo_height() <= viewport.winfo_height()
                   for entry in app.field_entries.values()) >= 10

        def check_scan_status(document):
            zoom = min(app.scan_preview.width() / app.scan.width, app.scan_preview.height() / app.scan.height)
            assert app.scan_status.cget('text') == (
                f'Document {document}/2  ·  Image {document}/2  ·  Page 1/1  ·  Zoom {zoom:.0%}')
            assert app.scan_status.winfo_viewable()
            return zoom

        initial_zoom = check_scan_status(1)
        check_toolbar_layout(app)
        assert app.previous.instate(('disabled',)) and app.next.instate(('!disabled',))
        assert app.previous_scan_page.instate(('disabled',)) and app.next_scan_page.instate(('disabled',))
        app.field_inputs[ids['CONTACT_NAME']].set('Toolbar draft')
        check_view_round_trip(app)
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        from PIL import ImageGrab
        evidence = Path(__file__).resolve().parents[1] / '.local/evidence'
        evidence.mkdir(parents=True, exist_ok=True)
        ImageGrab.grab(window=app.root.winfo_id()).save(evidence / 'review-thumbnails-900x620.png')
        app.review_tabs.select(app.scan_tab)
        root.update()
        with TemporaryDirectory() as settings, patch(
            'datavalidation_app.review_preferences.PREFERENCES_PATH', Path(settings) / 'preferences.json'
        ):
            for fit in ('Fit width', 'Fit height', 'Fit page'):
                app.fit_selector.set(fit)
                app.fit_selector.event_generate('<<ComboboxSelected>>')
                root.update()
                assert load_preferences().image_fit == fit
                assert app.field_inputs[ids['CONTACT_NAME']].get() == 'Toolbar draft'
                check_scan_status(1)
                check_toolbar_layout(app)
                _, image_top = app.preview.coords('scan-image')
                if fit == 'Fit width':
                    assert image_top == 12 and app.preview.canvasy(0) == 0
                    assert app.preview.winfo_height() - app.scan_preview.height() > 24
                    ImageGrab.grab(window=app.root.winfo_id()).save(evidence / 'review-fit-width-900x620.png')
                else:
                    assert image_top == max(12, (app.preview.winfo_height() - app.scan_preview.height()) // 2)
        app.ruler_button.invoke()
        root.update()
        assert app.preview.find_withtag('reading-ruler')
        original_size = app.scan.size
        for control, turns in zip(app.rotation_buttons, (3, 1, 2), strict=True):
            control.invoke()
            assert app.preview_rotations[app.scan_pages[app.page_index]] == turns
        assert app.scan.size == original_size
        root.update()
        assert app.scan_preview and app.field_inputs[ids['CONTACT_NAME']].get() == 'Toolbar draft'
        assert 'Document 1/2' in app.scan_status.cget('text') and 'Image 1/2' in app.scan_status.cget('text')
        app.rotation_menu.invoke('Reset rotation')
        app.ruler_button.invoke()
        root.update()
        check_scan_status(1)
        assert values(workspace.request('read')) == initial, 'Toolbar actions changed Jet fields.'
        app.root.geometry('1120x720')
        root.update()
        check_toolbar_layout(app)
        assert check_scan_status(1) > initial_zoom
        assert sum(entry.winfo_y() + entry.winfo_height() <= viewport.winfo_height()
                   for entry in app.field_entries.values()) >= 12
        app.root.geometry('900x620')
        root.update()
        check_toolbar_layout(app)
        from PIL import ImageGrab
        evidence = Path(__file__).resolve().parents[1] / '.local/evidence'
        evidence.mkdir(parents=True, exist_ok=True)
        root.update()
        capture = ImageGrab.grab(window=app.root.winfo_id())
        band = app.review_toolbar
        x, y = band.winfo_rootx() - app.root.winfo_rootx(), band.winfo_rooty() - app.root.winfo_rooty()
        colors = capture.crop((x, y, x + band.winfo_width(), y + band.winfo_height())).getcolors(1_000_000)
        assert colors and len(colors) > 8, 'Toolbar widgets are mapped but visually obscured.'
        capture.save(evidence / 'review-toolbar-900x620.png')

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
            split = app.review_split
            sash = split.sashpos(0)
            x = next(x for x in range(sash - 2, sash + 6) if str(split.identify(x, 30)) == '0')
            split.event_generate('<ButtonPress-1>', x=x, y=30)
            split.event_generate('<B1-Motion>', x=x + 35, y=30)
            split.event_generate('<ButtonRelease-1>', x=x + 35, y=30)
            root.update()
            saved_width = load_preferences().form_width
            assert saved_width is not None and saved_width > sash
            assert split.sashpos(0) == saved_width
            invoke(app, 'Review preferences…')
            assert load_preferences().field_position == 'Right'
            assert load_preferences().form_width == saved_width
            root.update()
            assert split.winfo_width() - split.sashpos(0) == saved_width, (split.winfo_width(), split.sashpos(0), saved_width)

            reopened_window = Toplevel(root)
            try:
                reopened = ValidationApp(reopened_window, LegacyWorkspace(batch_id), legacy=True)
                reopened_window.geometry('900x620')
                root.update()
                reopened_split = reopened.review_split
                assert reopened_split.winfo_width() - reopened_split.sashpos(0) == saved_width
            finally:
                reopened_window.destroy()
        root.update()
        assert app.field_inputs[ids['CONTACT_NAME']].get() == 'Temporary draft'
        assert app.preview.winfo_rootx() + app.preview.winfo_width() < viewport.winfo_rootx()
        check_view_round_trip(app)

        last_field = app.field_entries[ids['INTERNAL_CUSTOMER_ID']]
        last_field.event_generate('<FocusIn>')
        root.update()
        assert viewport.yview()[0] > 0
        assert last_field.winfo_rooty() + last_field.winfo_height() <= viewport.winfo_rooty() + viewport.winfo_height()
        last_field.event_generate('<MouseWheel>', delta=120)
        root.update()
        assert viewport.yview()[1] < 1

        def confirm(name, value):
            app.field_inputs[ids[name]].set(value)
            press_field_enter(app, ids[name])
            assert app.field_inputs[ids[name]].get() == value, app.note.cget('text')

        app.field_inputs[ids['RECEIPT_DATE']].set('31/02/2024')
        press_field_enter(app, ids['RECEIPT_DATE'])
        assert 'valid date' in app.note.cget('text') and app.note.winfo_viewable()
        assert app.root.focus_get() == app.field_entries[ids['RECEIPT_DATE']]
        assert app.field_inputs[ids['RECEIPT_DATE']].get() == '31/02/2024'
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
        assert app.batch_header.cget('text') == expected_header
        check_scan_status(2)
        check_toolbar_layout(app)
        assert app.next.instate(('disabled',)) and app.previous.instate(('!disabled',))
        assert app.previous_scan_page.instate(('disabled',)) and app.next_scan_page.instate(('disabled',))
        assert app.field_inputs[ids['CONTACT_NAME']].get() == ''
        app.previous.invoke()
        assert app.field_inputs[ids['CONTACT_NAME']].get() == 'Unsaved contact draft'
        assert values(app.workspace.request('published')) == initial
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        invoke(app, 'Pause batch')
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
        invoke(app, 'Complete batch')
        final = values(workspace.request('published'))
        assert final[0] == saved[0]
        assert final[1] == {**saved[1], **{name: (value, 0) for name, value in second_values.items()}}
        monitor = LegacyMonitor()
        row, = monitor.batches('DONE', batch_search=str(batch_id))['batches']
        assert row['documents'] == 2
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        request = app.workspace.request

        def interrupted_export(action, **options):
            if action == 'record-export':
                raise WorkflowError('Simulated export status failure')
            return request(action, **options)

        with patch.object(app.workspace, 'request', side_effect=interrupted_export):
            invoke(app, 'Export PDFs')
        assert 'SQL did not mark the batch exported' in app.note.cget('text')
        assert app.note.winfo_viewable() and app.review_tabs.select() == str(app.thumbnail_tab)
        assert workspace.request('published')['batch']['state'] == 'DONE'
        destination = Path(__file__).resolve().parents[1] / '.local/legacy-pdf' / str(batch_id)
        output = {path.name: path.read_bytes() for path in destination.iterdir()}
        invoke(app, 'Export PDFs')
        assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
        assert {path.name: path.read_bytes() for path in destination.iterdir()} == output
        assert [len(PdfReader(file).pages) for file in sorted(destination.glob('*.pdf'))] == [1, 1]
        assert workspace.request('published')['batch']['state'] == 'EXPORTED'
        assert all(path.read_bytes() == data for path, data in scans.items())
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: side-by-side layout, scrolling, validation, drafts, resume, and export for {batch_id}.')


if __name__ == '__main__':
    exercise()
