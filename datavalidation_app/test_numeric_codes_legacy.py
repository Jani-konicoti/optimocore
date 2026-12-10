"""Isolated SQL/Jet/Tk acceptance for fixed-length and padded numeric fields."""

from tkinter import Tk, Toplevel

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.monitor_job import JobInspector
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_job_legacy import table_rows
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(numeric_codes=True)
    batch_id = workspace.batch_id
    print(f'Testing numeric codes on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        fields = {field['name']: field for field in app.records[0]['fields']}
        document = fields['DOCUMENT_NUMBER']['id']
        shared = fields['BATCH_NUMBER']['id']
        reference = fields['REFERENCE']['id']
        initial = values(workspace.request('published'))
        for field_id, invalid, message in (
            (document, '', 'using digits'),
            (document, '12345678', 'exactly 9 digits'),
            (document, '0012345678', 'at most 9 characters'),
            (document, '000123,45', 'using digits'),
            (shared, '', 'using digits'),
            (shared, ' 7', 'using digits'),
            (shared, '-7', 'using digits'),
            (shared, '7.2', 'using digits'),
            (shared, '1234', 'at most 3 characters'),
        ):
            expect_rejected(lambda: workspace.confirm(batch_id, 1, invalid, field_id=field_id), message)
        assert values(workspace.request('read')) == initial

        for position, ref, code in [(1, '1234', '000000123'), (2, '5678', '987654321')]:
            app.show_document(position)
            app.field_inputs[reference].set(ref)
            app.confirm_field(reference)
            app.field_inputs[document].set(code)
            app.confirm_field(document)
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')

        app.field_inputs[shared].set('7')
        app.confirm_field(shared)
        assert app.field_inputs[shared].get() == '007'
        app.show_document(1)
        assert app.field_inputs[shared].get() == '007'
        assert app.field_inputs[document].get() == '000000123'
        expected = values(workspace.request('read'))
        assert [row['DOCUMENT_NUMBER'] for row in expected] == [('000000123', 0), ('987654321', 0)]
        assert [row['BATCH_NUMBER'] for row in expected] == [('007', 0), ('007', 0)]
        assert values(workspace.request('published')) == initial
        app.pause()
        fresh = LegacyWorkspace(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and values(paused) == expected

        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        for position, code in [(1, '000000123'), (2, '987654321')]:
            app.show_document(position)
            assert app.field_inputs[document].get() == code
            assert app.field_inputs[shared].get() == '007'
        app.finish()
        assert fresh.request('published')['batch']['state'] == 'DONE'
        assert values(fresh.request('published')) == expected

        monitor = LegacyMonitor()
        before = fingerprint([batch_id], ROOT / '.local/documents/1001')
        snapshot = monitor.batch_snapshot(batch_id)
        assert [(row['name'], row['value'], row['status']) for row in snapshot['batch_fields']] == [
            ('BATCH_NUMBER', '007', 0),
        ]
        definition = monitor.job_definition(batch_id)
        by_name = {field['name']: field for field in definition['fields']}
        assert by_name['DOCUMENT_NUMBER']['fixed_length'] == 9
        assert by_name['BATCH_NUMBER']['batch_field'] and by_name['BATCH_NUMBER']['has_numeric_preprocessor']
        inspector = Toplevel(root)
        inspector.withdraw()
        viewer = JobInspector(inspector, definition)
        viewer.fields.selection_set(str(definition['fields'].index(by_name['BATCH_NUMBER'])))
        viewer.fields.event_generate('<<TreeviewSelect>>')
        root.update()
        details = dict(table_rows(viewer.field_details))
        assert (details['Fixed length'], details['Manual source (M)'], details['Preprocessing configured']) == ('3', 'Yes', 'Yes')
        assert fingerprint([batch_id], ROOT / '.local/documents/1001') == before
        destination = export_batch(fresh)
        assert len(list(destination.glob('*.pdf'))) == 2
        exported = fresh.request('published')
        assert exported['batch']['state'] == 'EXPORTED' and values(exported) == expected
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} persisted the fixed document numbers and shared zero-padded number through export.')


if __name__ == '__main__':
    exercise()
