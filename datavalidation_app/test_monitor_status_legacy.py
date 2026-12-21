"""Verify bounded Monitor status changes, reviewer access, and recovery."""

from hashlib import sha256
import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, StatusDialog
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def status_audit(batch_id):
    tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
    return [row for row in json.loads(tables['dbo.Operations'] or '[]')
            if row['IDBatch'] == str(batch_id) and row['Activity'] == 'CAMBIA STATO']


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing Monitor status change on batch {batch_id}.', flush=True)
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    published, working = folder / 'Data.mdb', folder / f'{batch_id}.mdb'
    original_published = sha256(published.read_bytes()).digest()

    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    reviewer = f'rea_priority_{uuid4().hex[:12]}'
    reviewer_password = uuid4().hex
    review_login = {'username': reviewer, 'password': reviewer_password}
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', reviewer]
    subprocess.run(command, input=reviewer_password, text=True, check=True, timeout=30)
    root = Tk()
    try:
        monitor = LegacyMonitor()
        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        assert str(panel.batch_menu.entrycget('Change status', 'state')) != 'disabled'
        initial = panel.visible_batches[str(batch_id)]
        assert initial['sql_status'] == 'READY'
        assert {row['name'] for row in monitor.job_definition(batch_id)['statuses']} == {'READY', 'PAUSED', 'DONE'}

        expect_rejected(lambda: monitor.set_status(batch_id, 'IN_VALIDATION', initial['row_version'], *actor),
                        'configured status')
        expect_rejected(lambda: monitor.set_status(batch_id, 'PAUSED', initial['row_version'], reviewer, reviewer_password),
                        'status permission')
        expect_rejected(lambda: monitor.set_status(1001, 'PAUSED', initial['row_version'], *actor), 'disposable')

        monitor.assign_batch(batch_id, reviewer, initial['row_version'], *actor)
        assigned = monitor.batches(batch_search=str(batch_id))['batches'][0]
        expect_rejected(lambda: monitor.set_status(batch_id, 'PAUSED', initial['row_version'], *actor), 'changed')

        class SubmitStatus(StatusDialog):
            def body(self, master):
                control = super().body(master)
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(100, self.submit)
                return control

            def submit(self):
                self.validate()
                if 'PAUSED' in self.destinations:
                    self.status.set('PAUSED')
                    self.ok()
                else:
                    self.cancel()

        panel.refresh()
        panel.table.selection_set(str(batch_id))
        root.update()
        with patch('datavalidation_app.monitor.StatusDialog', SubmitStatus):
            panel.batch_menu.invoke('Change status')
        assert panel.table.set(str(batch_id), 'status') == 'PAUSED', panel.note.cget('text')
        paused = panel.visible_batches[str(batch_id)]
        assert monitor.set_status(batch_id, 'PAUSED', paused['row_version'], *actor) == {
            'changed': False, 'status': 'PAUSED'}
        assert sha256(published.read_bytes()).digest() == original_published

        workspace.open_batch(batch_id, review_login=review_login)
        workspace.confirm(batch_id, 1, '1234')
        unpublished = sha256(working.read_bytes()).digest()
        assert unpublished != original_published
        held = monitor.batches(batch_search=str(batch_id))['batches'][0]
        expect_rejected(lambda: monitor.set_status(batch_id, 'DONE', held['row_version'], *actor), 'locked')
        expect_rejected(lambda: monitor.status_options(batch_id, held['row_version'], *actor), 'locked')
        monitor.unlock_batch(batch_id, held['row_version'], *actor)
        assert sha256(published.read_bytes()).digest() == original_published
        assert sha256(working.read_bytes()).digest() == unpublished
        unlocked = monitor.batches(batch_search=str(batch_id))['batches'][0]
        expect_rejected(lambda: monitor.set_status(batch_id, 'DONE', unlocked['row_version'], *actor), 'unpublished')
        expect_rejected(lambda: monitor.status_options(batch_id, unlocked['row_version'], *actor), 'unpublished')

        resumed = LegacyWorkspace(batch_id)
        resumed.open_batch(batch_id, review_login=review_login)
        recovered = resumed.request('read')
        assert recovered['documents'][0]['value'] == '1234' and recovered['documents'][0]['status'] == 0
        resumed.pause(batch_id)
        resumed.open_batch(batch_id, review_login=review_login)
        resumed.confirm(batch_id, 2, '5678')
        resumed.finish(batch_id)
        final = monitor.batch_snapshot(batch_id)
        assert final['batch']['sql_state'] == 'DONE'
        assert [doc['fields'][0]['value'] for doc in final['documents']] == ['1234', '5678']

        events = sorted(status_audit(batch_id), key=lambda row: row['IDOperation'])
        assert [(row['UserName'], row['Status'], row['Notes']) for row in events] == [
            (actor[0], 'READY', 'READY -> PAUSED')]
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} changed READY to PAUSED, rejected stale/locked/unauthorized writes, '
          'recovered unpublished reviewer work, and finished DONE.')


if __name__ == '__main__':
    exercise()
