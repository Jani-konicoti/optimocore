"""Exercise Monitor unlock and safe acquisition of unpublished Jet edits."""

from hashlib import sha256
import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, UnlockDialog
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing Monitor unlock on batch {batch_id}.', flush=True)
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    published, working = folder / 'Data.mdb', folder / f'{batch_id}.mdb'
    original = sha256(published.read_bytes()).digest()

    creds = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    credentials = (creds['app_user'], creds['app_password'])
    denied = f'rea_priority_{uuid4().hex[:12]}'
    denied_password = uuid4().hex
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', denied]
    subprocess.run(command, input=denied_password, text=True, check=True, timeout=30)
    root = Tk()
    try:
        monitor = LegacyMonitor()
        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        assert str(panel.batch_menu.entrycget('Unlock batch', 'state')) == 'disabled'
        ready = panel.visible_batches[str(batch_id)]
        expect_rejected(lambda: monitor.unlock_batch(batch_id, ready['row_version'], *credentials), 'locked batch')
        expect_rejected(lambda: monitor.unlock_batch(1001, ready['row_version'], *credentials), 'disposable')

        workspace.open_batch(batch_id)
        workspace.confirm(batch_id, 1, '1234')
        unpublished = sha256(working.read_bytes()).digest()
        assert unpublished != original
        panel.refresh()
        assert str(panel.batch_menu.entrycget('Unlock batch', 'state')) != 'disabled'
        held = panel.visible_batches[str(batch_id)]
        expect_rejected(lambda: monitor.unlock_batch(batch_id, ready['row_version'], *credentials), 'changed')
        expect_rejected(lambda: monitor.unlock_batch(batch_id, held['row_version'], denied, denied_password),
                        'unlock permission')
        assert monitor.batch_snapshot(batch_id)['batch']['locked']

        class SubmitUnlock(UnlockDialog):
            def body(self, master):
                focus = super().body(master)
                self.username.insert(0, credentials[0])
                self.password.insert(0, credentials[1])
                self.after(100, self.ok)
                return focus

        root.update()
        with patch('datavalidation_app.monitor.UnlockDialog', SubmitUnlock):
            panel.batch_menu.invoke('Unlock batch')
        assert str(panel.batch_menu.entrycget('Unlock batch', 'state')) == 'disabled'
        assert 'unlocked' in panel.note.cget('text')
        assert panel.table.set(str(batch_id), 'status') == 'IN_VALIDATION'
        assert sha256(published.read_bytes()).digest() == original
        assert sha256(working.read_bytes()).digest() == unpublished
        snapshot = monitor.batch_snapshot(batch_id)
        assert not snapshot['batch']['locked'] and snapshot['documents'][0]['fields'][0]['value'] != '1234'

        fresh = LegacyWorkspace(batch_id)
        view = ValidationApp(root, fresh, legacy=True)
        assert view.open_button.cget('text') == 'Resume batch'
        hidden = folder / f'{batch_id}.probe-missing.mdb'
        working.rename(hidden)
        try:
            expect_rejected(lambda: fresh.open_batch(batch_id), 'unpublished working copy is missing')
            assert not monitor.batch_snapshot(batch_id)['batch']['locked']
        finally:
            hidden.rename(working)

        view.open_batch()
        recovered = fresh.request('read')
        assert recovered['batch']['editable'] and recovered['documents'][0]['value'] == '1234'
        assert recovered['documents'][0]['status'] == 0
        assert sha256(published.read_bytes()).digest() == original
        expect_rejected(lambda: workspace.confirm(batch_id, 1, '9999'), 'Open the batch')
        expect_rejected(lambda: workspace.pause(batch_id), 'Open the batch')
        assert fresh.request('read')['documents'][0]['value'] == '1234'
        fresh.pause(batch_id)
        paused = fresh.request('published')
        assert paused['batch']['state'] == 'PAUSED' and paused['documents'][0]['value'] == '1234'
        fresh.open_batch(batch_id)
        fresh.confirm(batch_id, 2, '5678')
        fresh.finish(batch_id)
        done = monitor.batch_snapshot(batch_id)
        assert done['batch']['sql_state'] == 'DONE'
        assert [doc['fields'][0]['value'] for doc in done['documents']] == ['1234', '5678']

        tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        audit = [row for row in json.loads(tables['dbo.Operations'] or '[]')
                 if row['IDBatch'] == str(batch_id) and row['Activity'] == 'SBLOCCO BATCH']
        assert [(row['UserName'], row['Status']) for row in audit] == [(credentials[0], 'IN_VALIDATION')]
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} unlocked, resumed its unpublished Jet values, rejected stale edits, and reached DONE.')


if __name__ == '__main__':
    exercise()
