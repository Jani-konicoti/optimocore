"""Measure a disposable 50-document saved-results review on the current checkout."""
import json
from pathlib import Path
from statistics import median
from tempfile import mkdtemp
from time import perf_counter
from tkinter import Tk

from PIL import Image, ImageDraw

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    evidence = Path(__file__).resolve().parents[1] / '.local' / 'evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix='barcode-review-50-', dir=evidence))
    rows = []
    for position in range(1, 51):
        page_count = 2 if position % 10 == 0 else 1
        for page in range(1, page_count + 1):
            name = f'{position:03d}-{page}.tif'
            scan = Image.new('RGB', (840, 480), 'white')
            ImageDraw.Draw(scan).text((30, 40), f'Disposable document {position}, page {page}', fill='black')
            scan.save(folder / name)
            code = f'{position:012d}' if page == 1 and position != 1 else ''
            rows.append(f'{name}|{code}')
    results = folder / 'CodeReader.txt'
    results.write_text('\n'.join(rows) + '\n', encoding='utf-8')
    timing = {}

    def measure(name, action):
        start = perf_counter()
        outcome = action()
        timing[name] = round((perf_counter() - start) * 1000, 1)
        return outcome

    workspace = measure('saved_results_intake_ms', lambda: LegacyWorkspace.import_tiff_folder(
        folder, barcode_results=results, barcode_fields=True))
    print(f'Prepared disposable 50-document benchmark batch {workspace.batch_id}.', flush=True)
    root = Tk()
    root.geometry('900x620')
    root.update()
    try:
        app = measure('review_window_build_ms', lambda: ValidationApp(root, workspace, legacy=True))
        root.geometry('900x620')
        root.update()

        def open_review():
            app.open_batch()
            root.update()

        measure('open_batch_ms', open_review)
        assert app.active and len(app.records) == 50
        assert sum(len(app.record_scan_pages(doc)) for doc in app.records) == 55

        navigation = []
        for position in (10, 20, 30, 40, 50, 1, 25, 12, 37, 49):
            start = perf_counter()
            app.show_document(position)
            root.update()
            assert app.position == position
            navigation.append((perf_counter() - start) * 1000)
        timing['navigation_median_ms'] = round(median(navigation), 1)
        timing['navigation_max_ms'] = round(max(navigation), 1)

        def show_thumbnails():
            app.review_tabs.select(app.thumbnail_tab)
            root.update()

        measure('first_thumbnails_ms', show_thumbnails)
        assert len(app.thumbnail_buttons) == 55

        def pause():
            app.pause()
            root.update()

        measure('pause_ms', pause)
        measure('resume_ms', open_review)
        assert app.active and len(app.records) == 50
        measure('open_unresolved_queue_ms', lambda: invoke(app, 'Unresolved documents…'))
        queue = app.exceptions_window
        assert len(queue.positions) == 50
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        confirmations = []
        for position in range(1, 51):
            app.show_document(position)
            root.update()
            barcode = f'{position:012d}'
            for field, value in [('REFERENCE', f'{position:04d}'), ('BARCODECOMPLETO', barcode), ('BARCODE', barcode)]:
                key = ids[field]
                app.field_inputs[key].set(value)
                start = perf_counter()
                app.field_buttons[key].invoke()
                root.update()
                confirmations.append((perf_counter() - start) * 1000)
            assert len(queue.positions) == 50 - position
        timing['confirmation_median_ms'] = round(median(confirmations), 1)
        timing['confirmation_max_ms'] = round(max(confirmations), 1)
        timing['confirmation_total_ms'] = round(sum(confirmations), 1)
        measure('complete_ms', lambda: invoke(app, 'Complete batch'))
        measure('export_ms', lambda: invoke(app, 'Export PDFs'))
        published = workspace.request('published')
        assert published['batch']['state'] == 'EXPORTED' and not published['batch']['locked']
        assert len(published['documents']) == 50
        check_export(workspace)
        source_matches = fingerprint_source() == source
        assert source_matches
        reported = dict(batch=workspace.batch_id, documents=50, tiff_frames=55, size='900x620',
                        source_1001_unchanged=source_matches, timings=timing)
        (folder / 'benchmark.json').write_text(json.dumps(reported, indent=2), encoding='utf-8')
        print(json.dumps(reported), flush=True)
    finally:
        root.destroy()


if __name__ == '__main__':
    exercise()
