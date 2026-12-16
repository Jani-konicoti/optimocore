"""Exercise both completion destinations for the delivery-note SQL/Jet job."""

from pathlib import Path
from tkinter import Tk

from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import OUTPUT_ROOT, export_batch
from datavalidation_app.scan_pages import document_scan_pages
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import ROOT
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import LookupDialog, ValidationApp


def exercise_outcome(with_errors):
    workspace = LegacyWorkspace.create(demo_review=True)
    batch_id = workspace.batch_id
    print(f'Testing delivery note batch {batch_id} with errors={with_errors}.', flush=True)
    monitor = LegacyMonitor()
    process, = monitor.job_definition(batch_id)['processes']
    assert process['completed_with_errors'] != process['completed']
    initial = workspace.request('published')
    assert [len(document_scan_pages(doc)) for doc in initial['documents']] == [1, 2]
    scan_paths = {Path(path) for doc in initial['documents'] for path, _ in document_scan_pages(doc)}
    scans = {path: path.read_bytes() for path in scan_paths}
    root = Tk()
    try:
        root.geometry('1120x760')
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        root.update()
        fields = {field['name']: field for field in app.records[0]['fields']}
        assert len(fields) == 7 and sum(field['required'] for field in fields.values()) == 5
        assert sum(bool(field['options']) for field in fields.values()) == 2
        ids = {name: field['id'] for name, field in fields.items()}
        assert app.reference_error_button.winfo_viewable()

        def confirm(name, value):
            app.field_inputs[ids[name]].set(value)
            app.field_buttons[ids[name]].invoke()
            root.update()

        observed = []

        def choose_reference():
            dialog = next((widget for widget in root.winfo_children() if isinstance(widget, LookupDialog)), None)
            if dialog is None:
                return
            observed.extend(dialog.table.get_children())
            dialog.table.selection_set('1256')
            dialog.ok()

        for name, value in [('DOCUMENT_TYPE', 'Delivery note'), ('BATCH_DATE', '29/02/2024'),
                            ('DOCUMENT_DATE', '2024-02-28'), ('BATCH_CATEGORY', 'Urgent'),
                            ('DOCUMENT_NOTE', 'Signed at delivery')]:
            confirm(name, value)
        root.after(50, choose_reference)
        confirm('REFERENCE', '12')
        assert observed == ['1234', '1256']
        assert values(workspace.request('read'))[0]['BOX_CODE'] == ('306', 0)
        app.show_document(2)
        assert len(app.scan_pages) == 2
        assert app.field_inputs[ids['BATCH_DATE']].get() == '29/02/2024'
        confirm('REFERENCE', '9999')
        assert 'No matching references' in app.note.cget('text')
        assert values(workspace.request('read'))[1]['REFERENCE'] == ('WXYZ', 1)
        expect_rejected(lambda: workspace.mark_reference_error(batch_id, 2, '5678'), 'has a lookup match')
        expect_rejected(lambda: LegacyWorkspace(batch_id).mark_reference_error(batch_id, 2, '9999'),
                        'Open the batch before making changes')
        app.field_inputs[ids['REFERENCE']].set('9999')
        app.reference_error_button.invoke()
        assert app.finish_button.instate(('disabled',))
        assert app.finish_button.cget('text') == 'Complete with errors'
        marked = values(workspace.request('read'))
        assert marked[1]['REFERENCE'] == ('9999', -1) and marked[0]['REFERENCE'] == ('1256', 0)
        assert values(workspace.request('published')) == values(initial)
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
        app.pause_button.invoke()
        assert values(LegacyWorkspace(batch_id).request('published')) == marked

        fresh = LegacyWorkspace(batch_id)
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        app.show_document(2)
        confirm('DOCUMENT_TYPE', 'Invoice')
        confirm('DOCUMENT_DATE', '2024-02-29')
        if with_errors:
            confirm('BOX_CODE', '202')
        else:
            confirm('REFERENCE', '5678')
        assert app.finish_button.instate(('!disabled',))
        assert app.finish_button.cget('text') == ('Complete with errors' if with_errors else 'Complete batch')
        expected = values(fresh.request('read'))
        if with_errors:
            published_file = ROOT / '.local/legacy-validation' / str(batch_id) / 'Data.mdb'
            published_before = published_file.read_bytes()
            active_before, = monitor.batches(batch_search=str(batch_id))['batches']
            with published_file.open('rb'):
                expect_rejected(lambda: fresh.finish(batch_id), 'Cannot access the isolated')
            assert published_file.read_bytes() == published_before
            assert monitor.batches(batch_search=str(batch_id))['batches'] == [active_before]
            assert fresh.request('read')['batch']['editable'] and values(fresh.request('read')) == expected
        app.finish_button.invoke()
        published = LegacyWorkspace(batch_id).request('published')
        assert values(published) == expected
        assert not published['batch']['locked']
        state = process['completed_with_errors' if with_errors else 'completed']
        assert published['batch']['sql_state'] == state
        row, = monitor.batches(state, batch_search=str(batch_id))['batches']
        assert (row['documents'], row['pages'], row['images']) == (2, 3, 3)
        if with_errors:
            assert published['batch']['state'] == 'REVIEW_ERROR'
            assert expected[1]['REFERENCE'] == ('9999', -1)
            assert app.export_button.instate(('disabled',))
            expect_rejected(lambda: export_batch(fresh), 'Complete and unlock')
            assert not (OUTPUT_ROOT / str(batch_id)).exists()
        else:
            assert expected[1]['REFERENCE'] == ('5678', 0)
            destination = export_batch(fresh)
            assert [len(PdfReader(path).pages) for path in sorted(destination.glob('*.pdf'))] == [1, 2]
            assert fresh.request('published')['batch']['state'] == 'EXPORTED'
        assert all(path.read_bytes() == content for path, content in scans.items())
    finally:
        root.destroy()
    return batch_id


if __name__ == '__main__':
    source = fingerprint_source()
    try:
        success = exercise_outcome(with_errors=False)
        error = exercise_outcome(with_errors=True)
    finally:
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: normal export {success}, configured error exit {error}, source 1001 unchanged.')
