"""Verify independent scan and TIFF navigation and zoom on a grouped fixture."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.review_preferences import load_preferences
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_toolbar import check_toolbar_layout
from datavalidation_app.test_review_workspace import check_view_round_trip, invoke
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing grouped multi-frame TIFF navigation on {batch_id}.', flush=True)
    published = workspace.request('published')
    document = published['documents'][0]
    paths = [Path(path) for path in document['images']]
    assert len(paths) == 2
    for path, shades in zip(paths, ((30, 60, 90), (120, 150, 180)), strict=True):
        frames = [Image.new('RGB', (960, 760), (shade, 0, 0)) for shade in shades]
        frames[0].save(path, save_all=True, append_images=frames[1:])

    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_batch()
        root.update()
        check_toolbar_layout(app)
        job, name = (published['batch'][key] for key in ('job', 'name'))
        assert job != name and app.batch_header.cget('text') == f'Job {job}  ·  Batch {name}'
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
        assert app.previous_scan.instate(('disabled',))
        assert app.previous_scan_page.instate(('disabled',))
        with TemporaryDirectory() as directory, patch(
            'datavalidation_app.review_preferences.PREFERENCES_PATH', Path(directory) / 'preferences.json'
        ):
            app.view_menu.invoke('Fit width')
            width = app.scan_preview.width()
            assert width == app.preview.winfo_width() - 32
            assert load_preferences().image_fit == 'Fit width'
            app.view_menu.invoke('Zoom in')
            assert app.scan_preview.width() > width
            assert app.fit_selector.get() == 'Manual zoom'
            assert app.preview.xview()[1] - app.preview.xview()[0] < 1
            assert f'Zoom {app.rendered_zoom:.0%}' in app.scan_status.cget('text')
            app.view_menu.invoke('Zoom out')
            assert app.scan_preview.width() == width
            app.zoom_out.invoke()
            assert app.scan_preview.width() < width
            assert load_preferences().image_fit == 'Fit width'
            app.fit_width.invoke()
            assert app.scan_preview.width() == width
            assert app.fit_selector.get() == 'Fit width'
            app.view_menu.invoke('Fit height')
            assert app.scan_preview.height() == app.preview.winfo_height() - 24
            assert load_preferences().image_fit == 'Fit height'
        check_frame(1, 1, 30)
        app.next_scan_page.invoke()
        check_frame(1, 2, 60)
        app.previous_scan_page.invoke()
        check_frame(1, 1, 30)
        app.last_tiff_frame.invoke()
        check_frame(1, 3, 90)
        check_view_round_trip(app)
        check_frame(1, 3, 90)
        assert app.last_tiff_frame.instate(('disabled',))
        app.next_scan_page.invoke()
        check_frame(1, 3, 90)
        app.next_scan.invoke()
        check_frame(2, 1, 120)
        assert app.first_tiff_frame.instate(('disabled',))
        app.preview.focus_force()
        root.update()
        app.preview.event_generate('<F8>')
        check_frame(2, 3, 180)
        app.preview.event_generate('<F5>')
        check_frame(2, 1, 120)
        app.next_scan.invoke()
        assert app.position == 2 and 'Image 3/3' in app.scan_status.cget('text')
        assert app.next_scan.instate(('disabled',))
        app.value.set('1357')
        app.previous_scan.invoke()
        check_frame(2, 1, 120)
        app.next_scan.invoke()
        assert app.position == 2 and app.value.get() == '1357'
        app.previous_scan.invoke()
        app.previous_scan.invoke()
        check_frame(1, 1, 30)
        assert fingerprint([batch_id], ROOT / '.local/documents/1001') == baseline
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        invoke(app, 'Pause batch')
        assert not app.active and app.note.winfo_viewable()
    finally:
        root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: scan navigation, TIFF scope, zoom, drafts and browsing invariance on {batch_id}.')


if __name__ == '__main__':
    exercise()
