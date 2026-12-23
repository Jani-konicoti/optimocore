"""Opt-in SQL/Jet/Tk tests of OCR prefilling on disposable data."""

from argparse import ArgumentParser
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from tkinter import Tk, Toplevel
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.store import Workspace
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.ui import ValidationApp


def import_with_controls(root, folder, *, files=False, barcode_results=None, barcode_fields=False, windows_ocr=True):
    parent = ValidationApp(root, Workspace(folder / 'desktop' / 'workspace.sqlite'))
    assert not parent.windows_ocr.get()
    with patch('datavalidation_app.ui.filedialog.askdirectory', return_value=''):
        parent.import_button.invoke()
    assert parent.import_button.instate(('!disabled',))
    if windows_ocr:
        parent.ocr_checkbox.invoke()
    assert parent.windows_ocr.get() == windows_ocr
    opened = []

    def capture_review(*args, **kwargs):
        review = ValidationApp(*args, **kwargs)
        opened.append(review)
        return review

    dialog = 'askopenfilenames' if files else 'askdirectory'
    selection = tuple(str(p) for p in folder.glob('*.tif')) if files else str(folder)
    with (patch(f'datavalidation_app.ui.filedialog.{dialog}', return_value=selection),
          patch('datavalidation_app.ui.filedialog.askopenfilename', return_value=str(barcode_results or '')),
          patch('datavalidation_app.ui.ValidationApp', side_effect=capture_review)):
        if barcode_fields:
            parent.file_menu.invoke('Import TIFFs for Barcode Review' if barcode_results
                                    else 'Recognize Barcodes and Import TIFFs')
        else:
            button = parent.barcode_import_button if barcode_results else parent.import_files_button if files else parent.import_button
            button.invoke()
        deadline = monotonic() + 120
        while parent.import_button.instate(('disabled',)) and monotonic() < deadline:
            root.update()
            sleep(0.025)
    assert len(opened) == 1, parent.import_status.cget('text')
    assert parent.import_button.instate(('!disabled',)) and parent.ocr_checkbox.instate(('!disabled',))
    assert parent.batch_id is None and parent.queue.selection() == ('1001',)
    return opened[0]


def make_scans(folder):
    font = ImageFont.truetype('arial.ttf', 88)
    expected_boxes = {}
    for name, labels in [('01-clear.tif', ['Reference 1234 1234']),
                         ('02-missing.tif', ['No reference available']),
                         ('03-ambiguous.tif', ['Reference 5678', 'Reference 5679'])]:
        pages = []
        for frame, label in enumerate(labels):
            image = Image.new('RGB', (1200, 400), 'white')
            draw = ImageDraw.Draw(image)
            x, y = (480, 180) if frame else (80, 120)
            draw.text((x, y), label, font=font, fill='black')
            if name == '03-ambiguous.tif':
                value = label.split()[-1]
                number_left = x + draw.textlength('Reference ', font=font)
                expected_boxes[value] = draw.textbbox((number_left, y), value, font=font)
            pages.append(image)
        pages[0].save(folder / name, save_all=True, append_images=pages[1:])
    return expected_boxes


