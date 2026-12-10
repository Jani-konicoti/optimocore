"""Verify working and published frame rotation, then compare embedded PDF pixels."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, Toplevel

from PIL import Image, ImageDraw, ImageTk
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.monitor_explorer import BatchExplorer
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.scan_pages import rotation_key
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    first, second, third = [Image.new('RGB', (40, 60), color) for color in ('white', 'blue', 'yellow')]
    ImageDraw.Draw(second).rectangle((3, 7, 16, 25), fill='red')
    expected = second.transpose(Image.Transpose.ROTATE_270)
    with TemporaryDirectory() as directory:
        ingested = [Path(directory) / file for file in ('01.tif', '02.tif')]
        first.save(ingested[0], save_all=True, append_images=[second], dpi=(120, 240))
        third.save(ingested[1])
        inputs = [sha256(path.read_bytes()).hexdigest() for path in ingested]
        workspace = LegacyWorkspace.import_tiff_files(ingested)
        batch_id = workspace.batch_id
        print(f'Testing saved frame rotation on batch {batch_id}.', flush=True)
        root = Tk()
        try:
            app = ValidationApp(root, workspace, legacy=True)
            app.open_batch()
            root.update()
            app.show_document(1)
            app.show_scan_page(1)
            path, frame = page = app.scan_pages[1]
            key = rotation_key(*page)
            images = [Path(doc['image']) for doc in app.records]
            before = [sha256(image.read_bytes()).hexdigest() for image in images]
            assert frame == 1
            assert app.rotation_menu.entrycget('Save page rotation', 'state') == 'disabled'
            expect_rejected(lambda: workspace.save_page_rotation(batch_id, 2, page, 1, 0), 'current document')
            expect_rejected(lambda: workspace.save_page_rotation(batch_id, 1, (path, 8), 1, 0), 'existing TIFF frame')
            app.rotation_menu.invoke(1)
            assert app.rotation_menu.entrycget('Save page rotation', 'state') == 'normal'
            app.rotation_menu.invoke('Save page rotation')
            assert workspace.request('read')['documents'][0]['page_rotations'] == {key: 1}
            assert workspace.request('published')['documents'][0]['page_rotations'] == {}
            assert LegacyMonitor().batch_snapshot(batch_id)['documents'][0]['page_rotations'] == {}
            expect_rejected(lambda: workspace.save_page_rotation(batch_id, 1, page, 2, 0), 'rotation changed')
            app.pause()

            fresh = LegacyWorkspace(batch_id)
            published = fresh.request('published')
            assert published['batch']['state'] == 'PAUSED' and published['documents'][0]['page_rotations'] == {key: 1}
            monitor = LegacyMonitor()
            snapshot = monitor.batch_snapshot(batch_id)
            snapshot['documents'][0]['ocr_locations'] = [
                {'image': path, 'frame': frame, 'width': 40, 'height': 60, 'value': '1234', 'box': (3, 7, 17, 26)},
            ]
            viewer_window = Toplevel(root)
            try:
                viewer = BatchExplorer(viewer_window, monitor, snapshot)
                viewer.ocr_candidates.current(0)
                viewer.pick_ocr_location()
                assert ImageTk.getimage(viewer.preview_image).convert('RGB').tobytes() == expected.tobytes()
                image_item, highlight_item = viewer.canvas.find_all()
                left, top = viewer.canvas.coords(image_item)
                assert viewer.canvas.coords(highlight_item) == [left + 34, top + 3, left + 53, top + 17]
            finally:
                viewer_window.destroy()

            root.destroy()
            root = Tk()
            app = ValidationApp(root, fresh, legacy=True)
            app.open_batch()
            root.update()
            app.show_document(1)
            app.show_scan_page(1)
            assert ImageTk.getimage(app.scan_preview).convert('RGB').tobytes() == expected.tobytes()
            app.rotation_menu.invoke(4)
            app.rotation_menu.invoke('Save page rotation')
            assert fresh.request('read')['documents'][0]['page_rotations'] == {}
            app.rotation_menu.invoke(1)
            app.rotation_menu.invoke('Save page rotation')
            assert fresh.request('read')['documents'][0]['page_rotations'] == {key: 1}

            moved = fresh.regroup_pages(batch_id, [['1:0'], ['2:0', '1:1']], '')
            assert [doc['page_rotations'] for doc in moved] == [{}, {key: 1}]
            for position, code in [(1, '1234'), (2, '5678')]:
                fresh.confirm(batch_id, position, code)
            fresh.finish(batch_id)
            destination = export_batch(fresh)
            assert fresh.request('published')['batch']['state'] == 'EXPORTED'
            assert export_batch(fresh) == destination
            doc1 = PdfReader(destination / 'document-0001.pdf')
            doc2 = PdfReader(destination / 'document-0002.pdf')
            assert (len(doc1.pages), len(doc2.pages)) == (1, 2)
            for pdf_page, image in zip([doc1.pages[0], *doc2.pages], [first, third, expected], strict=True):
                actual = pdf_page.images[0].image.convert('RGB')
                assert actual.size == image.size and actual.tobytes() == image.tobytes()
            assert (float(doc2.pages[1].mediabox.width), float(doc2.pages[1].mediabox.height)) == (18.0, 24.0)
            assert [sha256(image.read_bytes()).hexdigest() for image in images] == before
        finally:
            root.destroy()
        assert [sha256(path.read_bytes()).hexdigest() for path in ingested] == inputs
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} preserved frame rotation through pause and reopen, and exported the matching PDF pixels.')


if __name__ == '__main__':
    exercise()
