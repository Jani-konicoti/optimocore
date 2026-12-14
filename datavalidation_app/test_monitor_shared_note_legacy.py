"""Authorized Monitor shared-note publication and re-review on disposable data."""

import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import EditFieldDialog, LegacyMonitor, MonitorPanel
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import ROOT, POWERSHELL, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(text_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor shared-note editing on {batch_id}.', flush=True)
    monitor = LegacyMonitor()
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    denied = 'rea_priority_' + uuid4().hex[:12], uuid4().hex
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', denied[0]]
    subprocess.run(command, input=denied[1], text=True, check=True, timeout=30)
    root = Tk()
    try:
        def row():
            return monitor.batches(batch_search=str(batch_id))['batches'][0]

        def stored():
            return fingerprint([batch_id], ROOT / '.local/documents/1001')

        initial = workspace.request('published')
        fields = {f['name']: f for f in initial['documents'][0]['fields']}
        ids = {name: field['id'] for name, field in fields.items()}
        note_id = ids['BATCH_NOTE']
        new_value = "R\u00e9sum\u00e9 d'\u00eb"

        def edit(value=new_value, version=None, *, login=actor, document=0, field=note_id):
            return monitor.edit_field(batch_id, document, field, value, version or row()['row_version'], *login)

        before = stored()
        expect_rejected(lambda: edit(login=denied), 'field edit permission')
        for invalid in ('', '  ', 'x'*17, 'one\ntwo', 'a\x00b'):
            expect_rejected(lambda: edit(value=invalid), 'required text')
        expect_rejected(lambda: edit(document=1), 'editable document note')
        expect_rejected(lambda: edit(field=ids['DOCUMENT_NOTE']), 'editable document note')
        expect_rejected(lambda: monitor.edit_field(1001, 0, note_id, 'Forbidden', row()['row_version'], *actor), 'disposable')
        assert stored() == before

        # Prepare a completely reviewed PAUSED batch, with one shared Jet note row.
        workspace.open_batch(batch_id)
        for position, reference, kind, text in [(1, '1234', 'Invoice', 'First document'),
                                                 (2, '5678', 'Other', 'Second document')]:
            for name, value in [('REFERENCE', reference), ('DOCUMENT_TYPE', kind), ('DOCUMENT_NOTE', text)]:
                workspace.confirm(batch_id, position, value, field_id=ids[name])
        workspace.confirm(batch_id, 1, '29/02/2024', field_id=ids['BATCH_DATE'])
        workspace.confirm(batch_id, 1, 'Shared original', field_id=note_id)
        expect_rejected(lambda: edit(), 'locked')
        monitor.unlock_batch(batch_id, row()['row_version'], *actor)
        before = stored()
        expect_rejected(lambda: edit(), 'unpublished')
        assert stored() == before
        workspace = LegacyWorkspace(batch_id)
        workspace.open_batch(batch_id)
        assert values(workspace.request('read'))[0]['BATCH_NOTE'] == ('Shared original', 0)
        workspace.pause(batch_id)
        expected = values(workspace.request('published'))
        version = row()['row_version']
        before = stored()
        assert edit('Shared original', version) == {'changed': False}
        assert stored() == before
        # A blocked publication must roll SQL and the old working file back as well.
        published = ROOT / '.local/legacy-validation' / str(batch_id) / 'Data.mdb'
        with published.open('rb'):
            expect_rejected(lambda: edit(version=version), 'Cannot access the isolated')
        assert stored() == before

        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.explore_batch()
        explorer = panel.table_explorer
        explorer.tree.selection_set('d-2')
        explorer.show_selection()
        root.update()
        assert explorer.edit_batch_button.instate(('!disabled',))
        before = stored()
        with patch('datavalidation_app.monitor.EditFieldDialog') as dialog:
            dialog.return_value.result = None
            explorer.edit_batch_button.invoke()
        assert stored() == before

        class SubmitSharedNote(EditFieldDialog):
            def body(self, master):
                control = super().body(master)
                assert self.batch['document'] == 0 and self.batch['max_length'] == 16
                self.value.delete(0, 'end')
                self.value.insert(0, new_value)
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(50, self.ok)
                return control

        with patch('datavalidation_app.monitor.EditFieldDialog', SubmitSharedNote):
            explorer.edit_batch_button.invoke()
        assert 'Shared batch note published' in explorer.feedback.cget('text'), explorer.feedback.cget('text')
        assert explorer.current_document == 2 and explorer.field_tabs.index('current') == 1
        for document in expected:
            document['BATCH_NOTE'] = (new_value, 1)
        actual = values(LegacyWorkspace(batch_id).request('published'))
        assert actual == expected, 'Only the shared note should change.'
        assert row()['sql_status'] == 'PAUSED' and row()['row_version'] != version
        shared_rows = [f for f in explorer.snapshot['batch_fields'] if f['name'] == 'BATCH_NOTE']
        assert len(shared_rows) == 1 and shared_rows[0]['value'] == new_value and shared_rows[0]['status'] == 1
        expect_rejected(lambda: edit('Stale edit', version), 'changed')

        fresh = LegacyWorkspace(batch_id)
        fresh.open_batch(batch_id)
        assert values(fresh.request('read')) == expected
        expect_rejected(lambda: fresh.finish(batch_id), 'Confirm every document')
        fresh.confirm(batch_id, 2, new_value, field_id=note_id)
        fresh.finish(batch_id)
        for document in expected:
            document['BATCH_NOTE'] = (new_value, 0)
        assert values(LegacyWorkspace(batch_id).request('published')) == expected
        assert not monitor.batch_snapshot(batch_id)['batch']['editable_batch_note']
        expect_rejected(lambda: edit('Forbidden done'), 'READY or PAUSED')
        destination = export_batch(LegacyWorkspace(batch_id))
        assert len(list(destination.glob('*.pdf'))) == 2 and row()['sql_status'] == 'EXPORTED'
        assert values(LegacyWorkspace(batch_id).request('published')) == expected
        tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        audit = [e for e in json.loads(tables['dbo.Operations'] or '[]')
                 if e['IDBatch'] == str(batch_id) and e['Activity'] == 'MODIFICA CAMPO']
        assert [(e['UserName'], e['Status'], e['Notes']) for e in audit] == [(actor[0], 'PAUSED', 'Batch / BATCH_NOTE')]
        assert not monitor.batch_snapshot(1001)['batch']['editable_batch_note']
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == source
    report = {'passed': True, 'batch': batch_id, 'state': 'EXPORTED', 'audit_count': 1,
              'source_unchanged': True, 'scope': 'Standalone shared plain-text note; no vendor runtime execution.'}
    (ROOT / '.local/evidence/monitor-shared-note-test.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    exercise()
