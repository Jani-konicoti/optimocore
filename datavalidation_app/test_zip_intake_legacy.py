"""Opt-in acceptance of the real ZIP watcher and isolated SQL/Jet deduplication."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from queue import Queue
import re
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


@contextmanager
def watcher(folder):
    process = subprocess.Popen([sys.executable, '-u', '-m', 'datavalidation_app',
                                '--watch-zip-folder', str(folder)],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding='utf-8', cwd=ROOT)
    lines = Queue()

    def read_lines():
        for line in process.stdout:
            lines.put(line.strip())
        lines.put(None)

    Thread(target=read_lines, daemon=True).start()
    try:
        assert lines.get(timeout=45).startswith('Watching for ZIP archives')
        yield lines
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
        process.stdout.close()


def batch_rows():
    return json.loads(json.loads(run_script('Read-MonitorFingerprint.ps1'))['dbo.Batches'])


def exercise():
    protected = fingerprint_source()
    scans = [ROOT / '.local/documents/1001' / name for name in ('reference.tif', 'reference-2.tif')]
    scan_hashes = [sha256(scan.read_bytes()).hexdigest() for scan in scans]
    before_ids = {str(row['IDBatch']) for row in batch_rows()}

    with TemporaryDirectory(dir=ROOT / '.local/evidence', prefix='zip-intake-') as directory:
        inbox = Path(directory)
        staged = inbox / 'delivery.part'
        with ZipFile(staged, 'w', compression=ZIP_DEFLATED) as archive:
            archive.write(scans[1], 'scans/02-page.tif')
            archive.write(scans[0], 'scans/01-page.tif')
            archive.writestr('manifest.txt', uuid4().hex)
        dropped = inbox / 'delivery.ZIP'
        with watcher(inbox) as first, watcher(inbox) as second:
            staged.rename(dropped)
            outputs = [lines.get(timeout=60) for lines in (first, second)]
            matches = [re.fullmatch(r'(Imported|Already imported) delivery\.ZIP as batch ([1-9][0-9]{7})\.',
                                    line or '') for line in outputs]
            assert all(matches), outputs
            assert {match[1] for match in matches} == {'Imported', 'Already imported'}, outputs
            ids = {match[2] for match in matches}
            assert len(ids) == 1, outputs
            batch_id, = ids
            print(f'Concurrent watchers agreed on batch {batch_id}.', flush=True)

        rows = batch_rows()
        assert {str(row['IDBatch']) for row in rows} - before_ids == {batch_id}
        batch = next(row for row in rows if str(row['IDBatch']) == batch_id)
        assert (batch['Name'], batch['Status'], batch['NDoc'], batch['NImg']) == ('Imported ZIP batch', 'READY', 2, 2)
        assert not batch['LockUser'] and not batch['LockStation']
        documents = LegacyWorkspace(int(batch_id)).request('published')['documents']
        assert [(doc['value'], doc['status']) for doc in documents] == [('', 1), ('', 1)]
        assert [sha256(Path(doc['image']).read_bytes()).hexdigest() for doc in documents] == scan_hashes

        copyfile(dropped, inbox / 'renamed.zip')
        before = fingerprint([batch_id], inbox)
        with watcher(inbox) as restarted:
            assert {restarted.get(timeout=45), restarted.get(timeout=45)} == {
                f'Already imported delivery.ZIP as batch {batch_id}.',
                f'Already imported renamed.zip as batch {batch_id}.',
            }
        after = fingerprint([batch_id], inbox)
        statuses = {row['name']: row['state'] for row in LegacyMonitor().zip_intake()
                    if row['batch_id'] == batch_id}
        assert statuses == {'delivery.ZIP': 'Imported', 'renamed.zip': 'Imported'}, statuses
        # A renamed delivery adds visibility only. The batch and receipt remain unchanged.
        for snapshot in (before, after):
            snapshot['sql_tables'].pop('dbo.ReaStandaloneZipStatus')
        assert after == before
        assert fingerprint_source() == protected
        print(f'PASS: both ZIPs show batch {batch_id}, which stayed READY. Only ZIP visibility changed.')


if __name__ == '__main__':
    exercise()
