"""Verify the read-only CodeReader log viewer on a disposable SQL/Jet batch."""

import _winapi
import subprocess
from pathlib import Path
from tkinter import Tk
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected

OLDER = '4SERVICE_CodeReader_20260514_091500.Log'
NEWER = '4SERVICE_CodeReader_20260515_142942237.log'
# Synthetic text in the layout of the supplied NLog.config.
OLDER_TEXT = '2026-05-14 09:15:00.0001|INFO|Start applicazione\r\n'
NEWER_TEXT = ('2026-05-15 14:29:42.2377|INFO|Start applicazione\r\n'
              '2026-05-15 14:29:42.5034|INFO|Quantità codici previsti:\r\n'
              'Datamatrix:1 - Barcode:1\r\n')


def exercise():
    source = fingerprint_source()
    batch_id = LegacyWorkspace.create(grouped=True).batch_id
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    inputs = ROOT / '.local/documents/1001'
    monitor = LegacyMonitor()
    name, password = 'rea_stat_' + uuid4().hex[:12], uuid4().hex
    login = dict(username=name, password=password)
    print(f'Testing the processing-log viewer on {batch_id}.', flush=True)

    def account(*arguments):
        subprocess.run([str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
                        str(ROOT / 'scripts/Test-MonitorStatisticsFixture.ps1'), '-Username', name, *arguments],
                       input=password, text=True, check=True, capture_output=True, timeout=40)

    def read(filename=None):
        return monitor.processing_log(batch_id, filename, review_login=login)

    root = None
    try:
        account()
        expect_rejected(read, 'No processing log exists')
        expect_rejected(lambda: monitor.processing_log(1001, review_login=login), 'No processing log exists')

        root = Tk()
        root.geometry('900x620')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        assert str(panel.batch_menu.entrycget('Log di elaborazione', 'state')) == 'disabled'
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        panel.batch_menu.invoke('Log di elaborazione')
        assert panel.processing_log_window is None
        assert 'No processing log exists' in panel.note.cget('text')

        (folder / OLDER).write_bytes(OLDER_TEXT.encode())
        (folder / NEWER).write_bytes(NEWER_TEXT.encode())
        (folder / 'other.log').write_text('Not a CodeReader log')
        (folder / '4SERVICE_CodeReader_20260516_000000000.log').mkdir()

        assert read() == dict(files=[NEWER, OLDER], filename=NEWER, text=NEWER_TEXT)
        assert read(OLDER)['text'] == OLDER_TEXT
        expect_rejected(lambda: read('4SERVICE_CodeReader_20260513_000000000.log'), 'is missing')
        for outside in ('other.log', 'Data.mdb', '', str(folder / NEWER), f'..\\{batch_id}\\{NEWER}',
                        '..\\..\\documents\\1001\\Data.mdb', NEWER + '\n', NEWER + ':stream'):
            expect_rejected(lambda: read(outside), 'Choose a processing log')
        print('PASS: present, missing and out-of-scope file names.', flush=True)

        for mode in ('inactive', 'expired', 'site-denied', 'area-denied'):
            account('-Mode', mode)
            expect_rejected(read, 'open-folder permission')
        for scope in ('user', 'profile'):
            account('-DenyOpenFolder', scope)
            expect_rejected(read, 'open-folder permission')
        account()
        baseline = fingerprint([batch_id], inputs)
        assert read()['text'] == NEWER_TEXT and read(OLDER)['text'] == OLDER_TEXT
        print('PASS: account, site, area and open-folder permissions.', flush=True)

        panel.populate_batch_views()
        panel.batch_views.invoke('Log di elaborazione')
        root.update()
        window = panel.processing_log_window
        assert panel.processing_log_picker.get() == NEWER, panel.note.cget('text')
        assert list(panel.processing_log_picker.cget('values')) == [NEWER, OLDER]
        assert 'Quantità codici previsti' in panel.processing_log_text.get('1.0', 'end')
        assert str(panel.processing_log_text.cget('state')) == 'disabled'
        panel.processing_log_picker.set(OLDER)
        panel.processing_log_picker.event_generate('<<ComboboxSelected>>')
        root.update()
        shown = panel.processing_log_text.get('1.0', 'end')
        assert '09:15:00' in shown and 'Quantità' not in shown
        window.focus_force()
        window.event_generate('<Escape>')
        root.update()
        assert not window.winfo_exists()
        assert fingerprint([batch_id], inputs) == baseline, 'The log viewer altered the fixture.'
        print('PASS: native viewer, file picker and unchanged SQL and files.', flush=True)

        large = folder / '4SERVICE_CodeReader_20260517_000000000.log'
        large.write_bytes(b'x' * (4 * 1024 * 1024 + 1))
        expect_rejected(read, 'larger than 4 MB')
        large.write_bytes(b'x\r\n' * (4 * 1024 * 1024 // 3))
        assert len(read()['text']) == large.stat().st_size
        large.unlink()

        run_script('Test-MonitorProcessingLogFixture.ps1', '-BatchId', batch_id, '-Mode', 'outside')
        try:
            expect_rejected(read, 'expected isolated fixture folder')
        finally:
            run_script('Test-MonitorProcessingLogFixture.ps1', '-BatchId', batch_id, '-Mode', 'restore')
        moved = folder.with_name(folder.name + '-moved')
        folder.rename(moved)
        try:
            expect_rejected(read, 'folder is missing')
            _winapi.CreateJunction(str(moved), str(folder))
            try:
                expect_rejected(read, 'linked files or directories')
            finally:
                folder.rmdir()  # Removes the junction only.
        finally:
            moved.rename(folder)
        linked = folder / '4SERVICE_CodeReader_20260518_000000000.log'
        try:
            linked.symlink_to(folder / 'other.log')
        except OSError:
            print('SKIPPED: Windows does not allow this account to create file links.', flush=True)
        else:
            expect_rejected(read, 'linked files or directories')
            linked.unlink()
        # Redirecting the SQL path changed the row version, so compare against the restored state.
        restored = fingerprint([batch_id], inputs)
        assert read()['filename'] == NEWER
        assert fingerprint([batch_id], inputs) == restored
        print('PASS: size limit, redirected SQL path, missing folder and linked folder.', flush=True)
    finally:
        if root is not None:
            root.destroy()
        account('-Mode', 'remove')
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} processing logs were read without changes; source 1001 matched.')


if __name__ == '__main__':
    exercise()
