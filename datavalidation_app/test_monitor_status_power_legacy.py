"""Exercise profile-filtered status choices and server revalidation on an isolated job."""

import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, StatusDialog
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_monitor_status_legacy import status_audit
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(job_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor status profile power on {batch_id}.', flush=True)
    tag = 'rea_status_' + uuid4().hex[:12]
    passwords = {role: uuid4().hex for role in ('low', 'high')}
    low = tag + '_low', passwords['low']
    high = tag + '_high', passwords['high']
    setup = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
             str(ROOT / 'scripts/Test-MonitorStatusPower.ps1'), '-BatchId', str(batch_id), '-Tag', tag]
    subprocess.run(setup, input=json.dumps(passwords), text=True, check=True, timeout=30)
    root = Tk()
    try:
        monitor = LegacyMonitor()
        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        root.update()
        initial = panel.visible_batches[str(batch_id)]
        version = initial['row_version']
        inputs = ROOT / '.local/documents/1001'
        before = fingerprint([batch_id], inputs)

        def open_dialog(account, destination=None):
            observed = {}

            class ExerciseStatus(StatusDialog):
                def body(self, master):
                    control = super().body(master)
                    observed['initial'] = tuple(self.status['values'])
                    observed['disabled'] = self.status.instate(('disabled',))
                    self.username.insert(0, account[0])
                    self.password.insert(0, account[1])
                    self.after(100, self.exercise_dialog)
                    return control

                def exercise_dialog(self):
                    try:
                        self.validate()
                        observed['choices'] = tuple(self.status['values'])
                        observed['selected'] = self.status.get()
                        observed['feedback'] = self.feedback.cget('text')
                        if destination is not None and destination in self.destinations:
                            self.status.set(destination)
                            self.ok()
                    finally:
                        if self.winfo_exists():
                            self.cancel()

            with patch('datavalidation_app.monitor.StatusDialog', ExerciseStatus):
                panel.batch_context.invoke('Cambia stato')
            assert observed['initial'] == () and observed['disabled']
            return observed

        denied = open_dialog((low[0], 'wrong-password'))
        assert denied['choices'] == () and 'status permission' in denied['feedback']
        low_dialog = open_dialog(low)
        assert low_dialog['choices'] == ('PAUSED',) and low_dialog['selected'] == ''
        high_dialog = open_dialog(high)
        assert high_dialog['choices'] == ('DONE', 'PAUSED', 'READY') and high_dialog['selected'] == 'READY'
        assert monitor.status_options(batch_id, version, *low) == ['PAUSED']
        assert monitor.status_options(batch_id, version, *high) == ['DONE', 'PAUSED', 'READY']
        expect_rejected(lambda: monitor.status_options(1001, version, *high), 'disposable')
        assert not status_audit(batch_id)
        assert fingerprint([batch_id], inputs) == before

        # Power and permission can change while the dialog is open, without changing the batch row version.
        subprocess.run([*setup, '-Action', 'ReducePower'], check=True, timeout=30)
        assert monitor.status_options(batch_id, version, *high) == ['PAUSED']
        expect_rejected(lambda: monitor.set_status(batch_id, 'DONE', version, *high), 'configured status')
        subprocess.run([*setup, '-Action', 'Revoke'], check=True, timeout=30)
        expect_rejected(lambda: monitor.set_status(batch_id, 'PAUSED', version, *high), 'status permission')
        expect_rejected(lambda: monitor.status_options(batch_id, version, *high), 'status permission')
        assert not status_audit(batch_id)
        assert monitor.batches(batch_search=str(batch_id))['batches'] == [initial]

        assert open_dialog(low, 'PAUSED')['choices'] == ('PAUSED',)
        assert panel.table.set(str(batch_id), 'status') == 'PAUSED', panel.note.cget('text')
        saved = panel.visible_batches[str(batch_id)]
        expect_rejected(lambda: monitor.status_options(batch_id, version, *low), 'changed')
        assert monitor.set_status(batch_id, 'PAUSED', saved['row_version'], *low) == {
            'changed': False, 'status': 'PAUSED'}
        events = status_audit(batch_id)
        assert [(row['UserName'], row['Notes']) for row in events] == [(low[0], 'READY -> PAUSED')]
    finally:
        root.destroy()
        subprocess.run([*setup, '-Action', 'Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} filtered by profile power, revalidated changed access, and wrote one status audit.')


if __name__ == '__main__':
    exercise()
