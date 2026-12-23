import tempfile
import unittest
from pathlib import Path

from datavalidation_app.barcode_import import read_barcode_groups, read_document_ids
from datavalidation_app.store import WorkflowError


class BarcodeImportTest(unittest.TestCase):
    def test_nonempty_changes_start_new_documents_at_the_current_page(self):
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory) / 'barcodes.txt'
            values = ('', 'A', 'A|extra', '', 'A', 'B', 'B')
            scans = [Path(f'{index:02}.tif') for index in range(len(values))]
            results.write_text(''.join(f'{scan.name}|{value}\n' for scan, value in zip(scans, values)),
                               encoding='utf-8-sig')
            self.assertEqual(read_document_ids(results, scans), [1, 2, 2, 2, 3, 4, 4])

    def test_incomplete_or_out_of_order_results_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory) / 'barcodes.txt'
            scans = [Path('a.tif'), Path('b.tif')]
            for contents in ('a.tif|A', 'b.tif|B\na.tif|A', 'a.tif|A\na.tif|A', 'a.tif|A\nb.tif'):
                with self.subTest(contents=contents):
                    results.write_text(contents, encoding='utf-8')
                    with self.assertRaises(WorkflowError):
                        read_document_ids(results, scans)

    def test_configured_job_keeps_conflicting_reads_separate(self):
        short, long = '000000123456', '00123456789012345679'
        values = ('', f'{short}|{short}', f'{short}|{long}', long)
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory) / 'barcodes.txt'
            scans = [Path(f'{index:02}.tif') for index in range(len(values))]
            results.write_text(''.join(f'{scan.name}|{value}\n' for scan, value in zip(scans, values)),
                               encoding='utf-8')
            self.assertEqual(read_barcode_groups(results, scans), ([1, 2, 3, 4], ['', short, f'{short}|{long}', long]))
