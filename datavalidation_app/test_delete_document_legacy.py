"""Exercise document delete/restore, publication and recovery on one disposable SQL/Jet batch."""

from hashlib import sha256
import json
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import ROOT, fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def states(workspace, action='read'):
    return [(doc['value'], doc['status'], doc['deleted']) for doc in workspace.request(action)['documents']]


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing document delete/restore on {batch_id}.', flush=True)
    monitor = LegacyMonitor()
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    published, working = folder / 'Data.mdb', folder / f'{batch_id}.mdb'
    original = sha256(published.read_bytes()).digest()
    scans = {path: sha256(path.read_bytes()).digest() for path in folder.glob('*.tif')}
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    initial = states(workspace, 'published')
    root = Tk()

    def delete_button(answer):
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=answer):
            app.delete_button.invoke()
        root.update()

    try:
        expect_rejected(lambda: workspace.set_document_deleted(batch_id, 2, 2, True), 'Open the batch')
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_batch()
        root.update()
        app.value.set('1234')
        app.confirm_button.invoke()
        app.next.invoke()
        assert app.position == 2 and app.delete_button.winfo_viewable()
        assert app.delete_button.cget('text') == 'Delete document'
        app.value.set('9999')  # Unsaved draft on the document being deleted.
        delete_button(False)
        assert states(workspace) == [('1234', 0, False), initial[1]] and app.value.get() == '9999'

        delete_button(True)
        assert 'Document deleted' in app.note.cget('text'), app.note.cget('text')
        assert states(workspace) == [('1234', 0, False), (initial[1][0], 99, True)]
        assert app.position == 2 and app.delete_button.cget('text') == 'Restore document'
        assert app.confirm_button.instate(('disabled',)) and app.value.get() == initial[1][0]
        assert app.documents.item('2', 'values')[0] == 'Deleted'
        assert app.first_pending_position() is None
        assert sha256(published.read_bytes()).digest() == original

        # Guards: deleted documents are read-only, the last document stays, and stale requests change nothing.
        deleted = sha256(working.read_bytes()).digest()
        expect_rejected(lambda: workspace.confirm(batch_id, 2, '5678'), 'Restore the deleted document')
        expect_rejected(lambda: workspace.merge_document(batch_id, 2, ''), 'Restore the deleted document')
        expect_rejected(lambda: workspace.set_document_deleted(batch_id, 2, 2, True), 'Restore the deleted document')
        expect_rejected(lambda: workspace.set_document_deleted(batch_id, 1, 2, True), 'document changed')
        expect_rejected(lambda: workspace.set_document_deleted(batch_id, 1, 1, False), 'document changed')
        expect_rejected(lambda: workspace.set_document_deleted(batch_id, 1, 1, True), 'at least one document')
        assert sha256(working.read_bytes()).digest() == deleted

        # A blocked publication keeps the working deletion; Monitor unlock and reopen recover it.
        with published.open('rb'):
            expect_rejected(lambda: workspace.pause(batch_id), 'Cannot access the isolated')
        snapshot = monitor.batch_snapshot(batch_id)
        assert snapshot['batch']['locked'] and sha256(published.read_bytes()).digest() == original
        monitor.unlock_batch(batch_id, snapshot['batch']['row_version'], *actor)
        recovered = LegacyWorkspace(batch_id)
        recovered.open_batch(batch_id)
        assert states(recovered) == [('1234', 0, False), (initial[1][0], 99, True)]
        recovered.pause(batch_id)
        assert states(recovered, 'published') == [('1234', 0, False), (initial[1][0], 99, True)]
        snapshot = monitor.batch_snapshot(batch_id)
        assert snapshot['batch']['sql_state'] == 'PAUSED' and snapshot['batch']['declared_documents'] == 2

        # Restore returns the document to pending review with its stored value; it can then be deleted again.
        recovered.open_batch(batch_id)
        recovered.set_document_deleted(batch_id, 2, 2, False)
        assert states(recovered) == [('1234', 0, False), (initial[1][0], 1, False)]
        expect_rejected(lambda: recovered.finish(batch_id), 'Confirm every document')
        recovered.set_document_deleted(batch_id, 2, 2, True)
        recovered.finish(batch_id)
        final = recovered.request('published')
        assert final['batch']['state'] == 'DONE' and final['batch']['confirmed'] == final['batch']['total'] == 2
        destination = export_batch(recovered)
        assert sorted(path.name for path in destination.iterdir()) == ['document-0001.pdf', 'export-log.json']
        check_export(recovered)
        assert recovered.request('published')['batch']['state'] == 'EXPORTED'
        assert {path: sha256(path.read_bytes()).digest() for path in scans} == scans
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: {batch_id} deleted, guarded, recovered, restored, completed and exported one PDF.')


if __name__ == '__main__':
    exercise()
