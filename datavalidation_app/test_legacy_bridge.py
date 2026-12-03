import io
import json
import queue
import unittest
from unittest.mock import Mock

from datavalidation_app.legacy_bridge import LegacyBridge
from datavalidation_app.store import WorkflowError


class WorkerFailureTest(unittest.TestCase):
    def worker(self):
        worker = LegacyBridge()
        worker.process = Mock()
        worker.process.poll.return_value = None
        worker.process.stdin = io.StringIO()
        worker.responses = Mock()
        worker.start = Mock()
        worker.close = Mock()
        return worker

    def test_timeout_after_write_does_not_replay_mutation(self):
        worker = self.worker()
        worker.responses.get.side_effect = queue.Empty
        with self.assertRaisesRegex(WorkflowError, 'Refresh the batch before retrying'):
            worker.request({'action': 'finish', 'id': 12345678})
        sent = worker.process.stdin.getvalue().splitlines()
        self.assertEqual([json.loads(line)['action'] for line in sent], ['finish'])
        worker.start.assert_not_called()
        worker.close.assert_called_once()

    def test_operation_error_does_not_poison_next_response(self):
        worker = self.worker()
        worker.responses.get.side_effect = [json.dumps({'error': 'Reference missing'}),
                                            json.dumps({'result': {'state': 'PAUSED'}})]
        with self.assertRaisesRegex(WorkflowError, 'Reference missing'):
            worker.request({'action': 'confirm'})
        self.assertEqual(worker.request({'action': 'read'}), {'state': 'PAUSED'})
        worker.start.assert_not_called()
        worker.close.assert_not_called()


if __name__ == '__main__':
    unittest.main()
