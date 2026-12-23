"""Verify barcode source pages and unresolved review through regrouping and export."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, Toplevel
from unittest.mock import patch

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_barcode_intake_legacy import draw_barcode
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


SHORT = '000000123456'
LONG = '99987654321098765432'
CLEAR = '000000345678'


def make_scans(folder):
    frames = []
    for index, barcode in enumerate((SHORT, LONG, CLEAR)):
        frame = Image.new('RGB', (1120, 485), (255, 255, 240 + index))
        draw_barcode(frame, barcode, 145, code128=barcode == LONG)
        frames.append(frame)
    frames[0].save(folder / '01-conflict.tif', save_all=True, append_images=[frames[1]])
    frames[2].save(folder / '02-clear.tif')


def exercise():
    source = fingerprint_source()
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        make_scans(folder)
        workspace = LegacyWorkspace.import_tiff_folder(folder, barcode_fields=True)
        results = folder / 'CodeReader.txt'
        results.write_text(f'01-conflict.tif|{SHORT}|{LONG}\n02-clear.tif|{CLEAR}\n', encoding='utf-8')
        saved_results = LegacyWorkspace.import_tiff_folder(folder, barcode_results=results, barcode_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing barcode provenance under structural edits on {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()

    def open_review(owner):
        review = ValidationApp(Toplevel(root), owner, legacy=True)
        review.root.geometry('900x620')
        review.open_batch()
        invoke(review, 'Unresolved documents…')
        return review

    def confirm(name, value):
        app.field_inputs[ids[name]].set(value)
        app.field_buttons[ids[name]].invoke()

    def reasons(document):
        return queue.table.item(str(document), 'values')[0]

    def select_candidate(code, frame, page):
        choice = (code, page)
        assert choice in app.barcode_choices, (choice, app.barcode_choices)
        app.barcode_candidates.current(app.barcode_choices.index(choice))
        app.barcode_candidates.event_generate('<<ComboboxSelected>>')
        root.update()
        assert app.page_index == page and app.scan_pages[page][1] == frame
        assert app.scan.getpixel((0, 0)) == (255, 255, 240 + frame)
        assert app.field_inputs[ids['BARCODECOMPLETO']].get() == code

    try:
        app = open_review(workspace)
        queue = app.exceptions_window
        assert app.preview.winfo_height() > 50 and app.scan_preview is not None
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        conflict_id, clear_id = (record['document'] for record in app.records)
        assert 'Conflicting barcodes' in reasons(conflict_id)
        assert queue.table.column('issues', 'width') >= queue.issue_font.measure(reasons(conflict_id))
        assert all(button.winfo_viewable() and button.winfo_height() >= button.winfo_reqheight()
                   for button in (queue.previous, queue.next, queue.open_button))
        app.show_document(2)
        for field, value in [('REFERENCE', '5678'), ('BARCODECOMPLETO', CLEAR), ('BARCODE', CLEAR)]:
            confirm(field, value)
        assert queue.positions == {str(conflict_id): 1}
        queue.previous.invoke()
        assert app.position == 1 and queue.next.instate(('disabled',))
        app.field_inputs[ids['REFERENCE']].set('1234')
        select_candidate(SHORT, 0, 0)

        app.reorder_thumbnail((1, 1), (1, 0))
        assert [frame for _, frame in app.scan_pages] == [1, 0]
        select_candidate(LONG, 1, 0)
        select_candidate(SHORT, 0, 1)
        assert app.field_inputs[ids['REFERENCE']].get() == '1234'

        app.split_button.invoke()
        assert app.position == 2
        left, right, clear = app.records
        split_id = right['document']
        assert (left['document'], clear['document']) == (conflict_id, clear_id)
        assert queue.positions == {str(conflict_id): 1, str(split_id): 2}
        assert [(hit['value'], hit['frame']) for hit in left['barcode_locations']] == [(LONG, 1)]
        assert [(hit['value'], hit['frame']) for hit in right['barcode_locations']] == [(SHORT, 0)]
        for document in (conflict_id, split_id):
            reason = reasons(document)
            assert 'Complete barcode needs confirmation' in reason, reason
            assert 'Conflicting barcodes' not in reason and 'Barcode missing' not in reason
        assert app.barcode_choices == [(SHORT, 0)]
        select_candidate(SHORT, 0, 0)
        queue.previous.invoke()
        assert app.barcode_choices == [(LONG, 0)]
        select_candidate(LONG, 1, 0)
        assert app.field_inputs[ids['REFERENCE']].get() == '1234'
        queue.next.invoke()
        app.field_inputs[ids['REFERENCE']].set('9999')

        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=True):
            app.merge_button.invoke()
        assert [record['document'] for record in app.records] == [conflict_id, clear_id]
        assert queue.positions == {str(conflict_id): 1} and 'Conflicting barcodes' in reasons(conflict_id)
        assert app.field_inputs[ids['REFERENCE']].get() == '1234'
        select_candidate(LONG, 1, 0)
        select_candidate(SHORT, 0, 1)
        confirm('REFERENCE', '1234')
        grouping = workspace.request('read')['batch']['grouping']
        invoke(app, 'Pause batch')
        app.root.destroy()

        reopened = LegacyWorkspace(batch_id)
        published = reopened.request('published')
        assert published['batch']['grouping'] == grouping
        assert published['batch']['state'] == 'PAUSED' and not published['batch']['locked']
        app = open_review(reopened)
        queue = app.exceptions_window
        assert [record['document'] for record in app.records] == [conflict_id, clear_id]
        assert queue.positions == {str(conflict_id): 1}
        queue.table.selection_set(str(conflict_id))
        queue.open_button.invoke()
        select_candidate(LONG, 1, 0)
        assert values(reopened.request('read'))[0]['BARCODECOMPLETO'] == ('', 1)
        confirm('BARCODECOMPLETO', LONG)
        assert values(reopened.request('read'))[0]['BARCODE'] == (LONG[3:], 1)
        assert queue.positions == {str(conflict_id): 1}
        assert 'Derived barcode needs confirmation' in reasons(conflict_id)
        expect_rejected(lambda: reopened.finish(batch_id), 'Confirm every document')
        confirm('BARCODE', LONG[3:])
        assert not queue.positions
        invoke(app, 'Complete batch')
        invoke(app, 'Export PDFs')
        check_export(reopened)
        snapshot = LegacyMonitor().batch_snapshot(batch_id)
        assert snapshot['batch']['sql_state'] == 'EXPORTED' and not snapshot['batch']['locked']
        assert [row['BARCODE'] for row in values(snapshot)] == [(LONG[3:], 0), (CLEAR, 0)]
        app.root.destroy()

        app = open_review(saved_results)
        queue = app.exceptions_window
        first = app.records[0]
        ids = {field['name']: field['id'] for field in first['fields']}
        assert 'Conflicting barcodes' in reasons(first['document'])
        assert not first['barcode_locations'] and app.barcode_candidates is None
        confirm('BARCODECOMPLETO', SHORT)
        saved = values(saved_results.request('read'))[0]
        assert saved['BARCODECOMPLETO'] == (SHORT, 0) and saved['BARCODE'] == (SHORT, 1)
        invoke(app, 'Pause batch')
        print(f'PASS: {saved_results.batch_id} accepted manual correction without invented source links.')
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: {batch_id} preserved barcode provenance and unresolved review through structural edits and export.')


if __name__ == '__main__':
    exercise()
