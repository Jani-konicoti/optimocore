"""Verify guarded Monitor Document type editing and dependent re-review."""

import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import EditFieldDialog, LegacyMonitor, MonitorPanel
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(dependent_list=True)
    batch_id = workspace.batch_id
    print(f'Testing Monitor Document type on {batch_id}.', flush=True)
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    denied = f'rea_priority_{uuid4().hex[:12]}', uuid4().hex
    account = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorPriorityAccount.ps1'), '-Username', denied[0]]
    subprocess.run(account, input=denied[1], text=True, check=True, timeout=30)
    root = Tk()
    try:
        run_script('Test-MonitorDocumentTypeFixture.ps1', batch_id, 'Overlap')
        monitor = LegacyMonitor()
        workspace.open_batch(batch_id)
        fields = {field['name']: field['id'] for field in workspace.request('read')['documents'][0]['fields']}
        parent, child = fields['DOCUMENT_TYPE'], fields['DOCUMENT_SUBTYPE']
        for position, reference, kind, subtype in [(1, '1234', 'Invoice', 'Credit note'),
                                                   (2, '5678', 'Delivery note', 'Signed')]:
            for name, value in [('REFERENCE', reference), ('DOCUMENT_TYPE', kind), ('DOCUMENT_SUBTYPE', subtype)]:
                workspace.confirm(batch_id, position, value, field_id=fields[name])
        workspace.pause(batch_id)
        original = values(workspace.request('published'))

        def row():
            return monitor.batches(batch_search=str(batch_id))['batches'][0]

        def edit(version=None, *, value='Delivery note', document=1, field=parent, login=actor):
            return monitor.edit_field(batch_id, document, field, value, version or row()['row_version'], *login)

        def stored():
            return fingerprint([batch_id], ROOT / '.local/documents/1001')

        version = row()['row_version']
        before = stored()
        expect_rejected(lambda: edit(login=denied), 'field edit permission')
        expect_rejected(lambda: edit(value='invoice'), 'configured Document type')
        expect_rejected(lambda: edit(field=child), 'subtype available')
        expect_rejected(lambda: edit(document=0), 'editable document note')
        expect_rejected(lambda: monitor.edit_field(1001, 1, parent, 'Invoice', version, *actor), 'disposable')
        assert edit(value='Invoice') == {'changed': False}
        assert stored() == before

        run_script('Test-MonitorDocumentTypeFixture.ps1', batch_id, 'UnsupportedHook')
        assert not monitor.batch_snapshot(batch_id)['batch']['editable_document_type']
        expect_rejected(lambda: edit(version), 'editable document note')
        run_script('Test-MonitorDocumentTypeFixture.ps1', batch_id, 'RestoreHook')
        assert stored() == before

        monitor.assign_batch(batch_id, denied[0], version, *actor)
        expect_rejected(lambda: edit(version), 'changed')
        expect_rejected(lambda: edit(), 'assigned or site-eligible reviewer')
        monitor.assign_batch(batch_id, '', row()['row_version'], *actor)

        workspace.open_batch(batch_id)
        workspace.confirm(batch_id, 2, 'Unsigned', field_id=child)
        expect_rejected(lambda: edit(), 'locked')
        monitor.unlock_batch(batch_id, row()['row_version'], *actor)
        before = stored()
        expect_rejected(lambda: edit(), 'unpublished')
        assert stored() == before
        resumed = LegacyWorkspace(batch_id)
        resumed.open_batch(batch_id)
        assert values(resumed.request('read'))[1]['DOCUMENT_SUBTYPE'] == ('Unsigned', 0)
        resumed.confirm(batch_id, 2, 'Signed', field_id=child)
        resumed.pause(batch_id)
        assert values(resumed.request('published')) == original

        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.explore_batch()
        explorer = panel.table_explorer
        root.update()
        assert explorer.edit_type_button.instate(('!disabled',))
        before = stored()
        version = row()['row_version']
        with patch('datavalidation_app.monitor.EditFieldDialog') as canceled:
            canceled.return_value.result = None
            explorer.edit_type_button.invoke()
        assert stored() == before
        published = ROOT / '.local/legacy-validation' / str(batch_id) / 'Data.mdb'
        with published.open('rb'):
            expect_rejected(lambda: edit(version), 'Cannot access the isolated')
        assert stored() == before, 'Failed replacement must roll back the type and subtype together.'

        observed = {}

        class SubmitType(EditFieldDialog):
            def body(self, master):
                control = super().body(master)
                observed['options'] = tuple(self.value['values'])
                observed['readonly'] = self.value.instate(('readonly',))
                self.value.set('Delivery note')
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(50, self.ok)
                return control

        with patch('datavalidation_app.monitor.EditFieldDialog', SubmitType):
            explorer.edit_type_button.invoke()
        assert observed == {'options': ('Invoice', 'Delivery note', 'Other'), 'readonly': True}
        assert 'subtype was cleared' in explorer.feedback.cget('text')
        assert explorer.current_document == 1 and row()['sql_status'] == 'PAUSED'
        assert row()['row_version'] != version
        original[0].update(DOCUMENT_TYPE=('Delivery note', 1), DOCUMENT_SUBTYPE=('', 1))
        assert values(resumed.request('published')) == original
        expect_rejected(lambda: edit(version, document=2, value='Other'), 'changed')
        assert edit(document=2, value='Other') == {'changed': True, 'subtype_reset': False}
        original[1]['DOCUMENT_TYPE'] = ('Other', 1)
        compatible = next(field for field in monitor.batch_snapshot(batch_id)['documents'][1]['fields']
                          if field['name'] == 'DOCUMENT_SUBTYPE')
        assert (compatible['value'], compatible['status']) == ('Signed', 0)
        # Review defers the valid saved subtype until its new parent is confirmed.
        original[1]['DOCUMENT_SUBTYPE'] = ('Signed', 1)
        assert values(resumed.request('published')) == original
        assert not monitor.batch_snapshot(batch_id)['documents'][1]['editable_document_subtype']
        expect_rejected(lambda: edit(document=2, field=child, value='Signed'), 'Confirm the published Document type')

        fresh = LegacyWorkspace(batch_id)
        review = ValidationApp(root, fresh, legacy=True)
        review.open_batch()
        expect_rejected(lambda: fresh.finish(batch_id), 'Confirm every document')
        expect_rejected(lambda: fresh.confirm(batch_id, 1, 'Signed', field_id=child), 'Confirm the parent')
        review.confirm_field(parent)
        expect_rejected(lambda: fresh.confirm(batch_id, 1, 'Credit note', field_id=child), 'available subtype')
        review.field_inputs[child].set('Unsigned')
        review.confirm_field(child)
        review.show_document(2)
        review.confirm_field(parent)
        assert review.field_inputs[child].get() == 'Signed'
        review.pause()
        fresh = LegacyWorkspace(batch_id)
        fresh.open_batch(batch_id)
        reviewed = values(fresh.request('read'))
        assert [doc['DOCUMENT_TYPE'] for doc in reviewed] == [('Delivery note', 0), ('Other', 0)]
        assert [doc['DOCUMENT_SUBTYPE'] for doc in reviewed] == [('Unsigned', 0), ('Signed', 0)]
        fresh.finish(batch_id)
        snapshot = monitor.batch_snapshot(batch_id)
        assert snapshot['batch']['sql_state'] == 'DONE' and not snapshot['batch']['editable_document_type']
        output = export_batch(fresh)
        assert len(list(output.glob('*.pdf'))) == 2
        assert fresh.request('published')['batch']['sql_state'] == 'EXPORTED'

        audit = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        events = [e for e in json.loads(audit['dbo.Operations'])
                  if e['IDBatch'] == str(batch_id) and e['Activity'] == 'MODIFICA CAMPO']
        assert [(e['UserName'], e['Status'], e['Notes']) for e in sorted(events, key=lambda e: e['IDOperation'])] == [
            (actor[0], 'PAUSED', 'Document 1 / DOCUMENT_TYPE / DOCUMENT_SUBTYPE reset'),
            (actor[0], 'PAUSED', 'Document 2 / DOCUMENT_TYPE')]
    finally:
        root.destroy()
        subprocess.run([*account, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} published both type edits, re-reviewed and exported with two audit entries.')


if __name__ == '__main__':
    exercise()
