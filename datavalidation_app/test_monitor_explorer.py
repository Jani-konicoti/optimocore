"""SQL-free contracts for the explorer and its shared page mapper."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.monitor_explorer import stored_status, stored_value
from datavalidation_app.scan_pages import document_scan_pages
from datavalidation_app.store import WorkflowError


class ExplorerTest(unittest.TestCase):
    def test_snapshot_uses_only_dedicated_read_request(self):
        with patch('datavalidation_app.legacy.LegacyWorkspace.request', return_value={'documents': []}) as request:
            monitor = LegacyMonitor()
            monitor.batch_snapshot('12345678')
            monitor.batch_snapshot('1001')
            self.assertEqual([call.args for call in request.call_args_list], [('monitor-batch',), ('monitor-batch',)])
            for value in ('../1001', '1001/../12345678', '0', '١٢٣٤٥٦٧٨', '123456789', "1' OR 1=1"):
                with self.subTest(value=value), self.assertRaises(WorkflowError):
                    monitor.batch_snapshot(value)
            self.assertEqual(request.call_count, 2)

    def test_tiff_frames_saved_order_and_explicit_split_mapping(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'scan.tif'
            Image.new('RGB', (8, 9), 'red').save(path, save_all=True, append_images=[Image.new('RGB', (8, 9), 'blue')])
            record = {'images': [str(path)], 'page_order': [1, 0]}
            self.assertEqual(document_scan_pages(record), [(str(path), 1), (str(path), 0)])
            record.update(pages=[{'image': str(path), 'frame': 1}], page_group=['1:1'])
            self.assertEqual(document_scan_pages(record), [(str(path), 1)])
            record.pop('pages')
            record['page_order'] = [0, 0]
            with self.assertRaises(WorkflowError):
                document_scan_pages(record)

    def test_missing_scan_remains_selectable_and_empty_document_stays_empty(self):
        self.assertEqual(document_scan_pages({'images': ['missing-scan.tif']}), [('missing-scan.tif', 0)])
        self.assertEqual(document_scan_pages({'images': []}), [])

    def test_stored_values_and_statuses_are_not_revalidated(self):
        self.assertEqual(stored_status(0), 'Confirmed (0)')
        self.assertEqual(stored_status(1), 'Pending (1)')
        self.assertEqual(stored_status(99), 'Deleted (99)')
        self.assertEqual(stored_status(42), 'Stored (42)')
        self.assertEqual(stored_status(None), 'NULL')
        self.assertEqual(stored_value('not a configured choice'), 'not a configured choice')
        self.assertEqual(stored_value(''), '(empty)')
        self.assertEqual(stored_value(None), 'NULL')


if __name__ == '__main__':
    unittest.main()
