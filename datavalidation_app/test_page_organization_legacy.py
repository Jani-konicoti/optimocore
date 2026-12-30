"""Exercise the page organization editor on a disposable SQL/Jet batch."""

from hashlib import sha256
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_highlight_legacy import check_display, drag
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_sticky_note_legacy import delete_note, edit_note
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import StickyNoteDialog, ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing page organization on {batch_id}.', flush=True)
    original = workspace.request('published')
    scan = Path(original['documents'][0]['images'][0])
    frames = [Image.new('RGB', (80, 100), color) for color in ('tomato', 'white')]
    frames[0].save(scan, save_all=True, append_images=frames[1:])
    folder = scan.parent
    work = folder / f'{batch_id}.mdb'
    published = folder / 'Data.mdb'
    scan_hash = sha256(scan.read_bytes()).digest()
    first_note = 'Keep with TIFF frame one'
    second_note = 'Move with TIFF frame two'
    first_key = f'{scan.name}:0'
    second_key = f'{scan.name}:1'
    first_page, second_page = (str(scan), 0), (str(scan), 1)
    root = Tk()
    root.geometry('900x620')
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.sync_review_menus()
        assert app.tools_menu.entrycget('Organize pages…', 'state') == 'disabled'
        app.open_batch()
        root.update()
        app.value.set('1234')
        edit_note(app, first_note)
        assert app.show_scan_page(1)
        edit_note(app, second_note)
        area = (0.2, 0.2, 0.7, 0.6)
        invoke(app, 'Rectangular highlight')
        drag(app, area)
        highlight = workspace.request('read')['documents'][0]['scan_highlights'][second_key]
        assert app.show_scan_page(0)
        assert app.value.get() == '1234'
        assert app.preview.find_withtag('sticky-note')
        before = sha256(work.read_bytes()).digest(), sha256(published.read_bytes()).digest()
        invoke(app, 'Organize pages…')
        dialog = app.page_organization
        dialog.select('1:1')
        dialog.up.invoke()
        assert dialog.order() == ([1, 2], [['1:1', '1:0', '3:0'], ['2:0']])
        assert (sha256(work.read_bytes()).digest(), sha256(published.read_bytes()).digest()) == before
        dialog.destroy()
        assert app.value.get() == '1234'
        assert workspace.request('read')['batch']['grouping'] == original['batch']['grouping']
        snapshot = workspace.request('read')
        expect_rejected(
            lambda: workspace.regroup_pages(batch_id, [['1:0', '1:1', '3:0'], ['2:0']],
                                            snapshot['batch']['grouping'], document_order=[1, 1]),
            'every current document exactly once',
        )

        app.reorder_thumbnail((1, 1), (1, 0))
        assert app.scan_pages[:2] == [second_page, first_page]
        assert app.page_index == 1 and app.value.get() == '1234'
        assert app.preview.find_withtag('sticky-note')
        edit_note(app, '', expected=first_note, cancel=True)
        assert app.show_scan_page(0)
        assert app.preview.find_withtag('sticky-note')
        edit_note(app, '', expected=second_note, cancel=True)
        before_transfer = sha256(work.read_bytes()).digest()
        expected = [['2:0', '1:1'], ['1:0', '3:0']]
        errors = []

        def regroup_while_note_is_open():
            note = next(child for child in root.winfo_children() if isinstance(child, StickyNoteDialog))
            try:
                assert note.entry.get('1.0', 'end-1c') == second_note
                invoke(app, 'Organize pages…')
                organization = app.page_organization
                organization.select('1:1')
                organization.destination.current(0)
                organization.destination.event_generate('<<ComboboxSelected>>')
                organization.transfer.invoke()
                organization.select('document-2')
                organization.up.invoke()
                assert organization.order() == ([2, 1], expected)
                assert sha256(work.read_bytes()).digest() == before_transfer
                organization.save_button.invoke()
                assert not organization.winfo_exists()
                assert app.position == 2 and app.value.get() == '1234'
                app.show_document(1)
                assert app.show_scan_page(1)
                assert app.scan_pages[app.page_index] == second_page
                regrouped = sha256(work.read_bytes()).digest()
                note.entry.delete('1.0', 'end')
                note.entry.insert('1.0', 'Stale edit from the old document')
                note.ok()
                assert note.winfo_exists(), 'A stale note editor saved to the new document.'
                assert 'Reopen the sticky note' in note.feedback.cget('text')
                with patch('datavalidation_app.ui.messagebox.askokcancel', return_value=True):
                    note.delete_button.invoke()
                assert note.winfo_exists(), 'A stale note editor deleted from the new document.'
                assert 'Reopen the sticky note' in note.feedback.cget('text')
                assert sha256(work.read_bytes()).digest() == regrouped
            except Exception as error:
                errors.append(error)
            finally:
                if note.winfo_exists():
                    note.cancel()

        root.after(50, regroup_while_note_is_open)
        invoke(app, 'Sticky note…')
        if errors:
            raise errors[0]
        assert sha256(published.read_bytes()).digest() == before[1]
        assert [row['document'] for row in app.records] == [2, 1]
        assert [row['page_group'] for row in app.records] == expected
        assert [row['scan_notes'] for row in app.records] == [{second_key: second_note}, {first_key: first_note}]
        assert [row['scan_highlights'] for row in app.records] == [{second_key: highlight}, {}]
        check_display(app, area)
        after_save = sha256(work.read_bytes()).digest()
        expect_rejected(lambda: workspace.regroup_pages(batch_id, expected, None, document_order=[2, 1]),
                        'The grouping changed')
        assert sha256(work.read_bytes()).digest() == after_save
        app.split_button.invoke()
        assert app.position == 2
        split_id = app.records[1]['document']
        assert split_id not in (1, 2)
        assert [row['document'] for row in app.records] == [2, split_id, 1]
        assert [row['scan_notes'] for row in app.records] == [{}, {second_key: second_note}, {first_key: first_note}]
        assert app.scan_pages == [second_page] and app.preview.find_withtag('sticky-note')
        app.show_document(3)
        assert app.value.get() == '1234'
        app.show_document(2)
        app.value.set('9999')
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=True):
            app.merge_button.invoke()
        assert [row['document'] for row in app.records] == [2, 1]
        assert [row['page_group'] for row in app.records] == expected
        assert app.scan_pages[app.page_index] == second_page
        assert app.preview.find_withtag('sticky-note') and app.value.get() != '9999'
        app.show_document(2)
        assert app.value.get() == '1234'
        app.confirm_button.invoke()
        invoke(app, 'Pause batch')
        root.destroy()

        fresh = LegacyWorkspace(batch_id)
        snapshot = fresh.request('published')
        assert snapshot['batch']['sql_state'] == 'PAUSED' and not snapshot['batch']['locked']
        assert [row['page_group'] for row in snapshot['documents']] == expected
        assert [row['scan_notes'] for row in snapshot['documents']] == [{second_key: second_note}, {first_key: first_note}]
        assert [row['scan_highlights'] for row in snapshot['documents']] == [{second_key: highlight}, {}]
        root = Tk()
        root.geometry('900x620')
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        assert [row['document'] for row in app.records] == [2, 1]
        assert [row['page_group'] for row in app.records] == expected
        app.show_document(1)
        app.value.set('5678')
        assert app.show_scan_page(1)
        root.update()
        assert app.scan_pages[app.page_index] == second_page and app.preview.find_withtag('sticky-note')
        check_display(app, area)
        delete_note(app, second_note)
        assert app.value.get() == '5678' and not app.preview.find_withtag('sticky-note')
        assert [row['scan_notes'] for row in fresh.request('read')['documents']] == [{}, {first_key: first_note}]
        assert fresh.request('published')['documents'][0]['scan_notes'] == {second_key: second_note}
        app.confirm_button.invoke()
        invoke(app, 'Complete batch')
        invoke(app, 'Export PDFs')
        check_export(fresh)
        final = LegacyMonitor().batch_snapshot(batch_id)
        assert final['batch']['sql_state'] == 'EXPORTED' and not final['batch']['locked']
        assert [row['page_group'] for row in final['documents']] == expected
        assert [row['scan_notes'] for row in fresh.request('published')['documents']] == [{}, {first_key: first_note}]
        assert [row['scan_highlights'] for row in fresh.request('published')['documents']] == [{second_key: highlight}, {}]
        assert sha256(scan.read_bytes()).digest() == scan_hash
    finally:
        if root.winfo_exists():
            root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: {batch_id} preserved frame notes, highlights and page order through regrouping, reopen and PDF export.')


if __name__ == '__main__':
    exercise()
