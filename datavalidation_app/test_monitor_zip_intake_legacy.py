"""Exercise watcher statuses and the read-only Monitor window on isolated SQL/Jet."""

from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from tkinter import Tk
from uuid import uuid4
from zipfile import ZipFile

from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.monitor_zip_intake import ZipIntakePanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_zip_intake_legacy import batch_rows, watcher


def wait_for_status(monitor, name, state):
    deadline = monotonic() + 45
    latest = None
    while monotonic() < deadline:
        latest = next((row for row in monitor.zip_intake() if row['name'] == name), None)
        if latest and latest['state'] == state:
            return latest
        sleep(.08)
    raise AssertionError((name, state, latest))


def exercise():
    protected = fingerprint_source()
    existing_batches = {str(row['IDBatch']) for row in batch_rows()}
    source_tiff = ROOT / '.local/documents/1001/reference.tif'
    monitor = LegacyMonitor()
    monitor.zip_intake()
    tag = uuid4().hex[:8]
    good, bad = f'delivery-{tag}.zip', f'corrupt-{tag}.zip'
    with TemporaryDirectory(dir=ROOT / '.local/evidence', prefix='zip-status-') as directory:
        inbox = Path(directory)
        staged = inbox / 'incoming.part'
        with ZipFile(staged, 'w') as archive:
            archive.write(source_tiff, 'scan.tif')
            archive.writestr('manifest.txt', tag)
        digest = sha256(staged.read_bytes()).hexdigest()
        with watcher(inbox) as lines:
            receiving = inbox / good
            receiving.touch()
            received = Event()

            def receiving_archive():
                while not received.wait(.05):
                    receiving.touch()

            writer = Thread(target=receiving_archive)
            writer.start()
            try:
                waiting = wait_for_status(monitor, good, 'Waiting')
                assert waiting['batch_id'] == waiting['detail'] == ''
                root = Tk()
                root.withdraw()
                try:
                    view = ZipIntakePanel(root, monitor)
                    view.refresh()
                    waiting_rows = [view.table.item(row, 'values')[1:4] for row in view.table.get_children()
                                    if view.table.set(row, 'name') == good]
                    assert waiting_rows == [('Waiting', '', '')]
                finally:
                    root.destroy()
            finally:
                received.set()
                writer.join()
            staged.replace(receiving)
            printed = lines.get(timeout=45)
            match = re.fullmatch(rf'Imported {re.escape(good)} as batch ([1-9][0-9]{{7}})\.', printed or '')
            assert match, printed
            batch_id = match[1]
            imported = wait_for_status(monitor, good, 'Imported')
            assert imported['batch_id'] == batch_id and not imported['detail']
            (inbox / bad).write_bytes(b'incomplete archive')
            failed = wait_for_status(monitor, bad, 'Failed')
            assert failed['batch_id'] == '' and 'corrupt' in failed['detail']
            assert lines.get(timeout=45).startswith(f'Skipped {bad}:')
        assert sha256((inbox / good).read_bytes()).hexdigest() == digest
        assert {str(row['IDBatch']) for row in batch_rows()} - existing_batches == {batch_id}

        before = fingerprint([batch_id], inbox)
        root = Tk()
        root.withdraw()
        try:
            panel = MonitorPanel(root, monitor)
            panel.tools_menu.invoke('ZIP intake')
            panel.zip_intake_window.withdraw()
            view = panel.zip_intake_view
            view.refresh_button.invoke()
            actual = {view.table.set(row, 'name'): (row, view.table.item(row, 'values'))
                      for row in view.table.get_children()}
            assert actual[good][1][1:4] == ('Imported', batch_id, '')
            row, values = actual[bad]
            assert values[1:4] == ('Failed', '', failed['detail'])
            view.table.selection_set(row)
            view.show_detail()
            assert view.detail.cget('text') == failed['detail']
        finally:
            root.destroy()
        assert fingerprint([batch_id], inbox) == before
        assert fingerprint_source() == protected
        print(f'PASS: Waiting, Imported ({batch_id}), and Failed were visible. Monitor reads changed no SQL or files.')


if __name__ == '__main__':
    exercise()
