"""Verify published per-frame annotation previews on a disposable SQL/Jet batch."""

from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from PIL import Image, ImageTk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source


def preview_box(viewer, expected):
    image = ImageTk.getimage(viewer.preview_image).convert('RGB')
    mask = image.getchannel('B').point(lambda value: 255 if value < 128 else 0)
    actual = mask.getbbox()
    if expected is None:
        assert actual is None, actual
    else:
        assert actual is not None, 'The published rectangle was not rendered.'
        pixel_edges = [fraction * dimension for fraction, dimension in zip(expected, image.size * 2, strict=True)]
        assert all(abs(a - b) <= 2 for a, b in zip(actual, pixel_edges, strict=True)), (actual, pixel_edges)
    return image.width, image.height


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor annotation previews on {batch_id}.', flush=True)
    scan = Path(workspace.request('published')['documents'][0]['images'][0])
    with Image.new('RGB', (200, 300), 'white') as blank:
        blank.save(scan, save_all=True, append_images=[blank])
    first, second = (str(scan), 0), (str(scan), 1)
    key = f'{scan.name}:1'
    published_note = 'Published note for the second frame'
    published_box = [20, 60, 100, 120]
    monitor = LegacyMonitor()

    workspace.open_batch(batch_id)
    try:
        workspace.save_sticky_note(batch_id, 1, second, published_note, '')
        workspace.save_highlight(batch_id, 1, second, published_box, None)
        workspace.save_page_rotation(batch_id, 1, second, 1, 0)
        unpublished = monitor.batch_snapshot(batch_id)['documents'][0]
        assert unpublished['scan_notes'] == {} and unpublished['scan_highlights'] == {}
    finally:
        workspace.pause(batch_id)

    workspace.open_batch(batch_id)
    try:
        workspace.save_sticky_note(batch_id, 1, first, 'Unpublished note for the first frame', '')
        workspace.save_highlight(batch_id, 1, first, [40, 20, 100, 80], None)
        workspace.delete_sticky_note(batch_id, 1, second, published_note)
        workspace.save_highlight(batch_id, 1, second, None, published_box)
        working = workspace.request('read')['documents'][0]
        assert key not in working['scan_notes'] and key not in working['scan_highlights']
        assert working['scan_notes'][f'{scan.name}:0'] == 'Unpublished note for the first frame'
        assert working['scan_highlights'][f'{scan.name}:0'] == [40, 20, 100, 80]

        inputs = ROOT / '.local/documents/1001'
        baseline = fingerprint([batch_id], inputs)
        root = Tk()
        try:
            root.withdraw()
            panel = MonitorPanel(root, monitor)
            panel.batch_search.insert(0, str(batch_id))
            panel.refresh()
            panel.table.selection_set(str(batch_id))
            panel.update_selection()
            panel.explore_button.invoke()
            panel.explorer_window.geometry('900x620')
            root.update()
            viewer = panel.table_explorer
            assert viewer.snapshot['batch']['locked']
            assert viewer.records[1]['scan_notes'] == {key: published_note}
            assert viewer.records[1]['scan_highlights'] == {key: published_box}
            assert viewer.current_page == first
            assert viewer.note_button.instate(('disabled',))
            preview_box(viewer, None)

            viewer.next.invoke()
            root.update()
            assert viewer.current_page == second
            with patch('datavalidation_app.monitor_explorer.messagebox.showinfo') as message:
                viewer.note_button.invoke()
                message.assert_called_once_with('Published sticky note', published_note, parent=viewer)
            # The published rotation is 90 degrees clockwise. The same box must
            # track the content when fitted, zoomed, or rotated again locally.
            fitted = preview_box(viewer, (0.6, 0.1, 0.8, 0.5))
            viewer.zoom_in.invoke()
            viewer.zoom_in.invoke()
            zoomed = preview_box(viewer, (0.6, 0.1, 0.8, 0.5))
            assert zoomed[0] > fitted[0] and zoomed[1] > fitted[1]
            viewer.rotate.invoke()
            preview_box(viewer, (0.5, 0.6, 0.9, 0.8))
            assert viewer.sticky_note == published_note
            viewer.previous.invoke()
            root.update()
            assert viewer.current_page == first and viewer.note_button.instate(('disabled',))
            preview_box(viewer, None)
            viewer.refresh_button.invoke()
            viewer.select_page(1, 1)
            root.update()
            assert viewer.sticky_note == published_note
            preview_box(viewer, (0.6, 0.1, 0.8, 0.5))
        finally:
            root.destroy()
        assert fingerprint([batch_id], inputs) == baseline, 'Monitor altered the fixture.'
    finally:
        workspace.pause(batch_id)
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} showed only published annotations on the correct frame through zoom and rotation.')


if __name__ == '__main__':
    exercise()
