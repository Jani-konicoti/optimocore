"""Draw, rotate, publish, reopen and erase one rectangular highlight per TIFF frame."""

from hashlib import sha256
from pathlib import Path
from tkinter import Tk

from PIL import Image, ImageTk
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp

SIZE = (200, 300)


def yellow_box(app):
    """Return the tinted area as displayed, relative to the scan's top-left corner."""
    shown = ImageTk.getimage(app.scan_preview).convert('RGB')
    return shown.getchannel('B').point(lambda value: 255 if value == 0 else 0).getbbox(), shown.size


def drag(app, box, *, release=True):
    """Drag between fractions of the displayed scan with real canvas events."""
    app.root.update()
    x0, y0, x1, y1 = app.preview.bbox('scan-image')
    points = [(round(x0 + (x1 - x0) * x - app.preview.canvasx(0)), round(y0 + (y1 - y0) * y - app.preview.canvasy(0)))
              for x, y in (box[:2], box[2:])]
    app.preview.event_generate('<Button-1>', x=points[0][0], y=points[0][1])
    app.preview.event_generate('<B1-Motion>', x=points[1][0], y=points[1][1])
    assert app.preview.find_withtag('highlight-draft')
    if release:
        app.preview.event_generate('<ButtonRelease-1>', x=points[1][0], y=points[1][1])
    app.root.update()


def check_close(actual, expected, tolerance):
    assert actual is not None and all(abs(a - b) <= tolerance for a, b in zip(actual, expected, strict=True)), (
        actual, expected)


