"""Compare published scan grouping with stored Monitor counts without writing data."""

from pathlib import Path

from datavalidation_app.scan_pages import document_scan_pages
from datavalidation_app.store import WorkflowError


def published_counts(snapshot):
    """Count active documents, physical pages and distinct scan files."""
    try:
        from PIL import Image
    except ImportError as error:
        raise WorkflowError('Pillow is required to compare published scans.') from error
    documents = [doc for doc in snapshot['documents'] if not doc.get('deleted')]
    files = {}
    seen = set()
    for doc in documents:
        pages = document_scan_pages(doc)
        if not pages:
            raise WorkflowError('A published document has no scans. Counts are unavailable.')
        for path, frame in pages:
            if path not in files:
                try:
                    with Image.open(Path(path)) as image:
                        files[path] = max(1, getattr(image, 'n_frames', 1))
                except (OSError, EOFError, ValueError) as error:
                    raise WorkflowError('A published scan cannot be read. Counts are unavailable.') from error
            if not 0 <= frame < files[path] or (path, frame) in seen:
                raise WorkflowError('The published page grouping is invalid. Counts are unavailable.')
            seen.add((path, frame))
    return {'documents': len(documents), 'pages': len(seen), 'images': len(files)}


def count_comparison(snapshot):
    calculated = published_counts(snapshot)
    stored = {key: snapshot['batch']['declared_' + key] for key in calculated}
    return stored, calculated
