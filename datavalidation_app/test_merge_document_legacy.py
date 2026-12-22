"""Exercise document merge, publication and recovery on one disposable SQL/Jet batch."""

from hashlib import sha256
import json
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_legacy import check_export, right_click_thumbnail
from datavalidation_app.test_monitor_legacy import ROOT, fingerprint_source
from datavalidation_app.test_review_toolbar import check_toolbar_layout
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing document merge on {batch_id}.', flush=True)
    monitor = LegacyMonitor()
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    published, working = folder / 'Data.mdb', folder / f'{batch_id}.mdb'
    original = sha256(published.read_bytes()).digest()
    scans = {path: sha256(path.read_bytes()).digest() for path in folder.glob('*.tif')}
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    root = Tk()

    def listed_documents():
        return monitor.batch_snapshot(batch_id)

    try:
        expect_rejected(lambda: workspace.merge_document(batch_id, 2, ''), 'Open the batch')
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_batch()
        root.update()
        check_toolbar_layout(app)
        assert app.merge_button.instate(('disabled',))
        expect_rejected(lambda: workspace.merge_document(batch_id, 1, ''), 'previous document')
        app.reorder_thumbnail((1, 1), (1, 0))
        app.value.set('1234')
        app.confirm_button.invoke()
        app.value.set('4321')  # Draft on the document that will survive.
        app.next.invoke()
        app.value.set('5678')
        app.confirm_button.invoke()
        app.value.set('8765')
        root.update()
        assert app.merge_button.winfo_viewable() and app.merge_button.instate(('!disabled',))
        appended = app.scan_pages[app.page_index]
        app.previous.invoke()
        menu = right_click_thumbnail(app, 2, 0)
        assert menu.entrycget(0, 'state') == 'disabled' and menu.entrycget(1, 'state') == 'normal'
        assert app.position == 1 and app.value.get() == '4321'
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=False):
            menu.invoke(1)
        assert len(app.records) == 2 and app.position == 2 and app.value.get() == '8765'
        with patch('datavalidation_app.ui.messagebox.askyesno', return_value=True):
            menu.invoke(1)
        assert len(app.records) == 1, app.note.cget('text')
        assert app.review_tabs.select() == str(app.thumbnail_tab)
        assert set(app.thumbnail_buttons) == {(1, 0), (1, 1), (1, 2)}
        assert app.position == 1 and app.merge_button.instate(('disabled',))
        assert app.records[0]['page_group'] == ['3:0', '1:0', '2:0']
        assert app.records[0]['value'] == '1234' and app.value.get() == '4321'
        assert app.scan_pages[app.page_index] == appended and app.thumbnail_selection.get() == '1:2'
        assert sha256(published.read_bytes()).digest() == original
        assert len(listed_documents()['documents']) == 2
        merged = sha256(working.read_bytes()).digest()
        expect_rejected(lambda: workspace.merge_document(batch_id, 2, ''), 'grouping changed')
        assert sha256(working.read_bytes()).digest() == merged

        with published.open('rb'):
            expect_rejected(lambda: workspace.pause(batch_id), 'Cannot access the isolated')
        snapshot = listed_documents()
        assert snapshot['batch']['locked'] and len(snapshot['documents']) == 2
        assert sha256(published.read_bytes()).digest() == original
        assert sha256(working.read_bytes()).digest() == merged

        monitor.unlock_batch(batch_id, snapshot['batch']['row_version'], *actor)
        recovered = LegacyWorkspace(batch_id)
        recovered.open_batch(batch_id)
        expect_rejected(lambda: workspace.pause(batch_id), 'Open the batch')
        documents = recovered.request('read')['documents']
        assert len(documents) == 1 and documents[0]['page_group'] == ['3:0', '1:0', '2:0']
        assert documents[0]['value'] == '1234'
        assert sha256(published.read_bytes()).digest() == original
        recovered.pause(batch_id)

        snapshot = listed_documents()
        assert snapshot['batch']['sql_state'] == 'PAUSED' and not snapshot['batch']['locked']
        assert snapshot['batch']['declared_documents'] == 1
        assert snapshot['documents'][0]['page_group'] == ['3:0', '1:0', '2:0']
        field = snapshot['documents'][0]['fields'][0]['id']
        expect_rejected(
            lambda: monitor.edit_field(batch_id, 2, field, '9999', snapshot['batch']['row_version'], *actor),
            'document in the published batch',
        )
        recovered.open_batch(batch_id)
        saved = recovered.request('read')
        groups = [document['page_group'] for document in saved['documents']]
        recovered.split_document(batch_id, 1, 2, groups, saved['batch']['grouping'])
        assert [doc['document'] for doc in recovered.snapshot['documents']] == [1, 3]
        recovered.merge_document(batch_id, 2, recovered.snapshot['batch']['grouping'])
        recovered.finish(batch_id)
        app.workspace = recovered
        app.refresh()
        app.export_button.invoke()
        assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
        check_export(recovered)
        menu = right_click_thumbnail(app, 1, 1)
        assert menu.entrycget(0, 'state') == menu.entrycget(1, 'state') == 'disabled'
        assert {path: sha256(path.read_bytes()).digest() for path in scans} == scans
    finally:
        root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: {batch_id} merged, recovered, published and exported one three-page document.')


if __name__ == '__main__':
    exercise()
