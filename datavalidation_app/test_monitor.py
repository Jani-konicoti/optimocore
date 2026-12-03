import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.store import WorkflowError


class ExportLogTest(unittest.TestCase):
    def test_missing_log_and_matching_batch(self):
        with tempfile.TemporaryDirectory() as directory, patch('datavalidation_app.monitor.OUTPUT_ROOT', Path(directory)):
            monitor = LegacyMonitor()
            with self.assertRaisesRegex(WorkflowError, 'No export log exists for batch 12345678'):
                monitor.export_log('12345678')
            destination = Path(directory) / '12345678'
            destination.mkdir()
            log = destination / 'export-log.json'
            log.write_text(json.dumps({'batch_id': 98765432, 'documents': []}), encoding='utf-8')
            with self.assertRaisesRegex(WorkflowError, 'does not match'):
                monitor.export_log('12345678')
            contents = json.dumps({'batch_id': 12345678, 'documents': [{'document': 1, 'pdf': 'document-0001.pdf'}]})
            log.write_text(contents, encoding='utf-8')
            self.assertEqual(monitor.export_log('12345678'), contents)
            log.write_text('{bad json', encoding='utf-8')
            with self.assertRaisesRegex(WorkflowError, 'Could not read'):
                monitor.export_log('12345678')

    def test_batch_id_cannot_choose_another_path(self):
        monitor = LegacyMonitor()
        for value in ('../1001', '0', '-1', '１２３４', '1/../../private', '1' * 20):
            with self.subTest(value=value), self.assertRaises(WorkflowError):
                monitor.export_log(value)

    def test_open_pdf_uses_fixed_local_batch_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / '12345678'
            destination.mkdir()
            pdf = destination / 'document-0002.pdf'
            pdf.touch()
            monitor = LegacyMonitor()
            with patch('datavalidation_app.monitor.OUTPUT_ROOT', root), patch(
                    'datavalidation_app.monitor.os.startfile', create=True) as open_file:
                for filename in ('../document-0002.pdf', 'folder\\document-0002.pdf',
                                 'document-0002.pdf:stream', 'document-0002.pdf.exe'):
                    with self.subTest(filename=filename), self.assertRaisesRegex(WorkflowError, 'valid exported PDF'):
                        monitor.open_export_pdf('12345678', filename)
                with self.assertRaisesRegex(WorkflowError, 'missing'):
                    monitor.open_export_pdf('12345678', 'document-0001.pdf')
                with patch.object(Path, 'is_junction', return_value=True):
                    with self.assertRaisesRegex(WorkflowError, 'cannot be links'):
                        monitor.open_export_pdf('12345678', pdf.name)
                open_file.assert_not_called()
                monitor.open_export_pdf('12345678', pdf.name)
                open_file.assert_called_once_with(pdf, 'open')
                open_file.side_effect = OSError('no file association')
                with self.assertRaisesRegex(WorkflowError, 'your PDF app'):
                    monitor.open_export_pdf('12345678', pdf.name)
                no_association = OSError('no file association')
                no_association.winerror = 1155
                open_file.reset_mock(side_effect=True)
                open_file.side_effect = [no_association, FileNotFoundError(), None]
                chrome = str(root / 'chrome.exe')
                edge = str(root / 'msedge.exe')
                with patch('winreg.QueryValue', side_effect=(chrome, edge)):
                    monitor.open_export_pdf('12345678', pdf.name)
                self.assertEqual(open_file.call_args_list, [
                    call(pdf, 'open'), call(chrome, 'open', pdf.as_uri()), call(edge, 'open', pdf.as_uri()),
                ])


if __name__ == '__main__':
    unittest.main()
