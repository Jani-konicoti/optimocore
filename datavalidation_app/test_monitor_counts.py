"""Published count comparison uses physical TIFF frames and never writes files."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from datavalidation_app.monitor_counts import count_comparison, published_counts
from datavalidation_app.store import WorkflowError


class PublishedCountsTest(unittest.TestCase):
    def test_split_frames_count_one_scan_and_ignore_deleted_documents(self):
        with TemporaryDirectory() as directory:
            path = str(Path(directory) / 'scan.tif')
            with Image.new('RGB', (8, 9), 'red') as first, Image.new('RGB', (8, 9), 'blue') as second:
                first.save(path, save_all=True, append_images=[second])
            before = Path(path).read_bytes()
            snapshot = {
                'batch': {'declared_documents': 1, 'declared_pages': 2, 'declared_images': 1},
                'documents': [
                    {'pages': [{'image': path, 'frame': 0}]},
                    {'pages': [{'image': path, 'frame': 1}]},
                    {'deleted': True, 'images': ['missing.tif']},
                ],
            }
            stored, calculated = count_comparison(snapshot)
            self.assertEqual(stored, {'documents': 1, 'pages': 2, 'images': 1})
            self.assertEqual(calculated, {'documents': 2, 'pages': 2, 'images': 1})
            self.assertEqual(Path(path).read_bytes(), before)

    def test_missing_or_duplicate_frames_do_not_produce_counts(self):
        with self.assertRaises(WorkflowError):
            published_counts({'documents': [{'images': ['missing.tif']}]})
        with TemporaryDirectory() as directory:
            path = str(Path(directory) / 'scan.tif')
            with Image.new('RGB', (8, 9), 'red') as image:
                image.save(path)
            for frames in ((0, 0), (1,)):
                with self.subTest(frames=frames), self.assertRaises(WorkflowError):
                    published_counts({'documents': [{'pages': [{'image': path, 'frame': f} for f in frames]}]})


if __name__ == '__main__':
    unittest.main()
