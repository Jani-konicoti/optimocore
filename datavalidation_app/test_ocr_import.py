import tempfile
import unittest
from pathlib import Path

from datavalidation_app.ocr_import import apply_rerun_results, read_reference_results, reference_candidates
from datavalidation_app.store import WorkflowError


class ReferenceResultsTest(unittest.TestCase):
    def test_rerun_results_follow_grouped_pages_and_keep_saved_references(self):
        scans = {
            '1': {'frames': {'0': {'ocr_value': '1234', 'locations': [{'value': '1234', 'frame': 0}]},
                             '1': {'ocr_value': '5678', 'locations': [{'value': '5678', 'frame': 1}]}}},
            '2': {'frames': {'0': {'ocr_value': '4321', 'locations': [{'value': '4321', 'frame': 0}]}}},
        }
        documents = [
            {'value': '0001', 'status': 0, 'pages': [{'image': 'one.tif', 'frame': 0}]},
            {'value': '0002', 'status': 0, 'pages': [{'image': 'two.tif', 'frame': 0},
                                                   {'image': 'one.tif', 'frame': 1}]},
        ]
        apply_rerun_results(documents, {'1': 'one.tif', '2': 'two.tif'}, scans)
        self.assertEqual([(doc['value'], doc['status'], doc['ocr_outcome'], doc['ocr_text']) for doc in documents],
                         [('0001', 0, 'Detected', '1234'), ('0002', 0, 'Ambiguous', '4321|5678')])
        self.assertEqual([(hit['image'], hit['frame']) for hit in documents[1]['ocr_locations']],
                         [('two.tif', 0), ('one.tif', 1)])

    def test_candidates_keep_distinct_standalone_numbers_in_order(self):
        self.assertEqual(reference_candidates('5679 or 5678|5679 01234 A1234 １２３４'), ['5679', '5678'])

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

    def test_standard_rows_preserve_unquoted_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'batch.ocr'
            scans = [Path('a.tif'), Path('b.tif')]
            path.write_text('B.TIF|demo|1234|5678\na.tif||1234\n', encoding='utf-8-sig')
            self.assertEqual(read_reference_results(path, scans, result_format='standard'), [
                {'ocr_value': '1234', 'value': '1234', 'missing': False}, {'ocr_value': '1234|5678', 'value': '', 'missing': False}])
            path.write_text('\na.tif|1234\n', encoding='utf-8')
            with self.assertRaisesRegex(WorkflowError, 'row 2'):
                read_reference_results(path, scans, result_format='standard')


if __name__ == '__main__':
    unittest.main()
