import tempfile
import unittest
from pathlib import Path

from datavalidation_app.ocr_import import read_reference_results
from datavalidation_app.store import WorkflowError


class ReferenceResultsTest(unittest.TestCase):
    def test_mapping_missing_and_ambiguous_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'results.txt'
            scans = [Path(name) for name in ('a.tif', 'b.tif', 'c.tiff', 'd.tif')]
            path.write_text('C.TIFF|1234 or 5678\na.tif|1234\nd.tif|１２３４\n', encoding='utf-8')
            self.assertEqual(read_reference_results(path, scans), [
                {'ocr_value': '1234', 'value': '1234', 'missing': False},
                {'ocr_value': '', 'value': '', 'missing': False},
                {'ocr_value': '1234 or 5678', 'value': '', 'missing': False},
                {'ocr_value': '１２３４', 'value': '', 'missing': False}])

    def test_explicit_missing_is_distinct_from_unread_ocr(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'results.txt'
            path.write_text('a.tif||missing\nb.tif|\n', encoding='utf-8')
            self.assertEqual(read_reference_results(path, [Path('a.tif'), Path('b.tif')]), [
                {'ocr_value': '', 'value': '', 'missing': True},
                {'ocr_value': '', 'value': '', 'missing': False}])

    def test_bad_mapping_is_rejected_before_import(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'results.txt'
            for contents in ('a.tif|1234\nA.TIF|5678', '../a.tif|1234', 'other.tif|1234',
                             'a.tif|1234|5678', 'a.tif|1234|missing', 'a.tif|' + 'x' * 256):
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding='utf-8')
                    with self.assertRaises(WorkflowError):
                        read_reference_results(path, [Path('a.tif')])


if __name__ == '__main__':
    unittest.main()
