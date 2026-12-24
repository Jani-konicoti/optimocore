"""Verify one review sticky note survives publication without entering the PDF."""

from hashlib import sha256
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import StickyNoteDialog, ValidationApp


def edit_note(app, text, *, expected='', cancel=False):
    handled = []

    def fill_dialog():
        dialog = next(child for child in app.root.winfo_children() if isinstance(child, StickyNoteDialog))
        try:
            assert dialog.entry.get('1.0', 'end-1c') == expected
            if not cancel:
                dialog.entry.delete('1.0', 'end')
                dialog.entry.insert('1.0', 'X' * 256)
                dialog.ok()
                assert '255 characters' in dialog.feedback.cget('text')
                dialog.entry.delete('1.0', 'end')
                dialog.entry.insert('1.0', text)
                dialog.ok()
                assert not dialog.winfo_exists(), dialog.feedback.cget('text')
            handled.append(True)
        finally:
            if dialog.winfo_exists():
                dialog.cancel()

    app.root.after(50, fill_dialog)
    invoke(app, 'Sticky note…')
    assert handled


def delete_note(app, expected, *, cancel=False, stale=False):
    handled = []

    def use_dialog():
        dialog = next(child for child in app.root.winfo_children() if isinstance(child, StickyNoteDialog))
        try:
            assert dialog.entry.get('1.0', 'end-1c') == expected
            if not dialog.winfo_viewable():
                dialog.wait_visibility()
            dialog.update_idletasks()
            assert dialog.delete_button.winfo_viewable(), (
                dialog.geometry(), dialog.delete_button.winfo_geometry(), dialog.delete_button.pack_info())
            assert dialog.winfo_reqwidth() <= 900 and dialog.winfo_reqheight() <= 620
            with patch('datavalidation_app.ui.messagebox.askokcancel', return_value=not cancel):
                dialog.delete_button.invoke()
            if stale:
                assert 'sticky note changed' in dialog.feedback.cget('text')
            else:
                assert bool(dialog.winfo_exists()) == cancel
            handled.append(True)
        finally:
            if dialog.winfo_exists():
                dialog.cancel()

    app.root.after(50, use_dialog)
    invoke(app, 'Sticky note…')
    assert handled


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing sticky note on {batch_id}.', flush=True)
    published = workspace.request('published')
    scan = Path(published['documents'][0]['images'][0])
    with Image.new('RGB', (92, 110), 'white') as first, Image.new('RGB', (92, 110), 'tomato') as second:
        first.save(scan, save_all=True, append_images=[second])
    key = f'{scan.name}:1'
    first_key = f'{scan.name}:0'
    scan_hash = sha256(scan.read_bytes()).digest()
    published_mdb = scan.with_name('Data.mdb')
    baseline = sha256(published_mdb.read_bytes()).digest()
    root = Tk()
    root.geometry('900x620')
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        root.update()
        app.value.set('1234')
        app.show_scan_page(1)
        edit_note(app, 'Review note')
        text = 'Check the recipient\nConfirmed against the second scan page.'
        edit_note(app, text, expected='Review note')
        app.entry.focus_force()
        root.update()
        edit_note(app, '', expected=text, cancel=True)
        assert root.focus_get() == app.entry
        assert app.value.get() == '1234'
        assert app.preview.find_withtag('sticky-note')
        assert workspace.request('read')['documents'][0]['scan_notes'] == {key: text}
        assert workspace.request('published')['documents'][0]['scan_notes'] == {}
        assert sha256(published_mdb.read_bytes()).digest() == baseline
        expect_rejected(
            lambda: workspace.save_sticky_note(batch_id, 1, (str(scan), 1), 'Stale edit', 'Review note'),
            'sticky note changed',
        )
        app.show_scan_page(0)
        assert not app.preview.find_withtag('sticky-note')
        edit_note(app, 'Keep this frame note')
        assert app.value.get() == '1234'
        app.confirm_button.invoke()
        invoke(app, 'Pause batch')
        root.destroy()
        root = Tk()
        root.geometry('900x620')

        reopened = LegacyWorkspace(batch_id)
        saved = reopened.request('published')
        assert saved['batch']['sql_state'] == 'PAUSED' and not saved['batch']['locked']
        assert saved['documents'][0]['scan_notes'] == {first_key: 'Keep this frame note', key: text}
        expect_rejected(
            lambda: reopened.delete_sticky_note(batch_id, 1, (str(scan), 1), text),
            'Open the batch',
        )
        app = ValidationApp(root, reopened, legacy=True)
        app.open_batch()
        root.update()
        app.show_document(1)
        assert app.show_scan_page(1)
        root.update()
        assert app.preview.find_withtag('sticky-note')
        edit_note(app, '', expected=text, cancel=True)
        delete_note(app, text, cancel=True)
        assert reopened.request('read')['documents'][0]['scan_notes'][key] == text
        app.value.set('4321')
        # Write through the bridge so this view still holds the previous note.
        reopened.request('save-sticky-note', position=1, scan_id=reopened.page_scan_id(str(scan)),
                         frame=1, text='Changed note', previous=text)
        delete_note(app, text, stale=True)
        assert reopened.request('read')['documents'][0]['scan_notes'][key] == 'Changed note'
        app.records[0]['scan_notes'][key] = 'Changed note'
        expect_rejected(
            lambda: LegacyWorkspace(batch_id).delete_sticky_note(batch_id, 1, (str(scan), 1), 'Changed note'),
            'Open the batch',
        )
        delete_note(app, 'Changed note')
        assert app.value.get() == '4321'
        assert not app.preview.find_withtag('sticky-note')
        assert reopened.request('read')['documents'][0]['scan_notes'] == {first_key: 'Keep this frame note'}
        assert reopened.request('published')['documents'][0]['scan_notes'][key] == text
        invoke(app, 'Pause batch')
        root.destroy()
        root = Tk()
        root.geometry('900x620')
        reopened = LegacyWorkspace(batch_id)
        assert reopened.request('published')['documents'][0]['scan_notes'] == {first_key: 'Keep this frame note'}
        app = ValidationApp(root, reopened, legacy=True)
        app.open_batch()
        root.update()
        app.show_document(1)
        assert app.show_scan_page(1)
        root.update()
        assert not app.preview.find_withtag('sticky-note')
        app.show_scan_page(0)
        root.update()
        assert app.preview.find_withtag('sticky-note')
        delete_note(app, 'Keep this frame note')
        assert reopened.request('read')['documents'][0]['scan_notes'] == {}
        invoke(app, 'Pause batch')
        root.destroy()
        root = Tk()
        root.geometry('900x620')
        reopened = LegacyWorkspace(batch_id)
        assert reopened.request('published')['documents'][0]['scan_notes'] == {}
        app = ValidationApp(root, reopened, legacy=True)
        app.open_batch()
        root.update()
        app.show_document(1)
        assert not app.preview.find_withtag('sticky-note')
        expect_rejected(
            lambda: reopened.delete_sticky_note(batch_id, 1, (str(scan), 0), ''),
            'no saved sticky note',
        )
        edit_note(app, 'New note after last deletion')
        app.show_document(2)
        app.value.set('5678')
        app.confirm_button.invoke()
        invoke(app, 'Complete batch')
        invoke(app, 'Export PDFs')
        check_export(reopened)
        for path in (OUTPUT_ROOT / str(batch_id)).glob('*.pdf'):
            assert all(not page.get('/Annots') for page in PdfReader(path).pages)
        assert reopened.request('published')['documents'][0]['scan_notes'] == {first_key: 'New note after last deletion'}
        final = LegacyMonitor().batch_snapshot(batch_id)['batch']
        assert final['sql_state'] == 'EXPORTED' and not final['locked']
        assert sha256(scan.read_bytes()).digest() == scan_hash
        app.show_document(1)
        app.show_scan_page(0)
        with patch('datavalidation_app.ui.messagebox.showinfo') as view:
            invoke(app, 'Sticky note…')
            view.assert_called_once_with('Sticky note', 'New note after last deletion', parent=root)
        expect_rejected(
            lambda: reopened.delete_sticky_note(batch_id, 1, (str(scan), 0), 'New note after last deletion'),
            'Open the batch',
        )
    finally:
        root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: {batch_id} saved/deleted frame notes, preserved another frame and exported matching PDFs.')


if __name__ == '__main__':
    exercise()
