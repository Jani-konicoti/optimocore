"""Shared saved scan/frame mapping for review and read-only inspection."""

from datavalidation_app.pdf_export import order_pages

try:
    from PIL import Image
except ImportError:
    Image = None


def document_scan_pages(record, *, paths=None):
    if record.get('pages'):
        return [(page['image'], page['frame']) for page in record['pages']]
    paths = paths if paths is not None else record.get('images') or (record.get('image'),)
    pages = []
    for path in paths:
        if not path:
            continue
        count = 1
        if Image is not None:
            try:
                with Image.open(path) as image:
                    count = max(1, getattr(image, 'n_frames', 1))
            except (OSError, EOFError, ValueError):
                # Keep a selectable page so the view can explain an unavailable scan.
                pass
        pages.extend((path, frame) for frame in range(count))
    return order_pages(pages, record.get('page_order'))


def rotated_box(box, size, turns):
    """Map original TIFF pixel edges through clockwise quarter turns."""
    left, top, right, bottom = box
    width, height = size
    if turns == 1:
        return height - bottom, left, height - top, right
    if turns == 2:
        return width - right, height - bottom, width - left, height - top
    if turns == 3:
        return top, width - right, bottom, width - left
    return box