def exercise(folder, *, windows_ocr, desktop, files=False):
    before = fingerprint_source()
    expected_boxes = make_scans(folder)
    results = None
    if not windows_ocr:
        results = folder / 'results.ocr'
        # Deliberately reverse result order: filename mapping must determine the destination.
        results.write_text('03-ambiguous.tif|demo|5678|5679\n01-clear.tif|demo|1234\n', encoding='utf-8')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    root = Tk()
    root.withdraw()
    try:
        if desktop:
            app = import_with_controls(root, folder, files=files)
            workspace = app.workspace
        else:
            workspace = LegacyWorkspace.import_tiff_folder(
                folder, ocr_results=results, ocr_results_format='standard', windows_ocr=windows_ocr)
            app = ValidationApp(root, workspace, legacy=True)
            app.open_button.invoke()
        print(f'Testing OCR-result prefill batch {workspace.batch_id}.', flush=True)
        published = workspace.request('published')
        outcomes = ('Prefilled', 'Missing', 'Ambiguous')
        assert [(d['value'], d['status']) for d in published['documents']] == [('1234', 1), ('', 1), ('', 1)]
        assert tuple(d['ocr_outcome'] for d in published['documents']) == outcomes
        assert [app.documents.item(item, 'values') for item in app.documents.get_children()] == [
            ('Pending', outcome) for outcome in outcomes]
        assert [d['fields'][0]['ocr_value'] for d in published['documents']] == ['1234', '', '5678|5679']
        assert all(d['fields'][0]['ocr_status'] == 1 for d in published['documents'])
        assert published['batch']['confirmed'] == 0 and app.active
        assert app.value.get() == '1234' and app.records[0]['status'] == 1
        assert not app.ocr_candidate_row.winfo_manager()
        assert app.ocr_filter.get() == 'All'
        app.value.set('4320')
        for position, outcome in enumerate(outcomes, 1):
            app.ocr_filter.current(position)
            app.ocr_filter.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.ocr_filter.get() == outcome
            assert app.documents.get_children() == (str(position),)
            assert app.documents.item(str(position), 'values') == ('Pending', outcome)
            assert (app.position, app.value.get()) == (1, '4320')
        app.next.invoke()
        assert app.position == 2 and app.documents.selection() == ()
        app.previous.invoke()
        assert (app.position, app.value.get()) == (1, '4320')
        app.documents.selection_set('3')
        root.update()
        assert app.position == 3
        app.ocr_filter.current(0)
        app.ocr_filter.event_generate('<<ComboboxSelected>>')
        root.update()
        assert app.documents.get_children() == ('1', '2', '3')
        app.previous.invoke()
        app.previous.invoke()
        assert (app.position, app.value.get()) == (1, '4320')
        app.value.set('1234')
        assert app.finish_button.instate(('disabled',))
        app.confirm_button.invoke()
        app.next.invoke()
        assert app.value.get() == ''
        assert not app.ocr_candidate_row.winfo_manager()
        app.confirm_button.invoke()
        assert app.records[1]['status'] == 1
        app.value.set('4321')
        app.confirm_button.invoke()
        app.next.invoke()
        assert app.value.get() == ''
        assert app.ocr_candidate_row.winfo_manager() == 'pack'
        labels = ('5678 · Page 1', '5679 · Page 2') if windows_ocr else ('5678', '5679')
        assert tuple(map(str, app.ocr_candidates['values'])) == labels
        assert app.ocr_candidates.current() == -1
        for frame, candidate in enumerate(('5678', '5679')):
            if desktop and frame:
                app.root.geometry('900x620')
                root.update()
            app.review_tabs.select(app.thumbnail_tab)
            app.ocr_candidates.current(frame)
            app.ocr_candidates.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.value.get() == candidate
            if not windows_ocr:
                assert not app.preview.find_withtag('ocr-highlight') and app.page_index == 0
                continue
            assert app.page_index == frame and app.review_tabs.select() == str(app.scan_tab)
            page, hit = app.ocr_highlight
            assert page == app.scan_pages[frame] and hit['value'] == candidate
            with Image.open(folder / '03-ambiguous.tif') as original:
                original.seek(frame)
                assert app.scan.tobytes() == original.convert('RGB').tobytes()
            x1, y1, x2, y2 = hit['box']
            padding = (y2 - y1) / 5
            expected_left, expected_top, expected_right, expected_bottom = expected_boxes[candidate]
            assert x1 - padding <= expected_left <= expected_right <= x2 + padding
            assert y1 - padding <= expected_top <= expected_bottom <= y2 + padding
            if desktop:
                assert app.page_label.winfo_viewable()
                overlay, = app.preview.find_withtag('ocr-highlight')
                photo = app.scan_preview
                left = (app.preview.winfo_width() - photo.width()) / 2
                top = (app.preview.winfo_height() - photo.height()) / 2
                assert app.preview.coords(overlay) == [
                    left + (x1 - padding) * (photo.width() / hit['width']),
                    top + (y1 - padding) * (photo.height() / hit['height']),
                    left + (x2 + padding) * (photo.width() / hit['width']),
                    top + (y2 + padding) * (photo.height() / hit['height'])]
        if windows_ocr:
            app.reorder_thumbnail((3, 1), (3, 0))
            assert tuple(map(str, app.ocr_candidates['values'])) == ('5678 · Page 2', '5679 · Page 1')
            app.ocr_candidates.current(1)
            app.ocr_candidates.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.page_index == 0 and app.scan_pages[0][1] == 1
            app.reorder_thumbnail((3, 0), (3, 1))
            assert app.scan_pages[1][1] == 1
        assert app.value.get() == '5679'
        pending = workspace.request('read')['documents'][2]
        assert (pending['value'], pending['status']) == ('', 1)
        app.confirm_button.invoke()
        confirmed = workspace.request('read')['documents'][2]
        assert (confirmed['value'], confirmed['status']) == ('5679', 0)
        app.pause_button.invoke()
        assert not app.active
    finally:
        root.destroy()
    fresh = LegacyWorkspace(workspace.batch_id)
    paused = fresh.request('published')
    assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
    assert [(d['value'], d['status']) for d in paused['documents']] == [('1234', 0), ('4321', 0), ('5679', 0)]
    assert [d['fields'][0]['ocr_value'] for d in paused['documents']] == ['1234', '', '5678|5679']
    if windows_ocr:
        assert [(hit['value'], hit['frame']) for hit in paused['documents'][2]['ocr_locations']] == [
            ('5678', 0), ('5679', 1)]
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, fresh, legacy=True)
        app.open_button.invoke()
        assert [d['value'] for d in app.records] == ['1234', '4321', '5679']
        assert [app.documents.item(item, 'values') for item in app.documents.get_children()] == [
            ('Confirmed', outcome) for outcome in outcomes]
        app.finish_button.invoke()
    finally:
        root.destroy()
    final = fresh.request('published')
    assert final['batch']['state'] == 'DONE' and not final['batch']['locked']
    assert not final.get('ocr_rerun')
    database = Path(final['scan_paths']['1']).with_name('Data.mdb')
    database_hash = hashlib.sha256(database.read_bytes()).hexdigest()
    root = Tk()
    if not desktop:
        root.withdraw()
    try:
        app = ValidationApp(root, LegacyWorkspace(workspace.batch_id), legacy=True)
        app.open_button.invoke()
        assert [app.documents.set(str(position), 'state') for position in (1, 2, 3)] == ['Confirmed'] * 3
        assert app.reopen_button.instate(('disabled',))
        assert not app.ocr_history_button.winfo_manager()
        if windows_ocr:
            root.update()
            assert app.position == 3 and app.page_index == 1
            assert app.ocr_highlight[1]['value'] == '5679'
            assert app.ocr_candidates.get() == '5679 · Page 2'
            if desktop:
                assert app.preview.find_withtag('ocr-highlight')
        app.show_document(1)
        if windows_ocr:
            clear = tuple(map(str, app.ocr_candidates['values']))
            assert clear and all(label.startswith('1234 · Page 1') for label in clear)
        app.show_document(2)
        assert app.ocr_highlight is None
        app.next.invoke()
        assert not app.active and app.confirm_button.instate(('disabled',))
        if windows_ocr:
            assert app.position == 3 and app.page_index == 1 and app.ocr_highlight[1]['value'] == '5679'
            assert tuple(map(str, app.ocr_candidates['values'])) == ('5678 · Page 1', '5679 · Page 2')
            for index, (value, frame) in enumerate((('5678', 0), ('5679', 1))):
                app.ocr_candidates.current(index)
                app.ocr_candidates.event_generate('<<ComboboxSelected>>')
                root.update()
                assert app.value.get() == '5679'
                assert app.scan_pages[app.page_index][1] == frame
                assert app.ocr_highlight[1]['value'] == value
                if desktop:
                    assert app.preview.find_withtag('ocr-highlight')
        else:
            assert not app.ocr_candidate_row.winfo_manager()
    finally:
        root.destroy()
    assert hashlib.sha256(database.read_bytes()).hexdigest() == database_hash
    assert fingerprint_source() == before
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()} == hashes
    report = {'passed': True, 'batch': workspace.batch_id, 'prefill': ['1234', '', ''],
              'ocr_outcomes': outcomes, 'filtered_document_positions': [1, 2, 3],
              'selected_candidate': '5679', 'saved': ['1234', '4321', '5679'], 'source_unchanged': True,
              'scope': 'Windows OCR TIFF recognition' if windows_ocr else 'Upstream text import'}
    report_name = 'files-windows-ocr' if files else 'desktop-windows-ocr' if desktop else 'windows-ocr' if windows_ocr else 'ocr-standard'
    Path(f'.local/evidence/{report_name}-prefill-test.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


def exercise_rerun(folder):
    before = fingerprint_source()
    make_scans(folder)
    results = folder / 'older.ocr'
    results.write_text('03-ambiguous.tif|old|1111|2222\n', encoding='utf-8')
    workspace = LegacyWorkspace.import_tiff_folder(folder, ocr_results=results, ocr_results_format='standard')
    batch_id = workspace.batch_id
    print(f'Testing Windows OCR rerun on older-style batch {batch_id}.', flush=True)
    saved = ('1234', '3180', '9042')
    workspace.open_batch(batch_id)
    for position, value in enumerate(saved, 1):
        workspace.confirm(batch_id, position, value)
    workspace.pause(batch_id)
    original = workspace.request('published')
    assert not original.get('ocr_rerun')
    published_mdb = Path(original['scan_paths']['1']).with_name('Data.mdb')
    original_hash = hashlib.sha256(published_mdb.read_bytes()).hexdigest()
    assert original['documents'][2]['fields'][0]['ocr_value'] == '1111|2222'
    root = Tk()

    def rerun(app):
        app.rerun_ocr_button.invoke()
        deadline = monotonic() + 120
        while app.ocr_rerun_pending is not None and monotonic() < deadline:
            root.update()
            sleep(0.025)
        assert app.ocr_rerun_pending is None and app.note.cget('text') == 'OCR results updated.', app.note.cget('text')
        assert tuple(map(str, app.ocr_candidates['values'])) == ('5678 · Page 1', '5679 · Page 2')
        assert tuple(doc['value'] for doc in app.records) == saved

    def filter_documents(app, outcome):
        app.ocr_filter.current(app.ocr_filter['values'].index(outcome))
        app.ocr_filter.event_generate('<<ComboboxSelected>>')
        root.update()
        return app.documents.get_children()

    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        assert app.active and app.position == 3
        app.value.set('9999')
        working_mdb = published_mdb.with_name(f'{batch_id}.mdb')
        working_hash = hashlib.sha256(working_mdb.read_bytes()).hexdigest()
        rerun(app)
        assert app.value.get() == '9999'
        assert [app.documents.set(str(position), 'state') for position in (1, 2, 3)] == ['Confirmed'] * 3
        assert filter_documents(app, 'Mismatch') == ()
        assert app.no_ocr_matches.winfo_manager() == 'pack'
        assert filter_documents(app, 'All') == ('1', '2', '3')
        assert app.value.get() == '9999'
        assert hashlib.sha256(working_mdb.read_bytes()).hexdigest() == working_hash
        assert hashlib.sha256(published_mdb.read_bytes()).hexdigest() == original_hash
        app.value.set(saved[2])
        app.finish_button.invoke()
        assert not app.active
        completed_hash = hashlib.sha256(published_mdb.read_bytes()).hexdigest()
        rerun(app)
        assert [app.documents.item(str(position), 'values') for position in (1, 2, 3)] == [
            ('Confirmed', 'Detected'), ('Confirmed', 'Missing'), ('OCR mismatch', 'Ambiguous')]
        app.show_document(1)
        assert not app.note.cget('text')
        assert filter_documents(app, 'Mismatch') == ('3',)
        assert app.documents.set('3', 'state') == 'OCR mismatch'
        assert app.position == 1 and app.value.get() == saved[0]
        assert filter_documents(app, 'All') == ('1', '2', '3')
        assert app.documents.selection() == ('1',)
        app.show_document(2)
        assert not app.note.cget('text')
        app.next.invoke()
        root.update()
        assert app.note.cget('text') == 'Confirmed reference differs from the OCR candidates.'
        assert app.page_index == 0 and app.ocr_highlight is None
        assert app.ocr_candidates.current() == -1 and not app.preview.find_withtag('ocr-highlight')
        assert app.value.get() == saved[2] and app.ocr_candidates['values']
        for frame, value in enumerate(('5678', '5679')):
            app.ocr_candidates.current(frame)
            app.ocr_candidates.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.page_index == frame and app.ocr_highlight[1]['value'] == value
            assert app.preview.find_withtag('ocr-highlight')
            assert app.value.get() == saved[2]
            with Image.open(folder / '03-ambiguous.tif') as original_tiff:
                original_tiff.seek(frame)
                assert app.scan.tobytes() == original_tiff.convert('RGB').tobytes()
        assert hashlib.sha256(published_mdb.read_bytes()).hexdigest() == completed_hash
        app.show_document(1)
        assert filter_documents(app, 'Mismatch') == ('3',)
        assert app.reopen_button.instate(('!disabled',))
        app.reopen_button.invoke()
        assert app.active and app.position == 3 and app.value.get() == saved[2]
        assert app.reopen_button.instate(('disabled',)) and app.ocr_filter.get() == 'All'
        assert app.workspace.snapshot['batch']['state'] == 'IN_VALIDATION'
        assert app.workspace.snapshot['batch']['locked']
        assert not app.ocr_history_button.winfo_manager()
        app.ocr_candidates.current(1)
        app.ocr_candidates.event_generate('<<ComboboxSelected>>')
        assert app.value.get() == '5679'
        with patch('datavalidation_app.ui.simpledialog.askstring', return_value=None) as prompt:
            app.confirm_button.invoke()
        prompt.assert_called_once()
        assert app.note.cget('text') == 'Correction canceled. Reference unchanged.'
        for invalid_reason in ('   ', 'x' * 256):
            with patch('datavalidation_app.ui.simpledialog.askstring', return_value=invalid_reason):
                app.confirm_button.invoke()
            assert app.note.cget('text') == 'Enter a correction reason of 1 to 255 characters on one line.'
        unchanged = workspace.request('read')['documents'][2]
        assert unchanged['value'] == '9042' and not unchanged.get('ocr_corrections')
        reason = 'Verified the printed reference on the résumé scan.'
        expected_account = check_output(['whoami'], encoding='oem').strip()
        start_utc = datetime.now(timezone.utc).replace(microsecond=0)
        with patch('datavalidation_app.ui.simpledialog.askstring', return_value=f' {reason} ') as prompt:
            app.confirm_button.invoke()
        prompt.assert_called_once()
        end_utc = datetime.now(timezone.utc)
        working = workspace.request('read')['documents'][2]
        assert (working['value'], working['status']) == ('5679', 0)
        correction, = working['ocr_corrections']
        assert (correction['previous'], correction['current']) == ('9042', '5679')
        assert correction['reason'] == reason
        assert correction['corrected_by'].casefold() == expected_account.casefold()
        corrected_utc = datetime.fromisoformat(correction['corrected_utc']).replace(tzinfo=timezone.utc)
        assert start_utc <= corrected_utc <= end_utc
        assert not workspace.request('published')['documents'][2].get('ocr_corrections')
        app.confirm_button.invoke()
        assert workspace.request('read')['documents'][2]['ocr_corrections'] == [correction]
        assert hashlib.sha256(published_mdb.read_bytes()).hexdigest() == completed_hash
        app.finish_button.invoke()
        assert not app.active and app.reopen_button.instate(('disabled',))
        assert filter_documents(app, 'Mismatch') == ()
        assert filter_documents(app, 'All') == ('1', '2', '3')
        assert [app.documents.set(str(position), 'state') for position in (1, 2, 3)] == ['Confirmed'] * 3
        app.open_button.invoke()
        assert app.value.get() == '5679' and app.ocr_highlight[1]['value'] == '5679'
        assert app.ocr_history_button.winfo_manager() == 'pack'
        app.ocr_history_button.invoke()
        root.update()
        window, = [window for window in root.winfo_children()
                   if window.winfo_class() == 'Toplevel' and window.title().startswith('Correction history')]
        content, = window.winfo_children()
        table, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'Treeview']
        assert table.heading('previous', 'text') == 'Previous reference'
        assert table.heading('current', 'text') == 'New reference'
        assert table.heading('corrected_by', 'text') == 'Corrected by'
        assert table.heading('corrected_utc', 'text') == 'When (UTC)'
        assert [tuple(map(str, table.item(item, 'values'))) for item in table.get_children()] == [
            ('9042', '5679', correction['corrected_by'], correction['corrected_utc'])]
        details, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'TFrame']
        caption, displayed_reason = details.winfo_children()
        assert caption.cget('text') == 'Reason' and displayed_reason.cget('text') == reason
    finally:
        root.destroy()
    fresh = LegacyWorkspace(batch_id).request('published')
    assert fresh['batch']['state'] == 'DONE' and not fresh['batch']['locked']
    assert hashlib.sha256(published_mdb.read_bytes()).hexdigest() != completed_hash
    assert [(doc['value'], doc['status']) for doc in fresh['documents']] == [
        (value, 0) for value in (*saved[:2], '5679')]
    assert fresh['documents'][2]['fields'][0]['ocr_value'] == '1111|2222'
    assert fresh['documents'][2]['ocr_corrections'] == [correction]
    assert [(hit['value'], hit['frame']) for hit in fresh['documents'][2]['ocr_locations']] == [
        ('5678', 0), ('5679', 1)]
    assert fingerprint_source() == before
    print(f'PASS: batch {batch_id} published and displayed the OCR correction reason with its history.')


