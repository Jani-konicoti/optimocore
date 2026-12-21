"""Verify blank and populated optional fields through SQL/Jet and Tk."""

from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(optional_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing optional fields on batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        root.geometry('900x620')
        root.deiconify()
        root.update()
        bottom = root.winfo_rooty() + root.winfo_height()
        for button in app.field_buttons.values():
            assert button.winfo_viewable() and button.winfo_rooty() + button.winfo_height() <= bottom
        assert app.menubar.entrycget('File', 'menu') == str(app.file_menu)
        assert str(app.file_menu.entrycget('Complete batch', 'state')) == 'disabled'
        fields = {field['name']: field for field in app.records[0]['fields']}
        assert fields['REFERENCE']['required']
        assert {name for name, field in fields.items() if not field['required']} == {
            'DOCUMENT_TYPE', 'BATCH_DATE', 'DOCUMENT_NOTE', 'BATCH_NOTE', 'DOCUMENT_AMOUNT'}
        ids = {name: field['id'] for name, field in fields.items()}
        initial = values(workspace.request('published'))

        def confirm(name, value):
            app.field_inputs[ids[name]].set(value)
            app.field_buttons[ids[name]].invoke()
            root.update()

        for name, invalid, message in [
            ('REFERENCE', '', 'four digits'), ('DOCUMENT_TYPE', 'Invalid', 'configured list'),
            ('BATCH_DATE', '31/02/2024', 'valid date'), ('DOCUMENT_NOTE', 'a\nb', 'one line'),
            ('DOCUMENT_AMOUNT', '1.25', 'decimal places'),
        ]:
            expect_rejected(lambda: workspace.confirm(batch_id, 1, invalid, field_id=ids[name]), message)
        assert values(workspace.request('read')) == initial
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')

        for name, value in [('REFERENCE', '1234'), ('DOCUMENT_TYPE', 'Invoice'),
                            ('DOCUMENT_NOTE', 'Review note'), ('DOCUMENT_AMOUNT', '1,25'),
                            ('BATCH_DATE', '29/02/2024')]:
            confirm(name, value)
        assert values(workspace.request('read'))[0]['DOCUMENT_TYPE'] == ('Invoice', 0)
        confirm('DOCUMENT_TYPE', '')
        app.show_document(2)
        confirm('REFERENCE', '5678')
        assert app.finish_button.instate(('!disabled',))
        saved = values(workspace.request('read'))
        assert saved[0]['DOCUMENT_TYPE'] == ('', 0)
        assert saved[0]['DOCUMENT_NOTE'] == ('Review note', 0)
        assert saved[0]['DOCUMENT_AMOUNT'] == ('1,25', 0)
        assert all(row['BATCH_DATE'] == ('29/02/2024', 0) and row['BATCH_NOTE'] == ('', 1) for row in saved)
        assert saved[1]['DOCUMENT_NOTE'] == saved[1]['DOCUMENT_AMOUNT'] == ('', 1)
        assert values(workspace.request('published')) == initial
        app.pause()

        fresh = LegacyWorkspace(batch_id)
        assert values(fresh.request('published')) == saved
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        assert app.finish_button.instate(('!disabled',))
        invoke(app, 'Complete batch')
        assert fresh.request('published')['batch']['state'] == 'DONE'
        destination = export_batch(fresh)
        assert len(list(destination.glob('*.pdf'))) == 2
        assert fresh.request('published')['batch']['state'] == 'EXPORTED'
        assert values(fresh.request('published')) == saved
    finally:
        root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} validated populated options, cleared a saved value, published blanks, and exported.')


if __name__ == '__main__':
    exercise()
