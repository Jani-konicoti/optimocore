"""Verify Monitor assignment, authorization, and assigned review on an isolated batch."""

from hashlib import sha256
import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import AssigneeDialog, LegacyMonitor, MonitorPanel, ReviewLoginDialog
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing Monitor assignment on batch {batch_id}.', flush=True)
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    hashes = {path: sha256(path.read_bytes()).digest() for path in folder.iterdir() if path.is_file()}
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    reviewer = f'rea_priority_{uuid4().hex[:12]}'
    reviewer_password = uuid4().hex
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', reviewer]
    subprocess.run(command, input=reviewer_password, text=True, check=True, timeout=30)
    root = Tk()
    try:
        monitor = LegacyMonitor()
        monitor_panel = MonitorPanel(root, monitor)
        monitor_panel.batch_search.insert(0, str(batch_id))
        monitor_panel.refresh()
        monitor_panel.table.selection_set(str(batch_id))
        monitor_panel.update_selection()
        assert str(monitor_panel.batch_menu.entrycget('Assegna operatore', 'state')) != 'disabled'
        original = monitor_panel.visible_batches[str(batch_id)]
        assert reviewer in monitor.reviewers(batch_id)
        expect_rejected(lambda: monitor.assign_batch(batch_id, reviewer, original['row_version'], reviewer, reviewer_password),
                        'assignment permission')
        expect_rejected(lambda: monitor.assign_batch(batch_id, reviewer + 'missing', original['row_version'], *actor),
                        'active DataValidation reviewer')
        expect_rejected(lambda: monitor.assign_batch(1001, reviewer, original['row_version'], *actor), 'disposable')

        class SubmitAssignment(AssigneeDialog):
            def body(self, master):
                control = super().body(master)
                self.assignee.set(reviewer)
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(100, self.ok)
                return control

        root.update()
        with patch('datavalidation_app.monitor.AssigneeDialog', SubmitAssignment):
            monitor_panel.batch_menu.invoke('Assegna operatore')
        assert monitor_panel.table.set(str(batch_id), 'assignee') == reviewer
        assigned = monitor_panel.visible_batches[str(batch_id)]
        assert assigned['sql_status'] == original['sql_status'] == 'READY'
        assert {path: sha256(path.read_bytes()).digest() for path in hashes} == hashes
        expect_rejected(lambda: monitor.assign_batch(batch_id, '', original['row_version'], *actor), 'changed')
        assert monitor.assign_batch(batch_id, reviewer, assigned['row_version'], *actor)['changed'] is False
        expect_rejected(lambda: workspace.open_batch(batch_id), 'assigned fixture reviewer')

        class SubmitReviewer(ReviewLoginDialog):
            def body(self, master):
                control = super().body(master)
                assert self.username.get() == reviewer
                self.password.insert(0, reviewer_password)
                self.after(100, self.ok)
                return control

        app = ValidationApp(root, workspace, legacy=True)
        with patch('datavalidation_app.ui.ReviewLoginDialog', SubmitReviewer):
            app.open_batch()
        assert app.active
        active = monitor.batches(batch_search=str(batch_id))['batches'][0]
        expect_rejected(lambda: monitor.assign_batch(batch_id, '', active['row_version'], *actor), 'locked')
        workspace.confirm(batch_id, 1, '1234')
        workspace.pause(batch_id)
        paused = monitor.batches(batch_search=str(batch_id))['batches'][0]
        assert paused['assignee'] == reviewer and paused['sql_status'] == 'PAUSED'
        assert monitor.assign_batch(batch_id, '', paused['row_version'], *actor) == {'changed': True, 'assignee': ''}
        workspace.open_batch(batch_id)
        assert workspace.request('read')['documents'][0]['value'] == '1234'
        workspace.confirm(batch_id, 2, '5678')
        workspace.finish(batch_id)
        published = monitor.batch_snapshot(batch_id)
        assert published['batch']['sql_state'] == 'DONE'
        assert [doc['fields'][0]['value'] for doc in published['documents']] == ['1234', '5678']

        tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        events = [row for row in json.loads(tables['dbo.Operations'] or '[]')
                  if row['IDBatch'] == str(batch_id) and row['Activity'] == 'ASSEGNA BATCH']
        assert [(row['UserName'], row['Notes'], row['Status']) for row in sorted(events, key=lambda row: row['IDOperation'])] == [
            (actor[0], f'Assigned to: {reviewer}', 'READY'), (actor[0], 'Assigned to: ', 'PAUSED'),
        ]
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} reassigned, opened by its assignee, cleared and completed with both Jet values.')


if __name__ == '__main__':
    exercise()
