"""Opt-in protection of explicitly missing references in the isolated SQL/Jet fixture."""

import hashlib
import json
from pathlib import Path
from tkinter import Tk

from PIL import Image, ImageDraw

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def must_reject(action, message):
    try:
        action()
    except WorkflowError as error:
        assert message in str(error), str(error)
    else:
        raise AssertionError('The blocked action unexpectedly succeeded.')


def exercise():
    before = fingerprint_source()
    folder = Path('.local/missing-reference-demo')
    folder.mkdir(exist_ok=True)
    for name, label in [('01-clear.tif', 'Reference number: 1234'),
                        ('02-missing.tif', 'No reference available')]:
        image = Image.new('RGB', (1000, 600), 'white')
        ImageDraw.Draw(image).text((80, 180), label, fill='black', font_size=40)
        image.save(folder / name, save_all=True, append_images=[image.copy()] if name.startswith('02') else [])
    results = folder / 'results.txt'
    results.write_text('01-clear.tif|1234\n02-missing.tif||missing\n', encoding='utf-8')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    workspace = LegacyWorkspace.import_tiff_folder(folder, ocr_results=results)
    print(f'Testing blocked missing reference on batch {workspace.batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        must_reject(lambda: workspace.approve_missing(workspace.batch_id, 1), 'Only a reference explicitly marked missing')
        app.confirm_button.invoke()
        app.value.set('9999')  # An unrelated unsaved edit must survive approval on another document.
        app.next.invoke()
        assert app.documents.set('2', 'state') == 'Reference missing'
        assert app.entry.instate(('readonly',)) and app.confirm_button.instate(('disabled',))
        assert 'Reference missing' in app.note.cget('text')
        for value in ('', '1234', '5678', 'ABCD'):
            must_reject(lambda: workspace.confirm(workspace.batch_id, 2, value), 'Reference missing')
        current = workspace.request('read')['documents'][1]
        assert current['value'] == '' and current['status'] == 1
        assert current['fields'][0]['ocr_status'] == 2
        workspace.set_document_deleted(workspace.batch_id, 2, 2, True)
        removed = workspace.request('read')['documents'][1]
        assert removed['deleted'] and removed['fields'][0]['ocr_status'] == 2
        workspace.set_document_deleted(workspace.batch_id, 2, 2, False)
        assert workspace.request('read')['documents'][1]['status'] == 1
        app.refresh()
        must_reject(lambda: workspace.finish(workspace.batch_id), 'Confirm every document')
        app.approve_missing_button.invoke()
        assert app.documents.set('2', 'state') == 'Reviewed - reference missing'
        assert app.value.get() == '' and app.records[1]['status'] == 0
        assert app.finish_button.instate(('!disabled',))
        workspace.set_document_deleted(workspace.batch_id, 2, 2, True)
        removed = workspace.request('read')['documents'][1]
        assert removed['deleted'] and removed['fields'][0]['ocr_status'] == 3
        workspace.set_document_deleted(workspace.batch_id, 2, 2, False)
        assert workspace.request('read')['documents'][1]['status'] == 0
        app.refresh()
        must_reject(lambda: workspace.confirm(workspace.batch_id, 2, '1234'), 'Reference missing')
        app.show_document(1)
        assert app.value.get() == '9999'
        app.value.set('1234')
        app.show_document(2)
        app.show_scan_page(1)
        app.split_button.invoke()
        assert len(app.records) == 3 and app.reference_missing(app.records[2])
        assert app.confirm_button.instate(('disabled',))
        must_reject(lambda: workspace.confirm(workspace.batch_id, 3, '1234'), 'Reference missing')
        assert app.finish_button.instate(('disabled',))
        must_reject(lambda: workspace.finish(workspace.batch_id), 'Confirm every document')
        app.pause_button.invoke()
    finally:
        root.destroy()
    fresh = LegacyWorkspace(workspace.batch_id)
    saved = fresh.request('published')
    assert saved['batch']['state'] == 'PAUSED' and not saved['batch']['locked']
    assert [(d['value'], d['status']) for d in saved['documents']] == [('1234', 0), ('', 0), ('', 1)]
    assert [d['fields'][0]['ocr_status'] for d in saved['documents']] == [1, 3, 2]
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, fresh, legacy=True)
        app.open_button.invoke()
        assert app.position == 3 and app.confirm_button.instate(('disabled',))
        assert 'Reference missing' in app.note.cget('text')
        must_reject(lambda: fresh.confirm(fresh.batch_id, 3, '1234'), 'Reference missing')
        app.approve_missing_button.invoke()
        assert app.finish_button.instate(('!disabled',))
        app.pause_button.invoke()
    finally:
        root.destroy()
    reopened = LegacyWorkspace(workspace.batch_id)
    saved = reopened.request('published')
    assert [(d['value'], d['status']) for d in saved['documents']] == [('1234', 0), ('', 0), ('', 0)]
    assert [d['fields'][0]['ocr_status'] for d in saved['documents']] == [1, 3, 3]
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, reopened, legacy=True)
        app.open_button.invoke()
        assert app.documents.set('2', 'state') == 'Reviewed - reference missing'
        app.finish_button.invoke()
        assert reopened.request('published')['batch']['state'] == 'DONE'
        app.export_button.invoke()
        assert reopened.request('published')['batch']['state'] == 'EXPORTED'
    finally:
        root.destroy()
    destination = export_batch(reopened)
    log_path = destination / 'export-log.json'
    original_log = log_path.read_text(encoding='utf-8')
    log = json.loads(original_log)
    assert [entry.get('reference_missing', False) for entry in log['documents']] == [False, True, True]
    assert len(list(destination.glob('*.pdf'))) == 3
    hashes_before_retry = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.glob('*.pdf')}
    del log['documents'][1]['reference_missing']
    try:
        log_path.write_text(json.dumps(log), encoding='utf-8')
        must_reject(lambda: reopened.request('record-export'), 'missing-reference review')
    finally:
        log_path.write_text(original_log, encoding='utf-8')
    assert export_batch(reopened) == destination
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.glob('*.pdf')} == hashes_before_retry
    assert fingerprint_source() == before
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == hashes
    report = {'passed': True, 'batch': workspace.batch_id, 'missing_blocked': True,
              'split_requires_new_approval': True, 'pause_reopen_preserves_approval': True, 'source_unchanged': True,
              'blank_approved_without_reason': True, 'state': 'EXPORTED', 'pdfs': 3,
              'export_log_missing_flags_verified': True}
    Path('.local/evidence/missing-reference-test.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    exercise()
