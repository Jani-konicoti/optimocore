"""Exercise combined barcode and OCR import against disposable SQL/Jet batches."""

from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from tkinter import Tk, Toplevel

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_ocr_legacy import import_with_controls, make_scans
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source_fingerprint = fingerprint_source()
    with TemporaryDirectory() as temporary:
        folder = Path(temporary)
        make_scans(folder)
        copyfile(folder / '02-missing.tif', folder / '00-cover.tif')
        barcodes = folder / '4ServiceBarcodeRecognition.txt'
        barcodes.write_text('00-cover.tif|A\n01-clear.tif|A\n02-missing.tif|B\n03-ambiguous.tif|B\n',
                            encoding='utf-8')
        scans = sorted(folder.glob('*.tif'))
        fingerprints = [sha256(path.read_bytes()).hexdigest() for path in scans]
        root = Tk()
        root.withdraw()
        try:
            app = import_with_controls(root, folder, barcode_results=barcodes)
            workspace = app.workspace
            batch_id = workspace.batch_id
            print(f'Checking combined Windows OCR batch {batch_id}.', flush=True)
            monitor = LegacyMonitor()
            field, = monitor.job_definition(batch_id)['fields']
            assert (field['name'], field['field_type'], field['picture']) == ('REFERENCE', 'R', '^[0-9]{4}$')
            one, two = app.records
            assert [len(doc['images']) for doc in (one, two)] == [2, 2]
            assert [sha256(Path(path).read_bytes()).hexdigest() for doc in (one, two)
                    for path in doc['images']] == fingerprints
            assert (one['value'], one['status'], one['ocr_outcome']) == ('1234', 1, 'Prefilled')
            assert one['ocr_locations'] and all(
                (hit['value'], hit['image'], hit['frame']) == ('1234', one['images'][1], 0)
                for hit in one['ocr_locations'])
            assert (two['value'], two['status'], two['ocr_outcome']) == ('', 1, 'Ambiguous')
            assert {(hit['value'], hit['image'], hit['frame']) for hit in two['ocr_locations']} == {
                ('5678', two['images'][1], 0), ('5679', two['images'][1], 1),
            }
            app.show_document(1)
            app.value.set('123')
            app.confirm_button.invoke()
            assert 'four digits' in app.note.cget('text')
            saved = workspace.request('read')['documents'][0]
            assert (saved['value'], saved['status']) == ('1234', 1)
            app.value.set('1234')
            app.confirm()
            app.show_document(2)
            expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
            assert tuple(app.ocr_candidates['values']) == ('5678 · Page 2', '5679 · Page 3')
            app.ocr_candidates.current(1)
            app.pick_ocr_candidate(None)
            assert app.page_index == 2 and app.ocr_highlight[1]['value'] == '5679'
            app.confirm()
            app.pause()

            reopened = LegacyWorkspace(batch_id)
            paused = reopened.request('published')
            assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
            assert [(doc['value'], doc['status']) for doc in paused['documents']] == [('1234', 0), ('5679', 0)]
            assert paused['documents'][1]['ocr_locations'] == two['ocr_locations']
            app = ValidationApp(Toplevel(root), reopened, legacy=True)
            app.open_batch()
            app.show_document(2)
            assert tuple(app.ocr_candidates['values']) == ('5678 · Page 2', '5679 · Page 3')
            invoke(app, 'Complete batch')
            assert reopened.request('published')['batch']['state'] == 'DONE'
            invoke(app, 'Export PDFs')
            assert reopened.request('published')['batch']['state'] == 'EXPORTED'
            check_export(reopened)
            published = monitor.batch_snapshot(batch_id)
            assert published['batch']['sql_state'] == 'EXPORTED' and not published['batch']['locked']
            assert published['batch']['declared_documents'] == 2
            assert [[(field['value'], field['status']) for field in doc['fields']]
                    for doc in published['documents']] == [[('1234', 0)], [('5679', 0)]]
        finally:
            root.destroy()

        results = folder / 'ocr-results.txt'
        results.write_text('03-ambiguous.tif|5679\n01-clear.tif|1234\n02-missing.tif|5678\n', encoding='utf-8')
        text_workspace = LegacyWorkspace.import_tiff_folder(folder, barcode_results=barcodes, ocr_results=results)
        one, two = text_workspace.request('published')['documents']
        assert (one['value'], one['ocr_outcome'], one['ocr_text']) == ('1234', 'Prefilled', '1234')
        assert (two['value'], two['ocr_outcome'], two['ocr_text']) == ('', 'Ambiguous', '5678|5679')
        assert one['ocr_locations'] == [{'image': one['images'][1], 'frame': 0, 'value': '1234'}]
        assert two['ocr_locations'] == [{'image': two['images'][0], 'frame': 0, 'value': '5678'}]
        root = Tk()
        root.withdraw()
        try:
            app = ValidationApp(root, text_workspace, legacy=True)
            app.open_batch()
            app.show_document(2)
            app.show_scan_page(2)
            assert tuple(app.ocr_candidates['values']) == ('5678 · Page 1', '5679')
            app.ocr_candidates.current(0)
            app.pick_ocr_candidate(None)
            assert app.page_index == 0 and app.ocr_highlight is None
            app.pause()
        finally:
            root.destroy()
        assert [sha256(path.read_bytes()).hexdigest() for path in scans] == fingerprints
    assert fingerprint_source() == source_fingerprint
    print(f'PASS: Windows OCR batch {batch_id} and text OCR batch {text_workspace.batch_id}.')


if __name__ == '__main__':
    exercise()
