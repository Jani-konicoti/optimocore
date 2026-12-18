"""Verify frame endpoints with multiple multi-frame TIFFs in one fixture document."""

from pathlib import Path
from tkinter import Tk

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_toolbar import check_toolbar_layout
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing grouped multi-frame TIFF navigation on {batch_id}.', flush=True)
    document = workspace.request('published')['documents'][0]
    paths = [Path(path) for path in document['images']]
    assert len(paths) == 2
    for path, shades in zip(paths, ((30, 60, 90), (120, 150, 180)), strict=True):
        frames = [Image.new('RGB', (400, 320), (shade, 0, 0)) for shade in shades]
        frames[0].save(path, save_all=True, append_images=frames[1:])

    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_batch()
        root.update()
        check_toolbar_layout(app)
        baseline = fingerprint([batch_id], ROOT / '.local/documents/1001')
        app.value.set('2468')

        def check_frame(image, frame, shade):
            assert app.position == 1 and app.value.get() == '2468'
            path, index = app.scan_pages[app.page_index]
            assert (Path(path), index) == (paths[image - 1], frame - 1)
            assert app.scan.getpixel((0, 0)) == (shade, 0, 0)
            assert app.thumbnail_selection.get() == f'1:{app.page_index}'
            assert f'Image {image}/3  ·  Page {frame}/3' in app.scan_status.cget('text')

        check_frame(1, 1, 30)
        app.last_tiff_frame.invoke()
        check_frame(1, 3, 90)
        assert app.last_tiff_frame.instate(('disabled',))
        app.next_scan_page.invoke()
        check_frame(2, 1, 120)
        assert app.first_tiff_frame.instate(('disabled',))
        app.preview.focus_force()
        root.update()
        app.preview.event_generate('<F8>')
        check_frame(2, 3, 180)
        app.preview.event_generate('<F5>')
        check_frame(2, 1, 120)
        assert fingerprint([batch_id], ROOT / '.local/documents/1001') == baseline
        app.pause_button.invoke()
    finally:
        root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: frame buttons and viewer keys stayed in their TIFF on {batch_id}.')


if __name__ == '__main__':
    exercise()