def check_display(app, fractions):
    app.root.update()
    box, (width, height) = yellow_box(app)
    check_close(box, (fractions[0] * width, fractions[1] * height, fractions[2] * width, fractions[3] * height), 3)


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing rectangular highlights on {batch_id}.', flush=True)
    scan = Path(workspace.request('published')['documents'][0]['images'][0])
    with Image.new('RGB', SIZE, 'white') as first, Image.new('RGB', SIZE, 'white') as second:
        first.save(scan, save_all=True, append_images=[second])
    first_key, key = f'{scan.name}:0', f'{scan.name}:1'
    page = (str(scan), 1)
    scan_hash = sha256(scan.read_bytes()).digest()
    published_mdb = scan.with_name('Data.mdb')
    baseline = sha256(published_mdb.read_bytes()).digest()

    def saved(space, action='read'):
        return space.request(action)['documents'][0]['scan_highlights']

    def reopen():
        root = Tk()
        root.geometry('900x620')
        space = LegacyWorkspace(batch_id)
        app = ValidationApp(root, space, legacy=True)
        app.open_batch()
        root.update()
        app.show_document(1)
        assert app.show_scan_page(1)
        root.update()
        return root, space, app

    root, workspace, app = reopen()
    try:
        app.value.set('1234')
        app.entry.focus_force()
        root.update()
        assert app.erase_highlight_button.instate(('disabled',))

        invoke(app, 'Rectangular highlight')
        assert app.highlight_drawing and app.preview.cget('cursor') == 'crosshair'
        drag(app, (0.2, 0.2, 0.6, 0.6), release=False)
        app.preview.event_generate('<Escape>')
        root.update()
        assert not app.highlight_drawing and not app.preview.find_withtag('highlight-draft')
        assert root.focus_get() == app.entry and saved(workspace) == {}

        # Drag from the lower right to the upper left.
        invoke(app, 'Rectangular highlight')
        drag(app, (0.5, 0.4, 0.1, 0.2))
        box = saved(workspace)[key]
        check_close(box, (20, 60, 100, 120), 2)
        check_display(app, (0.1, 0.2, 0.5, 0.4))
        assert app.value.get() == '1234' and root.focus_get() == app.entry
        assert saved(workspace, 'published') == {}
        assert sha256(published_mdb.read_bytes()).digest() == baseline

        app.zoom_in.invoke()
        app.zoom_in.invoke()
        check_display(app, (0.1, 0.2, 0.5, 0.4))
        assert saved(workspace)[key] == box

        # A saved box follows each preview rotation; the stored source pixels stay put.
        for menu, fractions in ((1, (0.6, 0.1, 0.8, 0.5)), (1, (0.5, 0.6, 0.9, 0.8)), (1, (0.2, 0.5, 0.4, 0.9))):
            app.rotation_menu.invoke(menu)
            check_display(app, fractions)
            assert saved(workspace)[key] == box
        # Draw while rotated 270 degrees and zoomed: this replaces the only box on the frame.
        invoke(app, 'Rectangular highlight')
        drag(app, (0.2, 0.5, 0.4, 0.9))
        box = saved(workspace)[key]
        check_close(box, (20, 60, 100, 120), 2)
        app.rotation_menu.invoke('Save page rotation')

        for bad in ([0, 0, 201, 10], [5, 5, 5, 10], [-1, 0, 5, 5], [0, 0, 5], [0, 0, 5.5, 5], 'box'):
            expect_rejected(lambda: workspace.save_highlight(batch_id, 1, page, bad, box), 'inside the scan page')
        expect_rejected(lambda: workspace.save_highlight(batch_id, 1, page, None, None), 'highlight changed')
        expect_rejected(lambda: workspace.save_highlight(batch_id, 2, page, None, box), 'current document')
        expect_rejected(lambda: workspace.save_highlight(batch_id, 1, (str(scan), 2), [0, 0, 5, 5], None),
                        'existing TIFF frame')
        expect_rejected(lambda: workspace.save_highlight(batch_id, 1, page, None, box, document=99),
                        'document changed')

        app.show_scan_page(0)
        root.update()
        assert yellow_box(app)[0] is None and app.erase_highlight_button.instate(('disabled',))
        expect_rejected(lambda: workspace.save_highlight(batch_id, 1, (str(scan), 0), None, None), 'no saved highlight')
        app.fit_selector.set('Fit page')
        invoke(app, 'Rectangular highlight')
        drag(app, (0.25, 0.25, 0.75, 0.75))
        assert set(saved(workspace)) == {first_key, key}
        first_box = saved(workspace)[first_key]
        app.confirm_button.invoke()
        invoke(app, 'Pause batch')
        root.destroy()

        assert saved(LegacyWorkspace(batch_id), 'published') == {first_key: first_box, key: box}
        expect_rejected(lambda: LegacyWorkspace(batch_id).save_highlight(batch_id, 1, page, None, box), 'Open the batch')
        root, workspace, app = reopen()
        check_display(app, (0.2, 0.5, 0.4, 0.9))
        invoke(app, 'Erase highlight')
        assert yellow_box(app)[0] is None and app.erase_highlight_button.instate(('disabled',))
        assert saved(workspace) == {first_key: first_box}
        assert saved(workspace, 'published') == {first_key: first_box, key: box}
        invoke(app, 'Pause batch')
        root.destroy()

        root, workspace, app = reopen()
        assert yellow_box(app)[0] is None and saved(workspace) == {first_key: first_box}
        app.show_scan_page(0)
        check_display(app, (0.25, 0.25, 0.75, 0.75))
        app.show_document(2)
        app.value.set('5678')
        app.confirm_button.invoke()
        invoke(app, 'Complete batch')
        invoke(app, 'Export PDFs')
        check_export(workspace)
        for path in (OUTPUT_ROOT / str(batch_id)).glob('*.pdf'):
            assert all(not pdf_page.get('/Annots') for pdf_page in PdfReader(path).pages)
        final = LegacyMonitor().batch_snapshot(batch_id)['batch']
        assert final['sql_state'] == 'EXPORTED' and not final['locked']
        app.show_document(1)
        app.show_scan_page(0)
        check_display(app, (0.25, 0.25, 0.75, 0.75))
        assert app.highlight_button.instate(('disabled',)) and app.erase_highlight_button.instate(('disabled',))
        assert sha256(scan.read_bytes()).digest() == scan_hash
    finally:
        try:
            root.destroy()
        except Exception:
            pass  # Already closed between reopen steps.
        assert fingerprint_source() == source
    print(f'PASS: {batch_id} kept highlights through zoom, rotation, pause and reopen, erased one, and left PDFs clean.')


if __name__ == '__main__':
    exercise()
