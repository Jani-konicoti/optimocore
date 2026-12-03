"""Opt-in SQL/Jet/Tk test of upstream OCR result prefilling on disposable data."""

import hashlib
import json
from pathlib import Path
from tkinter import Tk

from PIL import Image, ImageDraw

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def exercise():
    before = fingerprint_source()
    folder = Path('.local/ocr-prefill-demo')
    folder.mkdir(exist_ok=True)
    for name, label in [('01-clear.tif', 'Reference number: 1234'),
                        ('02-missing.tif', 'Reference number: 4321 (OCR result missing)'),
                        ('03-ambiguous.tif', 'Reference number: 5678')]:
        image = Image.new('RGB', (1000, 600), 'white')
        draw = ImageDraw.Draw(image)
        draw.text((60, 80), 'SYNTHETIC OCR RESULT IMPORT TEST', fill='black', font_size=32)
        draw.text((60, 200), label, fill='black', font_size=36)
        image.save(folder / name)
    results = folder / 'results.txt'
    # Deliberately reverse result order: filename mapping must determine the destination.
    results.write_text('03-ambiguous.tif|5678 or 5679\n01-clear.tif|1234\n', encoding='utf-8')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    workspace = LegacyWorkspace.import_tiff_folder(folder, ocr_results=results)
    print(f'Testing OCR-result prefill batch {workspace.batch_id}.', flush=True)
    published = workspace.request('published')
    assert [(d['value'], d['status']) for d in published['documents']] == [('1234', 1), ('', 1), ('', 1)]
    assert [d['fields'][0]['ocr_value'] for d in published['documents']] == ['1234', '', '5678 or 5679']
    assert all(d['fields'][0]['ocr_status'] == 1 for d in published['documents'])
    assert published['batch']['confirmed'] == 0
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        assert app.value.get() == '1234' and app.records[0]['status'] == 1
        assert app.finish_button.instate(('disabled',))
        app.confirm_button.invoke()
        app.next.invoke()
        assert app.value.get() == ''
        app.confirm_button.invoke()
        assert app.records[1]['status'] == 1
        app.value.set('4321')
        app.confirm_button.invoke()
        app.next.invoke()
        assert app.value.get() == ''
        app.value.set('5678')
        app.confirm_button.invoke()
        app.pause_button.invoke()
        assert not app.active
    finally:
        root.destroy()
    fresh = LegacyWorkspace(workspace.batch_id)
    paused = fresh.request('published')
    assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
    assert [(d['value'], d['status']) for d in paused['documents']] == [('1234', 0), ('4321', 0), ('5678', 0)]
    assert [d['fields'][0]['ocr_value'] for d in paused['documents']] == ['1234', '', '5678 or 5679']
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, fresh, legacy=True)
        app.open_button.invoke()
        assert [d['value'] for d in app.records] == ['1234', '4321', '5678']
        app.finish_button.invoke()
    finally:
        root.destroy()
    final = fresh.request('published')
    assert final['batch']['state'] == 'DONE' and not final['batch']['locked']
    assert fingerprint_source() == before
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == hashes
    report = {'passed': True, 'batch': workspace.batch_id, 'prefill': ['1234', '', ''],
              'saved': ['1234', '4321', '5678'], 'source_unchanged': True,
              'scope': 'Upstream text import; Tk callbacks plus fresh SQL/Jet reads; no image recognition'}
    Path('.local/evidence/ocr-prefill-test.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    exercise()
