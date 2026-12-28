import copy
import csv
import tempfile
import unittest
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from PIL import Image

from datavalidation_app.monitor_statistics import STATISTICS_COLUMNS, StatisticsWindow, complete_statistics
from datavalidation_app.store import WorkflowError


class PublishedStatisticsTest(unittest.TestCase):
    def test_split_frames_count_one_file_and_two_frames_without_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'shared.tif'
            with Image.new('RGB', (20, 30), 'red') as a, Image.new('RGB', (20, 30), 'blue') as b:
                a.save(path, save_all=True, append_images=[b])
            entry = {'id': '12345678', 'documents': 2, 'fields': 4, 'snapshot': {'documents': [
                {'images': [str(path)], 'pages': [{'image': str(path), 'frame': 1}]},
                {'images': [str(path)], 'deleted': True, 'pages': [{'image': str(path), 'frame': 0}]},
            ]}}
            before = copy.deepcopy(entry), path.read_bytes()
            result, = complete_statistics([entry])
            self.assertEqual((result['files'], result['frames'], result['documents']), (1, 2, 2))
            self.assertNotIn('snapshot', result)
            self.assertEqual((entry, path.read_bytes()), before)

    def test_invalid_missing_and_out_of_range_scans_fail_instead_of_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scan.tif'
            entry = {'id': '12345678', 'snapshot': {'documents': [{'images': [str(path)]}]}}
            with self.assertRaisesRegex(WorkflowError, 'Cannot count'):
                complete_statistics([entry])
            path.write_text('invalid TIFF', encoding='utf-8')
            with self.assertRaisesRegex(WorkflowError, 'Cannot count'):
                complete_statistics([entry])
            with Image.new('RGB', (20, 30)) as scan:
                scan.save(path)
            entry['snapshot']['documents'][0]['pages'] = [{'image': str(path), 'frame': 1}]
            with self.assertRaisesRegex(WorkflowError, 'unavailable TIFF frame'):
                complete_statistics([entry])
            with patch('datavalidation_app.monitor_statistics.Image', None):
                with self.assertRaisesRegex(WorkflowError, 'Pillow'):
                    complete_statistics([entry])

    def test_empty_published_batch_has_zero_scans(self):
        self.assertEqual(complete_statistics([{'id': '12345678', 'snapshot': {'documents': []}}]),
                         [{'id': '12345678', 'files': 0, 'frames': 0}])

    def test_csv_preserves_unicode_commas_quotes_and_newlines_in_the_loaded_snapshot(self):
        row = {key: 0 for key, _, _ in STATISTICS_COLUMNS}
        row.update(id='12345678', name='Ricevute, "Città"', customer='Štúdio\nMálaga', job='=literal')
        root = Tk()
        root.withdraw()
        try:
            window = StatisticsWindow(root, [row])
            row['name'] = 'A later value'
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'statistics.csv'
                with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
                    window.export_button.invoke()
                self.assertTrue(path.read_bytes().startswith(b'\xef\xbb\xbf'))
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    exported, = csv.DictReader(stream)
            self.assertEqual(exported['Batch ID'], '12345678')
            self.assertEqual(exported['Batch'], 'Ricevute, "Città"')
            self.assertEqual(exported['Customer'], 'Štúdio\nMálaga')
            self.assertEqual(exported['Job'], "'=literal")
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
