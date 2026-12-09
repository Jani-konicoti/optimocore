"""Isolated SQL/Jet/Tk acceptance for document dates and shared lists."""

import json
from pathlib import Path
from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def values(snapshot):
    return [{field['name']: (field['value'], field['status']) for field in doc['fields']}
            for doc in snapshot['documents']]


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(field_scopes=True)
    batch_id = workspace.batch_id
    print(f'Testing document dates and shared dropdown on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        fields = {field['name']: field for field in app.records[0]['fields']}
        assert len(fields) == 5
        ids = {name: field['id'] for name, field in fields.items()}
        assert not fields['DOCUMENT_DATE']['batch_field']
        assert fields['BATCH_CATEGORY']['batch_field']
        assert fields['BATCH_CATEGORY']['options'] == ['Standard', 'Urgent']
        initial = values(workspace.request('read'))
        for name, value in [('DOCUMENT_DATE', ''), ('DOCUMENT_DATE', '29/02/2024'),
                            ('DOCUMENT_DATE', '2025-02-29'), ('DOCUMENT_DATE', '2024-04-31'),
                            ('BATCH_CATEGORY', ''), ('BATCH_CATEGORY', 'urgent'),
                            ('BATCH_CATEGORY', 'Unknown')]:
            try:
                workspace.confirm(batch_id, 1, value, field_id=ids[name])
            except WorkflowError:
                pass
            else:
                raise AssertionError(f'Accepted invalid {name}: {value!r}')
        assert values(workspace.request('read')) == initial

        # A shared draft follows document navigation; document dates stay separate.
        app.field_inputs[ids['BATCH_CATEGORY']].set('Urgent')
        app.field_inputs[ids['DOCUMENT_DATE']].set('2024-02-29')
        app.show_document(2)
        assert app.field_inputs[ids['BATCH_CATEGORY']].get() == 'Urgent'
        assert app.field_inputs[ids['DOCUMENT_DATE']].get() == ''
        app.show_document(1)
        assert app.field_inputs[ids['DOCUMENT_DATE']].get() == '2024-02-29'

        for position, ref, kind, date in [(1, '1234', 'Invoice', '2024-02-29'),
                                         (2, '5678', 'Delivery note', '2024-03-01')]:
            app.show_document(position)
            for name, value in [('REFERENCE', ref), ('DOCUMENT_TYPE', kind),
                                ('DOCUMENT_DATE', date)]:
                app.field_inputs[ids[name]].set(value)
                app.confirm_field(ids[name])
        app.field_inputs[ids['BATCH_DATE']].set('29/02/2024')
        app.confirm_field(ids['BATCH_DATE'])
        try:
            workspace.finish(batch_id)
        except WorkflowError:
            pass
        else:
            raise AssertionError('An unconfirmed shared category allowed completion.')
        app.field_inputs[ids['BATCH_CATEGORY']].set('Urgent')
        app.confirm_field(ids['BATCH_CATEGORY'])
        expected = values(workspace.request('read'))
        assert [doc['DOCUMENT_DATE'] for doc in expected] == [('2024-02-29', 0), ('2024-03-01', 0)]
        assert all(doc['BATCH_CATEGORY'] == ('Urgent', 0) for doc in expected)
        assert values(workspace.request('published')) == initial
        app.pause()
        fresh = LegacyWorkspace(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
        assert values(paused) == expected

        # Reconstruct the UI and change the shared value from the other document.
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        app.show_document(1)
        assert app.field_inputs[ids['DOCUMENT_DATE']].get() == '2024-02-29'
        app.show_document(2)
        assert app.field_inputs[ids['DOCUMENT_DATE']].get() == '2024-03-01'
        app.field_inputs[ids['BATCH_CATEGORY']].set('Standard')
        app.confirm_field(ids['BATCH_CATEGORY'])
        app.show_document(1)
        assert app.field_inputs[ids['BATCH_CATEGORY']].get() == 'Standard'
        app.finish()
        done = LegacyWorkspace(batch_id).request('published')
        assert done['batch']['state'] == 'DONE' and not done['batch']['locked']
        for doc in expected:
            doc['BATCH_CATEGORY'] = ('Standard', 0)
        assert values(done) == expected
        # Monitor's independent published reader must see the same field scopes.
        monitor = LegacyMonitor().batch_snapshot(batch_id)
        assert len(monitor['batch_fields']) == 2
        assert {field['name']: field['value'] for field in monitor['batch_fields']} == {
            'BATCH_DATE': '29/02/2024', 'BATCH_CATEGORY': 'Standard'}
        destination = export_batch(LegacyWorkspace(batch_id))
        log = json.loads((destination / 'export-log.json').read_text(encoding='utf-8'))
        assert len(log['documents']) == 2
        exported = LegacyWorkspace(batch_id).request('published')
        assert exported['batch']['state'] == 'EXPORTED' and not exported['batch']['locked']
        assert values(exported) == expected
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    report = {'passed': True, 'batch': batch_id, 'state': 'EXPORTED',
              'values': expected, 'source_unchanged': True}
    Path('.local/evidence/field-scopes-test.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'PASS: {batch_id} retained separate dates and one shared dropdown after publication and reopen.')


if __name__ == '__main__':
    exercise()
