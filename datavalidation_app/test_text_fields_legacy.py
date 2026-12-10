"""Isolated SQL/Jet/Tk acceptance for required document and batch text."""

import json
from pathlib import Path
from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def expect_rejected(action, message):
    try:
        action()
    except WorkflowError as error:
        assert message in str(error), str(error)
    else:
        raise AssertionError(f'Expected a validation error containing {message!r}.')


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(text_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing required text on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        fields = {field['name']: field for field in app.records[0]['fields']}
        ids = {name: field['id'] for name, field in fields.items()}
        assert fields['DOCUMENT_NOTE']['text_max_length'] == 24
        assert not fields['DOCUMENT_NOTE']['batch_field']
        assert fields['BATCH_NOTE']['text_max_length'] == 16
        assert fields['BATCH_NOTE']['batch_field']
        initial = values(workspace.request('published'))

        for name, value in [('DOCUMENT_NOTE', ''), ('DOCUMENT_NOTE', ' \u2003 '),
                            ('DOCUMENT_NOTE', 'A' * 25), ('DOCUMENT_NOTE', 'one\ntwo'),
                            ('BATCH_NOTE', 'A' * 17), ('BATCH_NOTE', 'A\x00B')]:
            expect_rejected(lambda: workspace.confirm(batch_id, 1, value, field_id=ids[name]),
                            'Enter required text on one line')
        assert values(workspace.request('read')) == initial

        first = "R\u00e9sum\u00e9 d'aujourd'hui".ljust(24, '!')
        second = 'Grupi i dyt\u00eb'
        shared = 'Shared batch 123'
        assert len(first) == 24 and len(shared) == 16
        app.field_inputs[ids['DOCUMENT_NOTE']].set(first)
        app.field_inputs[ids['BATCH_NOTE']].set(shared)
        app.show_document(2)
        assert app.field_inputs[ids['DOCUMENT_NOTE']].get() == ''
        assert app.field_inputs[ids['BATCH_NOTE']].get() == shared
        app.show_document(1)
        assert app.field_inputs[ids['DOCUMENT_NOTE']].get() == first

        for position, reference, document_type, note in [(1, '1234', 'Invoice', first),
                                                         (2, '5678', 'Other', second)]:
            app.show_document(position)
            for name, value in [('REFERENCE', reference), ('DOCUMENT_TYPE', document_type),
                                ('DOCUMENT_NOTE', note)]:
                app.field_inputs[ids[name]].set(value)
                app.confirm_field(ids[name])
        app.field_inputs[ids['BATCH_DATE']].set('29/02/2024')
        app.confirm_field(ids['BATCH_DATE'])
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
        app.field_inputs[ids['BATCH_NOTE']].set(shared)
        app.confirm_field(ids['BATCH_NOTE'])

        expected = values(workspace.request('read'))
        assert [row['DOCUMENT_NOTE'] for row in expected] == [(first, 0), (second, 0)]
        assert all(row['BATCH_NOTE'] == (shared, 0) for row in expected)
        assert values(workspace.request('published')) == initial
        app.pause()
        fresh = LegacyWorkspace(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and values(paused) == expected

        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        for position, note in [(1, first), (2, second)]:
            app.show_document(position)
            assert app.field_inputs[ids['DOCUMENT_NOTE']].get() == note
            assert app.field_inputs[ids['BATCH_NOTE']].get() == shared
        app.finish()
        done = fresh.request('published')
        assert done['batch']['state'] == 'DONE' and values(done) == expected
        monitor = LegacyMonitor().batch_snapshot(batch_id)
        notes = [next(field for field in doc['fields'] if field['name'] == 'DOCUMENT_NOTE')
                 for doc in monitor['documents']]
        assert [(field['field_type'], field['value'], field['status']) for field in notes] == [
            ('S', first, 0), ('S', second, 0)]
        batch_note = next(field for field in monitor['batch_fields'] if field['name'] == 'BATCH_NOTE')
        assert (batch_note['field_type'], batch_note['value'], batch_note['status']) == ('S', shared, 0)
        destination = export_batch(fresh)
        log = json.loads((destination / 'export-log.json').read_text(encoding='utf-8'))
        assert len(log['documents']) == 2 and len(list(destination.glob('*.pdf'))) == 2
        exported = fresh.request('published')
        assert exported['batch']['state'] == 'EXPORTED' and values(exported) == expected
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    report = {'passed': True, 'batch': batch_id, 'state': 'EXPORTED', 'pdfs': 2, 'source_unchanged': True}
    Path('.local/evidence/required-text-test.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'PASS: {batch_id} confirmed, published and exported required document and batch text.')


if __name__ == '__main__':
    exercise()
