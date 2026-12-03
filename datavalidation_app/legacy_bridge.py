"""One serialized 32-bit fixture worker per app; each request opens its own transaction."""

import atexit
import json
import os
import queue
import subprocess
import threading
from pathlib import Path

from datavalidation_app.store import WorkflowError

BRIDGE = Path(__file__).resolve().parents[1] / 'scripts/Invoke-LegacyBatch.ps1'


class LegacyBridge:
    def __init__(self):
        self.process = None
        self.responses = None
        self.lock = threading.Lock()

    def start(self):
        powershell = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
        self.responses = queue.Queue()
        self.process = subprocess.Popen(
            [str(powershell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
             'RemoteSigned', '-File', str(BRIDGE), '-Serve'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', bufsize=1, creationflags=subprocess.CREATE_NO_WINDOW)
        process, responses = self.process, self.responses

        def read_responses():
            try:
                for line in process.stdout:
                    responses.put(line)
            except (OSError, UnicodeError, ValueError):
                pass
            finally:
                responses.put(None)

        threading.Thread(target=read_responses, name='Optimo fixture responses', daemon=True).start()

    def close(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            process.stdin.close()
            process.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        finally:
            process.stdout.close()

    def request(self, payload):
        with self.lock:
            try:
                if self.process is None or self.process.poll() is not None:
                    self.close()
                    self.start()
                self.process.stdin.write(json.dumps(payload, ensure_ascii=True) + '\n')
                self.process.stdin.flush()
                line = self.responses.get(timeout=35)
                if line is None:
                    raise OSError('Fixture worker stopped')
                response = json.loads(line)
                if not isinstance(response, dict) or not ('result' in response or 'error' in response):
                    raise ValueError('Invalid fixture response')
            except (OSError, ValueError, subprocess.SubprocessError, queue.Empty) as error:
                self.close()
                # A write may have committed before a connection failed. Never replay it automatically.
                raise WorkflowError('The fixture request was interrupted. Refresh the batch before retrying the action.') from error
            if 'error' in response:
                raise WorkflowError(response['error'])
            return response['result']


bridge = LegacyBridge()
atexit.register(bridge.close)
