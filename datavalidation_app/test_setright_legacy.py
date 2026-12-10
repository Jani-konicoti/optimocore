"""Verify compiled-method SETRIGHT behavior in the standalone SQL/Jet workflow."""

from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(setright=True)
    batch_id = workspace.batch_id
    print(f'Testing SETRIGHT on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        fields = {field['name']: field for field in app.records[0]['fields']}
        document = fields['DOCUMENT_NUMBER']['id']
        shared = fields['BATCH_NUMBER']['id']
        reference = fields['REFERENCE']['id']
        assert fields['DOCUMENT_NUMBER']['setright_targets'] == [shared]
        assert fields['BATCH_NUMBER']['setright_targets'] == [shared, document]
        published = values(workspace.request('published'))

        app.show_document(2)
        initial = values(workspace.request('read'))
        expect_rejected(
            lambda: workspace.confirm(batch_id, 2, '7', field_id=shared, setright_drafts={document: 'bad'}),
            'exactly 9 digits',
        )
        assert values(workspace.request('read')) == initial

        app.field_inputs[document].set('000000222')
        app.field_inputs[shared].set('111')
        app.confirm_field(document)
        working = values(workspace.request('read'))
        assert working[1]['DOCUMENT_NUMBER'] == ('000000222', 0)
        assert [row['BATCH_NUMBER'] for row in working] == [('111', 1), ('111', 1)]
        assert working[0]['DOCUMENT_NUMBER'] == initial[0]['DOCUMENT_NUMBER']

        app.field_inputs[shared].set('7')
        app.field_inputs[document].set('000000333')
        app.confirm_field(shared)
        expected = values(workspace.request('read'))
        assert expected[1]['DOCUMENT_NUMBER'] == ('000000333', 0)
        assert [row['BATCH_NUMBER'] for row in expected] == [('007', 0), ('007', 0)]
        assert expected[0]['DOCUMENT_NUMBER'] == initial[0]['DOCUMENT_NUMBER']
        assert app.field_inputs[shared].get() == '007'
        assert app.field_inputs[document].get() == '000000333'
        assert values(workspace.request('published')) == published
        app.pause()

        fresh = LegacyWorkspace(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and values(paused) == expected
        snapshot = LegacyMonitor().batch_snapshot(batch_id)
        assert [(field['name'], field['value'], field['status']) for field in snapshot['batch_fields']] == [
            ('BATCH_NUMBER', '007', 0),
        ]
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        assert values(fresh.request('read')) == expected
        fresh.confirm(batch_id, 1, '000000123', field_id=document)
        fresh.confirm(batch_id, 1, '1234', field_id=reference)
        fresh.confirm(batch_id, 2, '5678', field_id=reference)
        fresh.finish(batch_id)
        done = fresh.request('published')
        assert done['batch']['state'] == 'DONE'
        assert [row['DOCUMENT_NUMBER'] for row in values(done)] == [('000000123', 0), ('000000333', 0)]
        assert [row['BATCH_NUMBER'] for row in values(done)] == [('007', 0), ('007', 0)]
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} published the shared and document SETRIGHT values and reached DONE.')


if __name__ == '__main__':
    exercise()
