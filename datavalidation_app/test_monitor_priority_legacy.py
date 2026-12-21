"""Verify role checks, priority audit, and lock handling on disposable fixture rows."""

import json
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, PriorityDialog
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def audit_for(batch_id):
    tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
    return [row for row in json.loads(tables['dbo.Operations'] or '[]')
            if row['IDBatch'] == str(batch_id) and row['Activity'] == 'CAMBIA PRIORITA']


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    monitor = LegacyMonitor()
    batch_id = workspace.batch_id
    print(f'Testing Monitor priority on batch {batch_id}.', flush=True)
    creds = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    credentials = (creds['app_user'], creds['app_password'])
    denied = f'rea_priority_{uuid4().hex[:12]}'
    denied_password = uuid4().hex
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', denied]
    subprocess.run(command, input=denied_password, text=True, check=True, timeout=30)
    root = Tk()
    try:
        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        assert str(panel.batch_menu.entrycget('Change priority', 'state')) != 'disabled'
        initial = panel.visible_batches[str(batch_id)]
        assert initial['priority'] == 0

        with TemporaryDirectory(dir=ROOT / '.local/evidence', prefix='monitor-priority-') as directory:
            inputs = Path(directory)
            before = fingerprint([batch_id], inputs)
            expect_rejected(lambda: monitor.set_priority(batch_id, 1, initial['row_version'], denied, denied_password),
                            'priority permission')
            expect_rejected(lambda: monitor.set_priority(batch_id, 10, initial['row_version'], *credentials), '0 through 9')
            expect_rejected(lambda: monitor.set_priority(1001, 1, initial['row_version'], *credentials), 'disposable')
            assert fingerprint([batch_id], inputs) == before

            class SubmitPriority(PriorityDialog):
                def body(self, master):
                    default_focus = super().body(master)
                    self.priority.set('1')
                    self.username.insert(0, credentials[0])
                    self.password.insert(0, credentials[1])
                    self.after(100, self.ok)
                    return default_focus

            root.update()
            with patch('datavalidation_app.monitor.PriorityDialog', SubmitPriority):
                panel.batch_menu.invoke('Change priority')
            assert panel.table.set(str(batch_id), 'priority') == '1', panel.note.cget('text')
            changed = panel.visible_batches[str(batch_id)]
            assert changed['row_version'] != initial['row_version']
            assert monitor.set_priority(batch_id, 1, changed['row_version'], *credentials) == {'changed': False}
            expect_rejected(lambda: monitor.set_priority(batch_id, 0, initial['row_version'], *credentials), 'changed')
            workspace.open_batch(batch_id)
            expect_rejected(lambda: monitor.set_priority(batch_id, 0, changed['row_version'], *credentials), 'locked')
            panel.refresh()
            assert str(panel.batch_menu.entrycget('Change priority', 'state')) == 'disabled'
            workspace.pause(batch_id)
            paused = monitor.batches(batch_search=str(batch_id))['batches'][0]
            assert paused['sql_status'] == 'PAUSED'
            assert monitor.set_priority(batch_id, 0, paused['row_version'], *credentials) == {'changed': True}
            final = monitor.batches(batch_search=str(batch_id))['batches'][0]
            assert (final['sql_status'], final['priority']) == ('PAUSED', 0)
            events = sorted(audit_for(batch_id), key=lambda row: row['IDOperation'])
            assert [(row['UserName'], row['Notes'], row['Status']) for row in events] == [
                (credentials[0], '0 -> 1', 'READY'), (credentials[0], '1 -> 0', 'PAUSED'),
            ]
            after = fingerprint([batch_id], inputs)
            assert all(after['files'].get(name) == digest for name, digest in before['files'].items()
                       if not name.endswith('Data.mdb'))
    finally:
        root.destroy()
        subprocess.run([*command, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} changed and restored priority with two audit rows. Denied, stale, and locked writes were blocked.')


if __name__ == '__main__':
    exercise()
