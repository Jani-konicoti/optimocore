"""Opt-in SQL/Jet/Tk Monitor round trip; writes only fresh disposable clones."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from tkinter import Tk

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import ALL_STATUSES, LegacyMonitor
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.ui import ValidationApp

ROOT = Path(__file__).resolve().parents[1]


def fingerprint_source():
    ps = Path(os.environ['WINDIR']) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([str(ps), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
                             str(ROOT / 'scripts/Read-MonitorSource.ps1')], capture_output=True,
                            text=True, check=True, timeout=35)
    return {'sql': json.loads(result.stdout), 'files': {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / '.local/documents/1001').iterdir() if path.suffix in ('.mdb', '.tif')
    }}


def exercise():
    before = fingerprint_source()
    workspace = LegacyWorkspace.create(hooks=True)
    batch_id = str(workspace.batch_id)
    print(f'Testing Monitor on isolated batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        monitor = app.monitor
        monitor.refresh_button.invoke()
        assert monitor.table.set(batch_id, 'status') == 'READY'
        assert monitor.table.set(batch_id, 'id') == batch_id
        assert monitor.table.set(batch_id, 'name') == 'Reference review'
        assert 'EXPORTED' in monitor.status_filter.cget('values')
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        monitor.log_button.invoke()
        assert f'No export log exists for batch {batch_id}' in monitor.note.cget('text')
        assert monitor.log_window is None

        app.open_button.invoke()
        assert app.active
        app.value.set('1234')
        app.confirm_button.invoke()
        app.next.invoke()
        app.value.set('5678')
        app.confirm_button.invoke()
        app.finish_button.invoke()
        assert not app.active

        monitor.status.set('DONE')
        monitor.refresh_button.invoke()
        assert monitor.table.set(batch_id, 'status') == 'DONE'
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        app.export_button.invoke()
        assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
        monitor.refresh_button.invoke()
        assert not monitor.table.exists(batch_id), 'Exported batch remained in DONE filter'
        assert not monitor.table.selection() and monitor.log_button.instate(('disabled',))
        monitor.status.set('EXPORTED')
        monitor.refresh_button.invoke()
        assert monitor.table.set(batch_id, 'status') == 'EXPORTED'
        assert all(monitor.table.set(row, 'status') == 'EXPORTED' for row in monitor.table.get_children())
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        monitor.log_button.invoke()
        assert monitor.log_window is not None
        log = json.loads(monitor.log_text.get('1.0', 'end-1c'))
        assert str(log['batch_id']) == batch_id and len(log['documents']) == 2
        destination = OUTPUT_ROOT / batch_id
        published = workspace.request('published')
        assert published['batch']['sql_state'] == 'EXPORTED' and not published['batch']['locked']
        assert [d['value'] for d in published['documents']] == ['1234', '5678']
        for entry, document in zip(log['documents'], published['documents'], strict=True):
            pdf = destination / entry['pdf']
            assert entry['document'] == document['document']
            assert hashlib.sha256(pdf.read_bytes()).hexdigest() == entry['pdf_sha256']
            scan = Path(document['image'])
            assert hashlib.sha256(scan.read_bytes()).hexdigest() == entry['source_sha256']
            reader = PdfReader(pdf)
            with Image.open(scan) as image:
                assert len(reader.pages) == image.n_frames == entry['pages']
                for index, page in enumerate(reader.pages):
                    image.seek(index)
                    assert page.images[0].image.convert('RGB').tobytes() == image.convert('RGB').tobytes()
        monitor.log_window.destroy()
        monitor.status.set(ALL_STATUSES)
        monitor.refresh_button.invoke()
        assert monitor.table.exists(batch_id) and monitor.table.exists('1001')
        monitor.status.set("DONE' OR 1=1--")
        monitor.refresh_button.invoke()
        assert not monitor.table.get_children(), 'Status filter did not use equality parameters'
        assert monitor.note.cget('text') == '0 batches'

        # Exercise the merge resolution: explicit configured process ID on this identity schema.
        custom = LegacyWorkspace.create(process_name='Monitor custom process',
                                        process_id=300000000 + secrets.randbelow(90000000),
                                        statuses=('Awaiting review', 'Reviewing', 'Review paused', 'Ready for export'))
        assert custom.batches()[0]['process_id'] == custom.process_id != custom.batch_id
        monitor.status.set('Awaiting review')
        monitor.refresh_button.invoke()
        assert monitor.table.set(str(custom.batch_id), 'status') == 'Awaiting review'
        assert fingerprint_source() == before, 'Source batch 1001 or its scans/data changed'
        report = {'passed': True, 'batch': workspace.batch_id, 'custom_process_batch': custom.batch_id,
                  'source_unchanged': True, 'states': ['DONE', 'EXPORTED'],
                  'ui_log_verified': True, 'pdfs_verified': len(log['documents']),
                  'scope': 'Tk command callbacks, independent SQL/Jet/log/PDF reads; native observation recorded separately'}
        (ROOT / '.local/evidence/monitor-integration.json').write_text(json.dumps(report, indent=2))
        print(f'PASS: Monitor DONE -> EXPORTED filters, missing log, log viewer, both PDFs; source unchanged. Batch {batch_id}.')
    finally:
        root.destroy()


if __name__ == '__main__':
    exercise()
