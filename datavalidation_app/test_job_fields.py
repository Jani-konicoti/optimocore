"""Exercise a synthetic job with configured dropdown and date fields."""

import hashlib
from pathlib import Path
from tkinter import Tk, ttk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.store import WorkflowError
from datavalidation_app.ui import ValidationApp


def field_values(snapshot):
    return [[field['value'] for field in doc['fields']] for doc in snapshot['documents']]


def exercise_job_fields():
    source = Path('.local/documents/1001')
    paths = [source / name for name in ('Data.mdb', 'reference.tif', 'reference-2.tif')]
    source_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
    workspace = LegacyWorkspace.create(job_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing job-defined fields on isolated batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        reference, list_field, date_field = app.records[0]['fields']
        ref_id, list_id, date_id = [field['id'] for field in (reference, list_field, date_field)]
        combo, = [widget for widget in app.multi_editor.winfo_children() if isinstance(widget, ttk.Combobox)]
        assert combo.instate(('readonly',))
        assert tuple(combo['values']) == ('Invoice', 'Delivery note', 'Other')
        assert date_field['batch_field'] and not list_field['batch_field']
        for field_id, value, expected in (
            (list_id, '', 'configured list'),
            (list_id, 'invalid choice', 'configured list'),
            (date_id, '2024-02-29', 'DD/MM/YYYY'),
            (date_id, '29/02/2025', 'DD/MM/YYYY'),
        ):
            try:
                workspace.confirm(batch_id, 1, value, field_id=field_id)
            except WorkflowError as error:
                assert expected in str(error)
            else:
                raise AssertionError(f'Invalid value {value!r} was accepted.')
        assert field_values(workspace.request('read')) == [['ABCD', '', ''], ['WXYZ', '', '']]

        app.field_inputs[date_id].set('29/02/2024')
        app.show_document(2)
        assert app.field_inputs[date_id].get() == '29/02/2024'
        for field_id, value in ((ref_id, '5678'), (list_id, 'Delivery note')):
            app.field_inputs[field_id].set(value)
            app.confirm_field(field_id)
        app.show_document(1)
        for field_id, value in ((ref_id, '1234'), (list_id, 'Invoice')):
            app.field_inputs[field_id].set(value)
            app.confirm_field(field_id)
        try:
            workspace.finish(batch_id)
        except WorkflowError as error:
            assert 'Confirm every document' in str(error)
        else:
            raise AssertionError('An unconfirmed batch date did not block completion.')

        app.confirm_field(date_id)
        expected = [['1234', 'Invoice', '29/02/2024'], ['5678', 'Delivery note', '29/02/2024']]
        assert field_values(workspace.request('read')) == expected
        assert field_values(workspace.request('published')) == [['ABCD', '', ''], ['WXYZ', '', '']]
        app.pause()
        reopened_workspace = LegacyWorkspace(batch_id)
        paused = reopened_workspace.request('published')
        assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
        assert field_values(paused) == expected
        reopened = ValidationApp(root, reopened_workspace, legacy=True)
        reopened.open_batch()
        assert field_values(reopened_workspace.request('read')) == expected
        reopened.show_document(2)
        assert reopened.field_inputs[list_id].get() == 'Delivery note'
        assert reopened.field_inputs[date_id].get() == '29/02/2024'
        reopened_workspace.finish(batch_id)
        done = reopened_workspace.request('published')
        assert done['batch']['state'] == 'DONE' and field_values(done) == expected
    finally:
        root.destroy()
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths] == source_hashes
    print(f'PASS: batch {batch_id} kept both dropdown choices and its shared date after pause and reopen.')


if __name__ == '__main__':
    exercise_job_fields()
