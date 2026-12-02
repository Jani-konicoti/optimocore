import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


if __name__ == '__main__':
    unittest.main()