def exercise_batch_history(folder):
    before = fingerprint_source()
    for number in (1, 2):
        Image.new('RGB', (64, 64), 'white').save(folder / f'{number}.tif')
    results = folder / 'results.txt'
    results.write_text('1.tif|1234\n2.tif|5678\n', encoding='utf-8')
    workspace = LegacyWorkspace.import_tiff_folder(folder, ocr_results=results)
    batch = workspace.batch_id
    workspace.open_batch(batch)
    for position, value in enumerate(('1111', '2222'), 1):
        workspace.confirm(batch, position, value)
    workspace.finish(batch)

    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        empty = app.batch_history_button.invoke()
        assert any(widget.cget('text') == 'No corrections recorded for this batch.'
                   for widget in root.nametowidget(empty).winfo_children()[0].winfo_children()
                   if widget.winfo_class() == 'TLabel')
        root.nametowidget(empty).destroy()
        app.reopen_button.invoke()
        for position, reference in enumerate(('1234', '5678'), 1):
            app.show_document(position)
            app.value.set(reference)
            with patch('datavalidation_app.ui.simpledialog.askstring', return_value=f'Checked scan {position}.'):
                app.confirm_button.invoke()
        assert app.finish_button.instate(('!disabled',))
        app.finish_button.invoke()
        app = ValidationApp(Toplevel(root), LegacyWorkspace(batch), legacy=True)
        try:
            app.root.withdraw()
            app.open_button.invoke()
            published = app.workspace.request('published')
            assert published['batch']['state'] == 'DONE'
            app.ocr_filter.set('Mismatch')
            app.update_document_list()
            assert not app.documents.get_children()
            history = [document['ocr_corrections'][0] for document in published['documents']]
            assert all(entry['corrected_by'] and entry['corrected_utc'] for entry in history)
            mdb = Path(published['scan_paths']['1']).with_name('Data.mdb')
            digest = hashlib.sha256(mdb.read_bytes()).digest()
            with patch.object(app.workspace, 'request', side_effect=AssertionError('History must use the loaded snapshot')):
                window = app.root.nametowidget(app.batch_history_button.invoke())
                content, = window.winfo_children()
                table, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'Treeview']
                items = table.get_children()
                assert [tuple(map(str, table.item(item, 'values'))) for item in items] == [
                    (str(i), entry['previous'], entry['current'], entry['corrected_by'], entry['corrected_utc'])
                    for i, entry in enumerate(history, 1)
                ]
                assert [(e['previous'], e['current']) for e in history] == [('1111', '1234'), ('2222', '5678')]
                details, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'TFrame']
                reason = details.winfo_children()[1]
                for i, item in enumerate(items, 1):
                    table.selection_set(item)
                    table.event_generate('<<TreeviewSelect>>')
                    assert reason.cget('text') == f'Checked scan {i}.'
                window.destroy()
                # Older snapshots may omit any of the audit metadata.
                app.records[0]['ocr_corrections'] = [{'previous': '1111', 'current': '1234'}]
                window = app.show_batch_correction_history()
                content, = window.winfo_children()
                table, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'Treeview']
                first = table.get_children()[0]
                assert table.item(first, 'values')[-2:] == ('Not recorded', 'Not recorded')
                table.selection_set(first)
                table.event_generate('<<TreeviewSelect>>')
                details, = [widget for widget in content.winfo_children() if widget.winfo_class() == 'TFrame']
                assert details.winfo_children()[1].cget('text') == 'Not recorded'
                window.destroy()
            assert hashlib.sha256(mdb.read_bytes()).digest() == digest
            assert app.workspace.request('published') == published
        finally:
            app.root.destroy()
    finally:
        root.destroy()
    assert fingerprint_source() == before
    print(f'PASS: batch {batch} displayed both corrections after completion and reopen.')


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--windows-ocr', action='store_true', help='Recognize TIFF pixels with Windows OCR.')
    parser.add_argument('--desktop', action='store_true', help='Use the desktop TIFF import controls.')
    parser.add_argument('--files', action='store_true', help='Exercise individual TIFF selection with --desktop.')
    parser.add_argument('--rerun', action='store_true', help='Rerun Windows OCR on an older-style batch.')
    parser.add_argument('--batch-history', action='store_true', help='Verify batch-wide correction history.')
    args = parser.parse_args()
    if args.files and not args.desktop:
        parser.error('--files requires --desktop.')
    if args.desktop and not args.windows_ocr:
        parser.error('--desktop requires --windows-ocr.')
    with TemporaryDirectory(dir='.local', prefix='ocr-prefill-') as directory:
        if args.batch_history:
            exercise_batch_history(Path(directory))
        elif args.rerun:
            exercise_rerun(Path(directory))
        else:
            exercise(Path(directory), windows_ocr=args.windows_ocr, desktop=args.desktop, files=args.files)
