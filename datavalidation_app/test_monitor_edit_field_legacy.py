"""Verify single-note Monitor publishing on a disposable SQL/Jet batch."""

import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import EditFieldDialog, LegacyMonitor, MonitorPanel
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(text_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor note edit on {batch_id}.', flush=True)
    monitor = LegacyMonitor()
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    denied = f'rea_priority_{uuid4().hex[:12]}', uuid4().hex
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', denied[0]]
    subprocess.run(command, input=denied[1], text=True, check=True, timeout=30)
    root = Tk()
    try:
        def row():
            return monitor.batches(batch_search=str(batch_id))['batches'][0]

        def stored():
            return fingerprint([batch_id], ROOT / '.local/documents/1001')

        field_id = monitor.batch_snapshot(batch_id)['batch']['editable_note']['id']

        def edit(version, *, value='Updated note', login=actor, field=field_id, document=1):
            return monitor.edit_field(batch_id, document, field, value, version, *login)

        initial = row()['row_version']
        before = stored()
        expect_rejected(lambda: monitor.edit_field(1001, 1, field_id, 'Forbidden', initial, *actor), 'disposable')
        expect_rejected(lambda: edit(initial, login=denied), 'field edit permission')
        expect_rejected(lambda: edit(initial, value='x' * 25), 'one line')
        expect_rejected(lambda: edit(initial, field=field_id + 10000), 'editable document note')
        expect_rejected(lambda: edit(initial, document=10000), 'could not be identified')
        assert stored() == before

        monitor.assign_batch(batch_id, denied[0], initial, *actor)
        assigned = row()['row_version']
        expect_rejected(lambda: edit(initial), 'changed')
        expect_rejected(lambda: edit(assigned), 'assigned or site-eligible reviewer')
        monitor.assign_batch(batch_id, '', assigned, *actor)

        workspace.open_batch(batch_id)
        workspace.confirm(batch_id, 1, 'Unpublished note', field_id=field_id)
        locked = row()['row_version']
        before = stored()
        expect_rejected(lambda: edit(locked), 'locked')
        assert stored() == before
        monitor.unlock_batch(batch_id, locked, *actor)
        before = stored()
        expect_rejected(lambda: edit(row()['row_version']), 'unpublished')
        assert stored() == before
        recovered = LegacyWorkspace(batch_id)
        recovered.open_batch(batch_id)
        assert values(recovered.request('read'))[0]['DOCUMENT_NOTE'] == ('Unpublished note', 0)
        recovered.pause(batch_id)
        expected = values(recovered.request('published'))
        paused_version = row()['row_version']
        before = stored()
        assert edit(paused_version, value='Unpublished note') == {'changed': False}
        assert stored() == before

        published = ROOT / '.local/legacy-validation' / str(batch_id) / 'Data.mdb'
        # On Windows, this read handle permits reads but blocks replacing the file.
        with published.open('rb'):
            expect_rejected(lambda: edit(paused_version), 'Cannot access the isolated')
        assert stored() == before, 'Blocked publication must restore the working copy and SQL rows.'

        class SubmitNote(EditFieldDialog):
            def body(self, master):
                control = super().body(master)
                self.value.delete(0, 'end')
                self.value.insert(0, 'Updated note')
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(50, self.ok)
                return control

        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.explore_batch()
        explorer = panel.table_explorer
        root.update()
        assert explorer.edit_button.instate(('!disabled',))
        with patch('datavalidation_app.monitor.EditFieldDialog', SubmitNote):
            explorer.edit_button.invoke()
        assert 'marked pending' in explorer.feedback.cget('text'), explorer.feedback.cget('text')
        expected[0]['DOCUMENT_NOTE'] = ('Updated note', 1)
        assert values(recovered.request('published')) == expected
        snapshot = explorer.snapshot
        assert snapshot['batch']['sql_state'] == 'PAUSED' and not snapshot['batch']['locked']
        assert row()['row_version'] != paused_version
        audit = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        events = [event for event in json.loads(audit['dbo.Operations'])
                  if event['IDBatch'] == str(batch_id) and event['Activity'] == 'MODIFICA CAMPO']
        assert [(event['UserName'], event['Status'], event['Notes']) for event in events] == [
            (actor[0], 'PAUSED', 'Document 1 / DOCUMENT_NOTE')]
        recovered.open_batch(batch_id)
        assert values(recovered.request('read')) == expected
        recovered.pause(batch_id)
        assert not monitor.batch_snapshot(1001)['batch']['editable_note']
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} published only the selected note, preserved review recovery, and recorded one audit.')


if __name__ == '__main__':
    exercise()
