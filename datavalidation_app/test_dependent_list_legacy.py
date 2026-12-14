"""Verify the configured dependent dropdown through Tk and the SQL/Jet fixture."""

from tkinter import Tk, ttk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(dependent_list=True)
    batch_id = workspace.batch_id
    print(f'Testing the dependent list on {batch_id}.', flush=True)
    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        root.geometry('900x620')
        root.update()
        fields = {field['name']: field for field in app.records[0]['fields']}
        reference, parent, child = (fields[name]['id'] for name in ('REFERENCE', 'DOCUMENT_TYPE', 'DOCUMENT_SUBTYPE'))
        rule = fields['DOCUMENT_SUBTYPE']['dependent_list']
        assert rule['parent_id'] == parent and rule['choices']['Invoice'] == ['Standard invoice', 'Credit note']
        initial = values(workspace.request('published'))

        def combo(field_id):
            return next(widget for widget in app.multi_editor.winfo_children()
                        if isinstance(widget, ttk.Combobox)
                        and str(widget.cget('textvariable')) == str(app.field_inputs[field_id]))

        def select(field_id, text):
            entry = combo(field_id)
            entry.set(text)
            entry.event_generate('<<ComboboxSelected>>')
            root.update()

        def confirm(field_id, text=None):
            if text is not None:
                app.field_inputs[field_id].set(text)
            app.field_buttons[field_id].invoke()
            root.update()

        def child_choices():
            return tuple(combo(child)['values'])

        assert child_choices() == () and combo(child).instate(('disabled',))
        select(parent, 'Invoice')
        assert child_choices() == ('Standard invoice', 'Credit note')
        assert app.field_buttons[child].instate(('disabled',))
        expect_rejected(lambda: workspace.confirm(batch_id, 1, 'Credit note', field_id=child), 'Confirm the parent')
        confirm(parent)
        select(child, 'Credit note')
        confirm(child)
        confirm(reference, '1234')
        assert values(workspace.request('read'))[0]['DOCUMENT_SUBTYPE'] == ('Credit note', 0)

        select(parent, 'Delivery note')
        assert child_choices() == ('Signed', 'Unsigned')
        assert combo(child).get() == '' and app.field_buttons[child].instate(('disabled',))
        assert values(workspace.request('read'))[0]['DOCUMENT_SUBTYPE'] == ('Credit note', 0)
        app.show_document(2)
        assert child_choices() == ()
        app.show_document(1)
        assert combo(parent).get() == 'Delivery note' and child_choices() == ('Signed', 'Unsigned')
        confirm(parent)
        assert values(workspace.request('read'))[0]['DOCUMENT_SUBTYPE'] == ('', 1)
        expect_rejected(lambda: workspace.confirm(batch_id, 1, 'Credit note', field_id=child), 'available subtype')
        select(child, 'Signed')
        confirm(child)
        confirm(parent)
        assert values(workspace.request('read'))[0]['DOCUMENT_SUBTYPE'] == ('Signed', 0)

        app.show_document(2)
        confirm(reference, '5678')
        select(parent, 'Other')
        confirm(parent)
        assert child_choices() == ('Other document',)
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
        select(child, 'Other document')
        confirm(child)
        saved = values(workspace.request('read'))
        assert [row['DOCUMENT_SUBTYPE'] for row in saved] == [('Signed', 0), ('Other document', 0)]
        assert values(workspace.request('published')) == initial
        app.pause()

        fresh = LegacyWorkspace(batch_id)
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        app.show_document(1)
        assert child_choices() == ('Signed', 'Unsigned') and combo(child).get() == 'Signed'
        app.show_document(2)
        assert child_choices() == ('Other document',) and combo(child).get() == 'Other document'
        app.finish()
        done = fresh.request('published')
        assert done['batch']['state'] == 'DONE' and values(done) == saved
        snapshot = LegacyMonitor().batch_snapshot(batch_id)
        assert [next(field['value'] for field in doc['fields'] if field['name'] == 'DOCUMENT_SUBTYPE')
                for doc in snapshot['documents']] == ['Signed', 'Other document']
    finally:
        root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} refreshed choices, invalidated the old subtype, and published both documents.')


if __name__ == '__main__':
    exercise()
