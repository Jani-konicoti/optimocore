"""SQL Server and 32-bit Jet adapter for the marked local document fixture."""

import hashlib
import json
import secrets
import shutil
from contextlib import ExitStack
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from datavalidation_app.barcode_import import read_barcode_groups, read_document_ids, recognize_barcode_groups
from datavalidation_app.legacy_bridge import bridge
from datavalidation_app.scan_pages import rotation_key
from datavalidation_app.store import WorkflowError

CUSTOM_STATUSES = ('To correct', 'In correction', 'Correction interrupted', 'Ready for export')


class CorrectionReasonRequired(WorkflowError):
    """The validated OCR correction needs an operator reason before saving."""


class AssignedReviewerRequired(WorkflowError):
    def __init__(self, assignee):
        super().__init__(f'Sign in as the assigned fixture reviewer ({assignee}).' if assignee
                         else 'Sign in as an eligible fixture reviewer for the assigned site/line.')
        self.assignee = assignee


class LegacyWorkspace:
    def __init__(self, batch_id, *, process_name=None, process_id=None):
        self.batch_id = batch_id
        self.process_name = process_name
        self.process_id = process_id
        self.snapshot = None
        self.review_version = None

    @classmethod
    def review_profiles(cls, review_login=None):
        return cls(None).request('validation-profiles', review_login=review_login)['profiles']

    @classmethod
    def review_queue(cls, profile_id=None, review_login=None):
        return cls(None).request('validation-queue', picker_profile_id=profile_id, review_login=review_login)['batches']

    @classmethod
    def acquire_from_queue(cls, row, profile_id=None, review_login=None):
        workspace = cls(int(row['id']), process_name=row['process_name'], process_id=row['process_id'])
        workspace.request('open', picker_version=row['row_version'], picker_profile_id=profile_id,
                          review_login=review_login)
        return workspace

    @classmethod
    def create(cls, *, scripted=False, hooks=False, picker=False, multi=False, fill=False, grouped=False,
               job_fields=False, field_scopes=False, text_fields=False, numeric_fields=False, numeric_codes=False,
               compact_dates=False, setright=False, barcode_fields=False, optional_fields=False, dependent_list=False, demo_review=False,
               customer_review=False,
               process_name=None, process_id=None, statuses=None):
        workspace = cls(10_000_000 + secrets.randbelow(90_000_000),
                        process_name=process_name, process_id=process_id)
        if statuses is not None:
            workspace.request('create-workflow', statuses=statuses)
        else:
            action = ('create-customer-review' if customer_review else 'create-demo-review' if demo_review else
                      'create-dependent-list' if dependent_list else 'create-optional-fields' if optional_fields else
                      'create-barcode-fields' if barcode_fields else 'create-setright' if setright else 'create-compact-dates' if compact_dates else
                      'create-numeric-codes' if numeric_codes else
                      'create-numeric-fields' if numeric_fields else
                      'create-text-fields' if text_fields else
                      'create-field-scopes' if field_scopes else
                      'create-fields' if job_fields else 'create-grouped' if grouped else 'create-fill' if fill else 'create-multi' if multi else 'create-picker' if picker else
                      'create-hooks' if hooks else 'create-scripted' if scripted else 'create')
            workspace.request(action)
        return workspace

    @classmethod
    def import_tiff_folder(cls, folder, *, ocr_results=None, ocr_results_format='reference', windows_ocr=False,
                           barcode_results=None, barcode_fields=False):
        path = Path(folder)
        try:
            scans = [file for file in path.iterdir() if file.is_file()
                     and file.suffix.lower() in ('.tif', '.tiff')]
        except OSError as error:
            raise WorkflowError('Choose a readable folder containing TIFF files.') from error
        if not scans:
            raise WorkflowError('The selected folder contains no TIFF files.')
        return cls.import_tiff_files(scans, ocr_results=ocr_results,
                                     ocr_results_format=ocr_results_format, windows_ocr=windows_ocr,
                                     barcode_results=barcode_results, barcode_fields=barcode_fields)

    @classmethod
    def import_tiff_files(cls, files, *, ocr_results=None, ocr_results_format='reference', windows_ocr=False,
                          barcode_results=None, barcode_fields=False, archive_sha256=None, archive_observation=None):
        """Validate the complete selection before creating a disposable fixture batch."""
        if windows_ocr and ocr_results is not None:
            raise WorkflowError('Choose Windows OCR or an existing OCR results file.')
        if barcode_fields and archive_sha256 is not None:
            raise WorkflowError('Choose TIFF files or a folder for barcode field review.')
        try:
            from PIL import Image
        except ImportError as error:
            raise WorkflowError('TIFF import requires Pillow.') from error
        scans = sorted((Path(file) for file in files),
                       key=lambda file: (file.name.casefold(), file.name, str(file)))
        if not scans:
            raise WorkflowError('Select at least one TIFF file.')
        if any(scan.suffix.lower() not in ('.tif', '.tiff') for scan in scans):
            raise WorkflowError('Select TIFF files only (.tif or .tiff).')
        identities = [str(scan.resolve()).casefold() for scan in scans]
        if len(set(identities)) != len(scans):
            raise WorkflowError('The same TIFF file was selected more than once.')
        if ocr_results is not None and len({scan.name.casefold() for scan in scans}) != len(scans):
            raise WorkflowError('OCR result mapping requires unique TIFF filenames.')
        frame_counts = []
        for scan in scans:
            try:
                if scan.is_symlink() or scan.is_junction():
                    raise OSError('Linked scan')
                with Image.open(scan) as image:
                    if image.format != 'TIFF':
                        raise OSError('Unexpected image format')
                    frame_counts.append(image.n_frames)
                    for frame in range(image.n_frames):
                        image.seek(frame)
                        image.load()
            except (OSError, EOFError, ValueError, Image.DecompressionBombError) as error:
                raise WorkflowError(f'Cannot import {scan.name} as a readable TIFF.') from error
        from datavalidation_app.ocr_import import (
            grouped_scan_references, read_reference_results, recognize_references, summarize_grouped_references,
        )
        document_ids = document_barcodes = barcode_locations = None
        if barcode_fields:
            if barcode_results is None:
                document_ids, document_barcodes, barcode_locations = recognize_barcode_groups(
                    scans, frame_counts, include_locations=True)
            else:
                document_ids, document_barcodes = read_barcode_groups(barcode_results, scans)
        elif barcode_results is not None:
            document_ids = read_document_ids(barcode_results, scans)
        workspace = cls(10_000_000 + secrets.randbelow(90_000_000))
        with ExitStack() as stack:
            references = None
            scan_ocr = None
            if ocr_results is not None:
                references = read_reference_results(ocr_results, scans, result_format=ocr_results_format)
            if windows_ocr:
                staged = Path(stack.enter_context(TemporaryDirectory(prefix='optimo-ocr-')))
                try:
                    scans = [Path(shutil.copyfile(scan, staged / f'{index}.tif'))
                             for index, scan in enumerate(scans)]
                except OSError as error:
                    raise WorkflowError('Could not copy TIFFs for Windows OCR.') from error
            if document_ids is not None and (windows_ocr or references is not None):
                scan_ocr = grouped_scan_references(scans, frame_counts, file_references=references)
                references = []
                for _, group in groupby(zip(document_ids, scan_ocr, strict=True), key=lambda item: item[0]):
                    parts = [part for _, scan in group
                             for part in ([scan['reference']] if 'reference' in scan else scan['frames'].values())]
                    references.append(summarize_grouped_references(parts))
            elif windows_ocr:
                references = recognize_references(scans)
            if references is not None:
                for reference in references:
                    reference.setdefault('missing', False)
            arguments = dict(scan_paths=[str(scan.resolve()) for scan in scans], references=references,
                             document_ids=document_ids, scan_ocr=scan_ocr, document_barcodes=document_barcodes,
                             barcode_locations=barcode_locations)
            if archive_sha256 is None:
                workspace.request('import-tiff-folder', **arguments)
            else:
                result = workspace.request('import-tiff-folder', archive_sha256=archive_sha256,
                                           archive=archive_observation, **arguments)
                workspace.batch_id = result['id']
                workspace.archive_imported = result['created']
        return workspace

    def request(self, action, **arguments):
        result = bridge.request(dict(action=action, id=self.batch_id, process_name=self.process_name,
                                     process_id=self.process_id, review_version=self.review_version, **arguments))
        if action in ('open', 'reopen'):
            if result.get('assignment_required'):
                raise AssignedReviewerRequired(result['assignee'])
            self.review_version = result['review_version']
            self.snapshot = None
        elif action in ('pause', 'finish'):
            self.review_version = None
            self.snapshot = None
        if action in ('read', 'published', 'monitor-batch') and result.get('ocr_rerun'):
            from datavalidation_app.ocr_import import apply_rerun_results
            try:
                apply_rerun_results(result['documents'], result['scan_paths'], json.loads(result['ocr_rerun']))
            except (KeyError, TypeError, ValueError) as error:
                raise WorkflowError('The saved Windows OCR rerun data could not be read.') from error
        elif action in ('read', 'published', 'monitor-batch') and result.get('ocr_import'):
            from datavalidation_app.ocr_import import apply_grouped_import_results
            try:
                apply_grouped_import_results(result['documents'], result['scan_paths'], json.loads(result['ocr_import']))
            except (KeyError, TypeError, ValueError) as error:
                raise WorkflowError('The saved barcode import OCR data could not be read.') from error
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

    def open_batch(self, batch_id, *, review_login=None):
        self.require_batch(batch_id)
        self.request('open', review_login=review_login)

    def reopen_batch(self, batch_id, *, review_login=None):
        self.require_batch(batch_id)
        self.request('reopen', review_login=review_login)

    def reorder_pages(self, batch_id, position, order, previous_order):
        self.require_batch(batch_id)
        return self.request('reorder-pages', position=position, order=order, previous_order=previous_order)['page_order']

    def regroup_pages(self, batch_id, groups, previous_groups, *, document_order=None):
        self.require_batch(batch_id)
        self.request('regroup-pages', groups=groups, previous_groups=previous_groups,
                     document_order=document_order)
        self.snapshot = self.request('read')
        return self.snapshot['documents']

    def split_document(self, batch_id, position, page, groups, previous_groups):
        self.require_batch(batch_id)
        result = self.request('split-document', position=position, split_at=page, groups=groups,
                              previous_groups=previous_groups)
        self.snapshot = self.request('read')
        return next(doc['position'] for doc in self.snapshot['documents'] if doc['document'] == result['document'])

    def merge_document(self, batch_id, position, previous_groups):
        self.require_batch(batch_id)
        self.request('merge-document', position=position, previous_groups=previous_groups)
        self.snapshot = None

    def set_document_deleted(self, batch_id, position, document, deleted):
        self.require_batch(batch_id)
        self.request('delete-document' if deleted else 'restore-document', position=position, document=document)
        self.snapshot = None

    def page_scan_id(self, path):
        if self.snapshot is None:
            self.snapshot = self.request('read')
        scan_id = next((key for key, source in self.snapshot['scan_paths'].items() if source == path), None)
        if scan_id is None:
            raise WorkflowError('Choose a page from the isolated batch.')
        return scan_id

    def save_page_rotation(self, batch_id, position, page, turns, previous):
        self.require_batch(batch_id)
        path, frame = page
        scan_id = self.page_scan_id(path)
        self.request('save-page-rotation', position=position, scan_id=scan_id, frame=frame,
                     turns=turns, previous=previous)
        self.snapshot = None

    def save_sticky_note(self, batch_id, position, page, text, previous, *, document=None):
        self.require_batch(batch_id)
        path, frame = page
        self.request('save-sticky-note', position=position, scan_id=self.page_scan_id(path),
                     frame=frame, text=text, previous=previous, document=document)
        self.snapshot['documents'][position - 1]['scan_notes'][rotation_key(*page)] = text

    def delete_sticky_note(self, batch_id, position, page, previous, *, document=None):
        self.require_batch(batch_id)
        path, frame = page
        self.request('delete-sticky-note', position=position, scan_id=self.page_scan_id(path),
                     frame=frame, previous=previous, document=document)
        self.snapshot['documents'][position - 1]['scan_notes'].pop(rotation_key(*page), None)

    def save_highlight(self, batch_id, position, page, box, previous, *, document=None):
        """Save a [left, top, right, bottom] box in source TIFF pixels, or None to erase it."""
        self.require_batch(batch_id)
        path, frame = page
        self.request('save-highlight', position=position, scan_id=self.page_scan_id(path),
                     frame=frame, box=box, previous=previous, document=document)
        self.snapshot = None

    def confirm(self, batch_id, position, value, *, selection=None, selection_box=None, field_id=None,
                correction_reason=None, setright_drafts=None, selection_version=None):
        from datavalidation_app.ocr_import import reference_differs_from_ocr
        record = next((doc for doc in self.documents(batch_id) if doc['position'] == position), None)
        reference_check = None
        if record:
            reference = record['fields'][0]
            if field_id in (None, reference['id']) and reference['status'] == 0:
                reference_check = {'value': reference['value'], 'mismatch': reference_differs_from_ocr(record)}
        result = self.request('confirm', position=position, value=value, selection=selection,
                              selection_box=selection_box, selection_version=selection_version,
                              field_id=field_id, reference_check=reference_check,
                              correction_reason=correction_reason, setright_drafts=setright_drafts)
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

    def approve_missing(self, batch_id, position):
        self.require_batch(batch_id)
        self.request('approve-missing', position=position)

    def mark_reference_error(self, batch_id, position, value):
        self.require_batch(batch_id)
        self.request('mark-reference-error', position=position, value=value)
        self.snapshot = None

    def finish(self, batch_id):
        self.require_batch(batch_id)
        return self.request('finish')
