"""Test Monitor subtype editing, re-review, and export on a disposable batch."""

import json
from tkinter import Tk
from unittest.mock import patch

from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import EditFieldDialog, LegacyMonitor, MonitorPanel
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create(dependent_list=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor Document subtype on {batch_id}.', flush=True)
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    monitor = LegacyMonitor()
    root = Tk()
    try:
        snapshot = monitor.batch_snapshot(batch_id)
        child = next(f['id'] for f in snapshot['documents'][0]['fields'] if f['name'] == 'DOCUMENT_SUBTYPE')

        def row():
            return monitor.batches(batch_search=str(batch_id))['batches'][0]

        def edit(version=None, *, value='Unsigned', document=1):
            return monitor.edit_field(batch_id, document, child, value, version or row()['row_version'], *actor)

        def stored():
            return fingerprint([batch_id], ROOT / '.local/documents/1001')

        assert not snapshot['documents'][0]['editable_document_subtype']
        before = stored()
        expect_rejected(lambda: edit(), 'Confirm the published Document type')
        expect_rejected(lambda: monitor.edit_field(1001, 1, child, 'Unsigned', row()['row_version'], *actor),
                        'disposable')
        assert stored() == before

        workspace.open_batch(batch_id)
        fields = {f['name']: f['id'] for f in workspace.request('read')['documents'][0]['fields']}
        for position, entries in enumerate((('1234', 'Delivery note', 'Signed'),
                                            ('5678', 'Invoice', 'Standard invoice')), start=1):
            for field, value in zip(('REFERENCE', 'DOCUMENT_TYPE', 'DOCUMENT_SUBTYPE'), entries, strict=True):
                workspace.confirm(batch_id, position, value, field_id=fields[field])
        workspace.pause(batch_id)
        published = values(workspace.request('published'))

        workspace.open_batch(batch_id)
        workspace.confirm(batch_id, 1, 'Unsigned', field_id=child)
        locked = row()['row_version']
        expect_rejected(lambda: edit(locked), 'locked')
        monitor.unlock_batch(batch_id, locked, *actor)
        before = stored()
        expect_rejected(lambda: edit(), 'unpublished')
        assert stored() == before
        workspace = LegacyWorkspace(batch_id)
        workspace.open_batch(batch_id)
        assert values(workspace.request('read'))[0]['DOCUMENT_SUBTYPE'] == ('Unsigned', 0)
        workspace.confirm(batch_id, 1, 'Signed', field_id=child)
        workspace.pause(batch_id)
        assert values(workspace.request('published')) == published

        version = row()['row_version']
        monitor.set_priority(batch_id, 8, version, *actor)
        before = stored()
        expect_rejected(lambda: edit(version), 'changed')
        expect_rejected(lambda: edit(value='Credit note'), 'subtype available')
        assert edit(value='Signed') == {'changed': False}
        with (ROOT / '.local/legacy-validation' / str(batch_id) / 'Data.mdb').open('rb'):
            expect_rejected(lambda: edit(), 'Cannot access the isolated')
        assert stored() == before

        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.explore_batch()
        explorer = panel.table_explorer
        root.update()
        assert explorer.edit_subtype_button.instate(('!disabled',))
        assert explorer.records[2]['editable_document_subtype']['options'] == ['Standard invoice', 'Credit note']
        observed = {}

        class SubmitSubtype(EditFieldDialog):
            def body(self, master):
                control = super().body(master)
                observed['options'] = tuple(self.value['values'])
                observed['readonly'] = self.value.instate(('readonly',))
                self.value.set('Unsigned')
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(50, self.ok)
                return control

        with patch('datavalidation_app.monitor.EditFieldDialog', SubmitSubtype):
            explorer.edit_subtype_button.invoke()
        assert observed == {'options': ('Signed', 'Unsigned'), 'readonly': True}
        assert 'Document subtype published' in explorer.feedback.cget('text')
        published[0]['DOCUMENT_SUBTYPE'] = ('Unsigned', 1)
        assert values(workspace.request('published')) == published
        assert row()['sql_status'] == 'PAUSED'

        workspace.open_batch(batch_id)
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
        workspace.confirm(batch_id, 1, 'Unsigned', field_id=child)
        workspace.finish(batch_id)
        published[0]['DOCUMENT_SUBTYPE'] = ('Unsigned', 0)
        assert values(workspace.request('published')) == published
        output = export_batch(workspace)
        pdfs = sorted(output.glob('*.pdf'))
        assert len(pdfs) == 2 and all(len(PdfReader(pdf).pages) == 1 for pdf in pdfs)
        assert workspace.request('published')['batch']['sql_state'] == 'EXPORTED'
        assert not monitor.batch_snapshot(batch_id)['documents'][0]['editable_document_subtype']

        tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        events = [e for e in json.loads(tables['dbo.Operations'])
                  if e['IDBatch'] == str(batch_id) and e['Activity'] == 'MODIFICA CAMPO']
        assert [(e['UserName'], e['Notes']) for e in events] == [(actor[0], 'Document 1 / DOCUMENT_SUBTYPE')]
    finally:
        root.destroy()
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} published one subtype, required re-review, and exported two PDFs.')


if __name__ == '__main__':
    exercise()
