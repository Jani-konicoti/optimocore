"""Opt-in disposable SQL/Jet/Tk explorer acceptance, including complete stored-data fingerprints."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from tkinter import Tk

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.monitor_explorer import stored_value, stored_status
from datavalidation_app.pdf_export import export_batch, OUTPUT_ROOT
from datavalidation_app.scan_pages import document_scan_pages
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_ocr_legacy import make_scans

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = Path(os.environ['WINDIR']) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'


def run_script(script, *arguments):
    return subprocess.run([str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
                           str(ROOT / 'scripts' / script), *map(str, arguments)],
                          capture_output=True, text=True, check=True, timeout=45).stdout


def fingerprint(batch_ids, inputs):
    raw = json.loads(run_script('Read-MonitorFingerprint.ps1'))
    tables = {}
    for table, rows_json in raw.items():
        rows = sorted(json.dumps(row, sort_keys=True, ensure_ascii=True) for row in json.loads(rows_json or '[]'))
        tables[table] = hashlib.sha256('\n'.join(rows).encode()).hexdigest()
    directories = [ROOT / '.local/documents/1001', inputs]
    for batch_id in batch_ids:
        directories.extend((ROOT / '.local/legacy-validation' / str(batch_id), OUTPUT_ROOT / str(batch_id)))
    files = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
             for directory in directories if directory.exists() for path in directory.rglob('*') if path.is_file()}
    return {'sql_tables': tables, 'files': files}


def exercise():
    protected_before = fingerprint_source()
    original_inputs = {str(path.relative_to(ROOT / '.local/input')): hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in (ROOT / '.local/input').rglob('*') if path.is_file()}
    cases = []
    batch_ids = []
    root = Tk()
    root.withdraw()
    monitor = LegacyMonitor()
    panel = MonitorPanel(root, monitor)
    with TemporaryDirectory(dir=ROOT / '.local/evidence', prefix='explorer-scans-') as temporary:
        inputs = Path(temporary)

        @contextmanager
        def unchanged(label):
            before = fingerprint(batch_ids, inputs)
            yield
            root.update()
            after = fingerprint(batch_ids, inputs)
            assert after == before, f'{label}: SQL, Jet, TIFF, history, locks or export files changed'
            cases.append({'case': label, 'unchanged': True, 'sql_tables': len(before['sql_tables']),
                          'files': len(before['files']), 'fingerprint': hashlib.sha256(
                              json.dumps(before, sort_keys=True).encode()).hexdigest()})
            print(f'PASS: {label}; all SQL tables and {len(before["files"])} files unchanged.', flush=True)

        def open_view(batch_id):
            panel.batch_search.delete(0, 'end')
            panel.batch_search.insert(0, str(batch_id))
            panel.refresh()
            assert panel.table.exists(str(batch_id)), panel.note.cget('text')
            panel.table.selection_set(str(batch_id))
            panel.update_selection()
            assert panel.explore_button.instate(('!disabled',))
            panel.explore_button.invoke()
            assert panel.explorer_window is not None and panel.explorer_window.winfo_exists(), panel.note.cget('text')
            panel.explorer_window.withdraw()
            root.update()
            return panel.table_explorer

        def browse(viewer):
            for document in viewer.snapshot['documents']:
                identifier = document['document']
                viewer.tree.selection_set(f'd-{identifier}')
                viewer.show_selection()
                expected = [(field.get('label') or field['name'], stored_value(field['value']), stored_status(field['status']))
                            for field in document['fields']]
                actual = [(viewer.fields.set(row, 'field'), viewer.fields.set(row, 'value'), viewer.fields.set(row, 'status'))
                          for row in viewer.fields.get_children()]
                assert actual == expected
                for index, (path, frame) in enumerate(viewer.pages[identifier]):
                    viewer.select_page(identifier, index)
                    root.update()
                    assert viewer.current_page == (path, frame)
                    with Image.open(path) as original:
                        original.seek(frame)
                        assert viewer.scan.tobytes() == original.convert('RGB').tobytes()
                    assert viewer.preview_image is not None
                for candidate, (page, hit) in enumerate(viewer.located_candidates):
                    viewer.ocr_candidates.current(candidate)
                    viewer.pick_ocr_location()
                    root.update()
                    assert viewer.current_page == viewer.pages[identifier][page]
                    assert viewer.current_page == (hit.get('image') or document.get('ocr_image'), hit['frame'])
                    if hit.get('box'):
                        assert any(viewer.canvas.type(item) == 'rectangle' for item in viewer.canvas.find_all())
                if len(viewer.pages[identifier]) > 1:
                    viewer.select_page(identifier, 0)
                    viewer.next.invoke()
                    assert viewer.page_index == 1
                    viewer.previous.invoke()
                    assert viewer.page_index == 0
            viewer.refresh_button.invoke()
            assert 'Refresh failed' not in viewer.feedback.cget('text')
            panel.explorer_window.destroy()

        try:
            # Source is inspectable, but never acquired or used as a disposable test target.
            with unchanged('protected source inspection'):
                browse(open_view(1001))

            make_scans(inputs)
            (inputs / '00-cover.tif').write_bytes((inputs / '02-missing.tif').read_bytes())
            barcodes = inputs / 'barcodes.txt'
            barcodes.write_text('00-cover.tif|A\n01-clear.tif|A\n02-missing.tif|B\n03-ambiguous.tif|B\n', encoding='utf-8')
            grouped = LegacyWorkspace.import_tiff_folder(inputs, barcode_results=barcodes, windows_ocr=True)
            batch_ids.append(grouped.batch_id)
            expected = grouped.request('published')
            with unchanged('barcode groups, multi-frame TIFF and OCR source-page navigation'):
                viewer = open_view(grouped.batch_id)
                assert [len(viewer.pages[d['document']]) for d in expected['documents']] == [2, 3]
                assert viewer.records[2]['ocr_locations']
                browse(viewer)

            grouped.open_batch(grouped.batch_id)
            grouped.confirm(grouped.batch_id, 1, '1234')
            with unchanged('active lock exposes only published values'):
                viewer = open_view(grouped.batch_id)
                assert viewer.snapshot['batch']['locked']
                assert 'unpublished working edits are not shown' in viewer.snapshot_note.cget('text')
                assert viewer.records[1]['fields'][0]['status'] == 1
                assert grouped.request('read')['documents'][0]['fields'][0]['status'] == 0
                browse(viewer)

            # Use the existing editor APIs only for disposable setup; browsing is fingerprinted separately.
            grouped.reorder_pages(grouped.batch_id, 1, [1, 0], None)
            grouped.pause(grouped.batch_id)
            reordered = grouped.request('published')
            with unchanged('stored page reorder'):
                viewer = open_view(grouped.batch_id)
                assert viewer.pages[1] == document_scan_pages(reordered['documents'][0])
                browse(viewer)

            grouped.open_batch(grouped.batch_id)
            state = grouped.request('read')
            groups = []
            for document in state['documents']:
                by_path = {path: str(scan_id) for path, scan_id in zip(document['images'], document['scan_ids'], strict=True)}
                groups.append([f'{by_path[path]}:{frame}' for path, frame in document_scan_pages(document)])
            groups = [groups[0][1:], groups[1][:1]+groups[0][:1]+groups[1][1:]]
            grouped.regroup_pages(grouped.batch_id, groups, state['batch']['grouping'])
            state = grouped.request('read')
            grouped.split_document(grouped.batch_id, 2, 2, groups, state['batch']['grouping'])
            grouped.pause(grouped.batch_id)
            split = grouped.request('published')
            with unchanged('cross-document regroup and split'):
                viewer = open_view(grouped.batch_id)
                assert len(viewer.records) == 3
                for document in split['documents']:
                    assert viewer.pages[document['document']] == document_scan_pages(document)
                browse(viewer)

            fields = LegacyWorkspace.create(job_fields=True)
            batch_ids.append(fields.batch_id)
            fields.open_batch(fields.batch_id)
            state = fields.request('read')
            for document in state['documents']:
                for field in document['fields']:
                    if field['batch_field'] and document['position'] != 1:
                        continue
                    value = ('29/02/2024' if field['batch_field'] else
                             ('Invoice' if document['position'] == 1 else 'Delivery note') if field['name'] == 'DOCUMENT_TYPE'
                             else '1234' if document['position'] == 1 else '5678')
                    fields.confirm(fields.batch_id, document['position'], value, field_id=field['id'])
            fields.finish(fields.batch_id)
            with unchanged('DONE dropdown choices and shared date'):
                viewer = open_view(fields.batch_id)
                assert viewer.snapshot['batch']['sql_state'] == 'DONE'
                assert [field['value'] for field in viewer.snapshot['batch_fields']] == ['29/02/2024']
                assert viewer.batch_fields.set('0', 'value') == '29/02/2024'
                assert viewer.batch_fields.set('0', 'status') == 'Confirmed (0)'
                assert [viewer.records[i]['fields'][1]['value'] for i in (1, 2)] == ['Invoice', 'Delivery note']
                browse(viewer)

            export_batch(fields)
            with unchanged('EXPORTED browsing, filters and export log remain read-only'):
                viewer = open_view(fields.batch_id)
                assert viewer.snapshot['batch']['sql_state'] == 'EXPORTED'
                browse(viewer)
                panel.batch_menu.invoke('Open export log')
                assert json.loads(panel.log_text.get('1.0', 'end-1c'))['batch_id'] == fields.batch_id
                panel.log_window.destroy()
                panel.status.set('DONE')
                panel.refresh()
                assert not panel.table.get_children()
                assert panel.explore_button.instate(('disabled',))
                panel.clear_filters()

            missing = Path(fields.request('published')['documents'][0]['image'])
            parked = missing.with_suffix('.parked-tif')
            missing.rename(parked)
            try:
                with unchanged('missing scan keeps fields and clears preview'):
                    viewer = open_view(fields.batch_id)
                    viewer.select_page(1, 0)
                    assert viewer.scan is None and 'missing or unreadable' in viewer.preview_message
                    assert viewer.fields.get_children()
                    viewer.select_page(2, 0)
                    assert viewer.scan is not None
                    viewer.select_page(1, 0)
                    assert viewer.scan is None and viewer.preview_image is None
                    panel.explorer_window.destroy()
            finally:
                parked.rename(missing)

            data = missing.parent / 'Data.mdb'
            parked_data = data.with_suffix('.parked-mdb')
            data.rename(parked_data)
            try:
                with unchanged('missing published Jet gives actionable feedback'):
                    panel.explore_batch()
                    assert 'published Data.mdb is missing' in panel.note.cget('text')
            finally:
                parked_data.rename(data)

            empty = LegacyWorkspace.create()
            batch_ids.append(empty.batch_id)
            run_script('Set-EmptyExplorerFixture.ps1', '-BatchId', empty.batch_id)
            with unchanged('empty published batch'):
                viewer = open_view(empty.batch_id)
                assert not viewer.tree.get_children()
                assert 'No documents' in viewer.feedback.cget('text')
                assert viewer.scan is None
                assert viewer.previous.instate(('disabled',)) and viewer.next.instate(('disabled',))
                viewer.refresh_button.invoke()
                panel.explorer_window.destroy()
        finally:
            root.destroy()
    assert fingerprint_source() == protected_before, 'Protected source 1001 changed'
    assert {str(path.relative_to(ROOT / '.local/input')): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / '.local/input').rglob('*') if path.is_file()} == original_inputs
    report = {'passed': True, 'batches': batch_ids, 'cases': cases, 'original_inputs_unchanged': len(original_inputs),
              'source_1001_unchanged': True, 'scope': 'Tk callbacks, SQL stored rows/schema, complete local files and TIFF pixels; no native vendor parity claim'}
    (ROOT / '.local/evidence/monitor-explorer-acceptance.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'passed': True, 'batches': batch_ids, 'cases': len(cases), 'source_unchanged': True}))


if __name__ == '__main__':
    exercise()
