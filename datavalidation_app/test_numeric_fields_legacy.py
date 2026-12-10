"""Isolated SQL/Jet/Tk acceptance for configured numeric document fields."""

import json
from pathlib import Path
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
    workspace = LegacyWorkspace.create(numeric_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing configured decimals on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        fields = {field['name']: field for field in app.records[0]['fields']}
        amount = fields['DOCUMENT_AMOUNT']
        field_id = amount['id']
        assert amount['number_format'] == {'decimals': 2, 'separator': ','}
        assert amount['digits'] == 8 and not amount['batch_field']
        initial = values(workspace.request('published'))
        for invalid in ('', ' ', '12.34', '1,234', '1,', ',5', '1,2,3', '-2', '+2',
                        '1e2', '1 000', '1\n', '\u0661,2'):
            expect_rejected(lambda: workspace.confirm(batch_id, 1, invalid, field_id=field_id),
                            'using')
        expect_rejected(lambda: workspace.confirm(batch_id, 1, '123456,78', field_id=field_id),
                        'at most 8 characters')
        assert values(workspace.request('read')) == initial

        first, second = '00123,40', '17'
        for position, reference in [(1, '1234'), (2, '5678')]:
            app.show_document(position)
            app.field_inputs[fields['REFERENCE']['id']].set(reference)
            app.confirm_field(fields['REFERENCE']['id'])
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')

        app.field_inputs[field_id].set(second)
        app.show_document(1)
        assert app.field_inputs[field_id].get() == ''
        app.field_inputs[field_id].set(first)
        app.confirm_field(field_id)
        app.show_document(2)
        assert app.field_inputs[field_id].get() == second
        app.confirm_field(field_id)
        expected = values(workspace.request('read'))
        assert [row['DOCUMENT_AMOUNT'] for row in expected] == [(first, 0), (second, 0)]
        assert values(workspace.request('published')) == initial
        app.pause()
        fresh = LegacyWorkspace(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and values(paused) == expected

        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        for position, value in [(1, first), (2, second)]:
            app.show_document(position)
            assert app.field_inputs[field_id].get() == value
        app.finish()
        done = fresh.request('published')
        assert done['batch']['state'] == 'DONE' and values(done) == expected
        monitor = LegacyMonitor()
        snapshot = monitor.batch_snapshot(batch_id)
        confirmed = [next(field for field in doc['fields'] if field['name'] == 'DOCUMENT_AMOUNT')
                     for doc in snapshot['documents']]
        assert [(field['field_type'], field['value'], field['status']) for field in confirmed] == [
            ('N', first, 0), ('N', second, 0)]
        inputs = ROOT / '.local/documents/1001'
        before = fingerprint([batch_id], inputs)
        definition = monitor.job_definition(batch_id)
        settings = next(field for field in definition['fields'] if field['name'] == 'DOCUMENT_AMOUNT')
        assert (settings['max_length'], settings['decimals'], settings['decimal_separator']) == (8, 2, ',')
        assert 'value' not in settings
        inspector = Toplevel(root)
        inspector.withdraw()
        viewer = JobInspector(inspector, definition)
        viewer.fields.selection_set(str(definition['fields'].index(settings)))
        viewer.fields.event_generate('<<TreeviewSelect>>')
        root.update()
        details = dict(table_rows(viewer.field_details))
        assert (details['Decimal places'], details['Decimal separator']) == ('2', ',')
        inspector.destroy()
        assert fingerprint([batch_id], inputs) == before
        destination = export_batch(fresh)
        log = json.loads((destination / 'export-log.json').read_text(encoding='utf-8'))
        assert len(log['documents']) == 2 and len(list(destination.glob('*.pdf'))) == 2
        exported = fresh.request('published')
        assert exported['batch']['state'] == 'EXPORTED' and values(exported) == expected
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    report = {'passed': True, 'batch': batch_id, 'state': 'EXPORTED', 'pdfs': 2, 'source_unchanged': True}
    Path('.local/evidence/numeric-fields-test.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'PASS: {batch_id} validated, published and exported its configured numeric fields.')


if __name__ == '__main__':
    exercise()
