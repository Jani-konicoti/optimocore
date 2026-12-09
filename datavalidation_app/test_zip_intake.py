import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from datavalidation_app.zip_intake import InvalidArchive, extract_tiffs


class ZipIntakeTest(unittest.TestCase):
    def test_extracts_ordered_tiffs_using_generated_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / 'input.zip'
            with ZipFile(path, 'w') as archive:
                archive.writestr('scan/Z.TIFF', b'last')
                archive.writestr('scan/a.tif', b'first')
                archive.writestr('notes.txt', b'metadata')
            extracted = extract_tiffs(path, folder)
            self.assertEqual([scan.name for scan in extracted], ['00001.tif', '00002.tif'])
            self.assertEqual([scan.read_bytes() for scan in extracted], [b'first', b'last'])

    def test_duplicate_tiff_members_and_corrupt_archives_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / 'input.zip'
            with ZipFile(path, 'w') as archive:
                archive.writestr('page.tif', b'')
                archive.writestr('PAGE.TIF', b'')
            with self.assertRaisesRegex(InvalidArchive, 'duplicate TIFF'):
                extract_tiffs(path, folder)
            path.write_bytes(b'incomplete')
            with self.assertRaises(InvalidArchive):
                extract_tiffs(path, folder)
            self.assertEqual(list(folder.iterdir()), [path])
