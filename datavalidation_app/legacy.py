"""SQL Server and 32-bit Jet adapter for the marked local document fixture."""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from datavalidation_app.store import WorkflowError

BRIDGE = Path(__file__).resolve().parents[1] / 'scripts' / 'Invoke-LegacyBatch.ps1'
CUSTOM_STATUSES = ('To correct', 'In correction', 'Correction interrupted', 'Ready for export')


class CorrectionReasonRequired(WorkflowError):
    """The validated OCR correction needs an operator reason before saving."""


class LegacyWorkspace:
    def __init__(self, batch_id, *, process_name=None, process_id=None):
        self.batch_id = batch_id
        self.process_name = process_name
        self.process_id = process_id
        self.snapshot = None

    @classmethod
    def create(cls, *, scripted=False, hooks=False, picker=False, multi=False, fill=False, grouped=False,
               process_name=None, process_id=None, statuses=None):
        workspace = cls(10_000_000 + secrets.randbelow(90_000_000),
                        process_name=process_name, process_id=process_id)
        if statuses is not None:
            workspace.request('create-workflow', statuses=statuses)
        else:
            action = ('create-grouped' if grouped else 'create-fill' if fill else 'create-multi' if multi else 'create-picker' if picker else
                      'create-hooks' if hooks else 'create-scripted' if scripted else 'create')
            workspace.request(action)
        return workspace

    @classmethod
    def import_tiff_folder(cls, folder, *, ocr_results=None, ocr_results_format='reference', windows_ocr=False):
        if windows_ocr and ocr_results is not None:
            raise WorkflowError('Choose Windows OCR or an existing OCR results file.')
        try:
            from PIL import Image
        except ImportError as error:
            raise WorkflowError('TIFF folder import requires Pillow.') from error
        path = Path(folder)
        try:
            scans = sorted((file for file in path.iterdir() if file.is_file()
                            and file.suffix.lower() in ('.tif', '.tiff')),
                           key=lambda file: (file.name.casefold(), file.name))
        except OSError as error:
            raise WorkflowError('Choose a readable folder containing TIFF files.') from error
        if not scans:
            raise WorkflowError('The selected folder contains no TIFF files.')
        for scan in scans:
            try:
                if scan.is_symlink() or scan.is_junction():
                    raise OSError('Linked scan')
                with Image.open(scan) as image:
                    if image.format != 'TIFF':
                        raise OSError('Unexpected image format')
                    for frame in range(image.n_frames):
                        image.seek(frame)
                        image.load()
            except (OSError, EOFError, ValueError, Image.DecompressionBombError) as error:
                raise WorkflowError(f'Cannot import {scan.name} as a readable TIFF.') from error
        from datavalidation_app.ocr_import import read_reference_results, recognize_references
        workspace = cls(10_000_000 + secrets.randbelow(90_000_000))
        with ExitStack() as stack:
            references = None
            if windows_ocr:
                staged = Path(stack.enter_context(TemporaryDirectory(prefix='optimo-ocr-')))
                try:
                    scans = [Path(shutil.copyfile(scan, staged / f'{index}.tif'))
                             for index, scan in enumerate(scans)]
                except OSError as error:
                    raise WorkflowError('Could not copy TIFFs for Windows OCR.') from error
                references = recognize_references(scans)
            elif ocr_results is not None:
                references = read_reference_results(ocr_results, scans, result_format=ocr_results_format)
            workspace.request('import-tiff-folder', scan_paths=[str(scan.resolve()) for scan in scans],
                              references=references)
        return workspace

    def request(self, action, **arguments):
        powershell = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
        try:
            completed = subprocess.run(
                [str(powershell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy',
                 'RemoteSigned', '-File', str(BRIDGE)],
                input=json.dumps(dict(action=action, id=self.batch_id, process_name=self.process_name,
                                      process_id=self.process_id, **arguments)),
                encoding='utf-8', capture_output=True, check=True, timeout=35,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            payload = json.loads(completed.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise WorkflowError('The 32-bit legacy fixture bridge could not complete the request.') from error
        if 'error' in payload:
            raise WorkflowError(payload['error'])
        result = payload['result']
        if action in ('read', 'published') and result.get('ocr_rerun'):
            from datavalidation_app.ocr_import import apply_rerun_results
            try:
                apply_rerun_results(result['documents'], result['scan_paths'], json.loads(result['ocr_rerun']))
            except (KeyError, TypeError, ValueError) as error:
                raise WorkflowError('The saved Windows OCR rerun data could not be read.') from error
        return result

    def rerun_windows_ocr(self):
        from datavalidation_app.ocr_import import recognize_pages, reference_with_locations
        scan_paths = self.request('read')['scan_paths']
        with TemporaryDirectory(prefix='optimo-ocr-rerun-') as directory:
            copies = [Path(directory) / f'{scan_id}.tif' for scan_id in scan_paths]
            try:
                for source, copy in zip(scan_paths.values(), copies, strict=True):
                    shutil.copyfile(source, copy)
                hashes = {}
                for scan_id, copy in zip(scan_paths, copies, strict=True):
                    with copy.open('rb') as stream:
                        hashes[scan_id] = hashlib.file_digest(stream, 'sha256').hexdigest()
            except OSError as error:
                raise WorkflowError('Could not copy the batch scans for Windows OCR.') from error
            recognized = recognize_pages(copies)
        if any(not pages for pages in recognized):
            raise WorkflowError('Windows OCR could not read every TIFF in the batch.')
        try:
            scans = {
                scan_id: {'sha256': hashes[scan_id],
                          'frames': {str(page['frame']): reference_with_locations([page]) for page in pages}}
                for scan_id, pages in zip(scan_paths, recognized, strict=True)
            }
        except (KeyError, TypeError, ValueError) as error:
            raise WorkflowError('Windows OCR returned unreadable page locations.') from error
        self.request('record-ocr-rerun', scans=scans)

    def batches(self):
        self.snapshot = self.request('read')
        return [self.snapshot['batch']]

    def require_batch(self, batch_id):
        if batch_id != self.batch_id:
            raise WorkflowError('This workspace only supports its selected isolated batch.')

    def documents(self, batch_id):
        self.require_batch(batch_id)
        return (self.snapshot or self.request('read'))['documents']

    def select_document(self, batch_id, position):
        if position not in {document['position'] for document in self.documents(batch_id)}:
            raise WorkflowError('This document does not exist in the batch.')

    def open_batch(self, batch_id):
        self.require_batch(batch_id)
        self.request('open')

    def reopen_batch(self, batch_id):
        self.require_batch(batch_id)
        self.request('reopen')

    def reorder_pages(self, batch_id, position, order, previous_order):
        self.require_batch(batch_id)
        return self.request('reorder-pages', position=position, order=order, previous_order=previous_order)['page_order']

    def regroup_pages(self, batch_id, groups, previous_groups):
        self.require_batch(batch_id)
        self.request('regroup-pages', groups=groups, previous_groups=previous_groups)
        self.snapshot = self.request('read')
        return self.snapshot['documents']

    def split_document(self, batch_id, position, page, groups, previous_groups):
        self.require_batch(batch_id)
        result = self.request('split-document', position=position, split_at=page, groups=groups,
                              previous_groups=previous_groups)
        self.snapshot = self.request('read')
        return next(doc['position'] for doc in self.snapshot['documents'] if doc['document'] == result['document'])

    def confirm(self, batch_id, position, value, *, selection=None, selection_box=None, field_id=None,
                correction_reason=None):
        from datavalidation_app.ocr_import import reference_differs_from_ocr
        record = next((doc for doc in self.documents(batch_id) if doc['position'] == position), None)
        reference_check = None
        if record:
            reference = record['fields'][0]
            if field_id in (None, reference['id']) and reference['status'] == 0:
                reference_check = {'value': reference['value'], 'mismatch': reference_differs_from_ocr(record)}
        result = self.request('confirm', position=position, value=value, selection=selection,
                              selection_box=selection_box, field_id=field_id, reference_check=reference_check,
                              correction_reason=correction_reason)
        if 'choices' in result:
            return result['choices']
        if result.get('reason_required'):
            raise CorrectionReasonRequired('Enter a reason for the OCR correction.')
        message = result['field_message']
        if 'error' in result:
            raise WorkflowError(result['error'], field_message=message)
        self.snapshot = None
        return message

    def pause(self, batch_id):
        self.require_batch(batch_id)
        self.request('pause')

    def finish(self, batch_id):
        self.require_batch(batch_id)
        self.request('finish')
