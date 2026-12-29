"""Shared saved scan/frame mapping for review and read-only inspection."""

from pathlib import Path

from datavalidation_app.store import WorkflowError

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = ImageChops = None


def order_pages(pages, order):
    if not order:
        return pages
    if sorted(order) != list(range(len(pages))):
        raise WorkflowError('The saved page order does not match the document scans.')
    return [pages[index] for index in order]


def rotation_key(path, frame):
    return f'{Path(path).name}:{frame}'


def rotate_image(image, turns):
    if not turns:
        return image
    transpose = (Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_90)
    return image.transpose(transpose[turns - 1])


def highlight_image(image, box):
    """Tint a box yellow while keeping dark scan content readable, as the original viewer does."""
    image = image.convert('RGB')
    area = image.crop(box)
    image.paste(ImageChops.multiply(area, Image.new('RGB', area.size, 'yellow')), box)
    return image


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
