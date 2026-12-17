"""Exercise the configured customer lookup barcode on disposable SQL/Jet data."""

from tkinter import Tk

from datavalidation_app import ui
from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import open_picked_review

MAPPED = ('CUSTOMER_CODE', 'CUSTOMER_NAME', 'CONTACT_NAME', 'TAX_ID', 'STREET_ADDRESS', 'CITY',
          'PROVINCE', 'POSTAL_CODE', 'INTERNAL_CUSTOMER_ID')
SINGLE = dict(zip(MAPPED, ('000042', 'Example Trading', 'Sample Contact', 'TEST-0001', '10 Sample Street',
                           'Example City', 'EX', '00100', 'FIX-0001')))
BETA = dict(zip(MAPPED, ('000051', 'Beta Synthetic Ltd', 'Beta Contact', 'TEST-0051', '51 Fixture Road',
                         'South Example', 'SX', '00510', 'FIX-0051')))


class ScriptedChooser:
    """Stands in for LookupDialog: records the offered rows and returns a scripted choice."""

    def __init__(self, answer):
        self.answer, self.offered = answer, []

    def __call__(self, parent, prefix, choices):
        self.offered.append([(row['code'], row['description']) for row in choices])
        self.result = self.answer
        return self


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(customer_review=True)
    batch_id = workspace.batch_id
    print(f'Testing customer lookup on {batch_id}.', flush=True)
    initial = values(workspace.request('published'))
    root = Tk()
    root.withdraw()
    real_dialog = ui.LookupDialog

    def open_from_picker():
        row, = [row for row in LegacyWorkspace.review_queue() if row['id'] == str(batch_id)]
        app = open_picked_review(root, LegacyWorkspace.acquire_from_queue(row))
        root.update()
        return app

    try:
        app = open_from_picker()
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        lookup = ids['LOOKUP_BARCODE']
        assert app.field_buttons[lookup].cget('text') == 'Find customer'
        assert app.field_buttons[ids['CUSTOMER_CODE']].cget('text') == 'Confirm'

        def entries():
            return {name: app.field_inputs[ids[name]].get() for name in ids}

        def search(barcode, chooser=None):
            ui.LookupDialog = chooser or real_dialog
            app.field_inputs[lookup].set(barcode)
            app.field_buttons[lookup].invoke()
            root.update()
            ui.LookupDialog = real_dialog

        # Document 1: unsaved drafts, then zero matches, cancel and stale choices keep them.
        drafts = {'RECEIPT_DATE': '29/02/2024', 'CUSTOMER_NAME': 'Typed by operator', 'CITY': 'Draft city'}
        for name, value in drafts.items():
            app.field_inputs[ids[name]].set(value)
        working = values(app.workspace.request('read'))
        search('00999999999')
        assert 'No customer matches this lookup barcode' in app.note.cget('text'), app.note.cget('text')
        assert entries() == {**entries(), **drafts, 'LOOKUP_BARCODE': '00999999999'}
        assert values(app.workspace.request('read')) == working

        cancel = ScriptedChooser(None)
        search('00555000111', cancel)
        assert [code for code, _ in cancel.offered[0]] == ['000050', '000051'], cancel.offered
        assert 'Lookup canceled' in app.note.cget('text')
        assert all(entries()[name] == value for name, value in drafts.items())
        assert values(app.workspace.request('read')) == working

        choices = app.workspace.confirm(batch_id, 1, '00555000111', field_id=lookup)
        beta, = [row for row in choices if row['code'] == '000051']
        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, '00555000111', field_id=lookup,
                                                  selection='000099', selection_version=beta['version']),
                        'no longer available')
        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, '00555000111', field_id=lookup,
                                                  selection='000051', selection_version='stale'),
                        'customer changed')
        expect_rejected(lambda: app.workspace.confirm(batch_id, 1, '00123456789', field_id=lookup,
                                                  selection='000051', selection_version=beta['version']),
                        'no longer available')
        assert values(app.workspace.request('read')) == working

        # One match fills every mapped field and keeps unrelated drafts.
        search('00123456789')
        assert 'Customer fields filled' in app.note.cget('text'), app.note.cget('text')
        assert app.field_inputs[ids['RECEIPT_DATE']].get() == '29/02/2024'
        assert all(app.field_inputs[ids[name]].get() == value for name, value in SINGLE.items())
        doc1 = {'LOOKUP_BARCODE': ('00123456789', 0), **{name: (value, 0) for name, value in SINGLE.items()}}
        saved = values(app.workspace.request('read'))
        assert {name: saved[0][name] for name in doc1} == doc1
        assert saved[1] == initial[1]

        # Document 2: multiple matches, accepted choice; document 1 stays unchanged.
        app.next.invoke()
        root.update()
        assert app.position == 2
        app.field_inputs[ids['REFERENCE']].set('5678')
        accept = ScriptedChooser('000051')
        search('00555000111', accept)
        assert len(accept.offered) == 1 and len(accept.offered[0]) == 2
        assert app.field_inputs[ids['REFERENCE']].get() == '5678'
        doc2 = {'LOOKUP_BARCODE': ('00555000111', 0), **{name: (value, 0) for name, value in BETA.items()}}
        saved = values(app.workspace.request('read'))
        assert {name: saved[1][name] for name in doc2} == doc2
        assert {name: saved[0][name] for name in doc1} == doc1

        # A failed lookup after acceptance keeps the accepted values.
        search('00999999999')
        assert values(app.workspace.request('read')) == saved
        assert all(app.field_inputs[ids[name]].get() == value for name, value in BETA.items())

        # Clearing a confirmed lookup barcode preserves both copied and manually corrected fields.
        correction = 'Manually corrected city'
        app.field_inputs[ids['CITY']].set(correction)
        app.field_buttons[ids['CITY']].invoke()
        assert values(app.workspace.request('read'))[1]['CITY'] == (correction, 0)
        saved[1]['CITY'] = (correction, 0)
        search('')
        saved[1]['LOOKUP_BARCODE'] = ('', 0)
        doc2 = {**doc2, 'LOOKUP_BARCODE': ('', 0), 'CITY': (correction, 0)}
        assert values(app.workspace.request('read')) == saved

        app.pause_button.invoke()
        published = values(workspace.request('published'))
        assert published == saved
        app.root.destroy()

        app = open_from_picker()
        reopened = values(app.workspace.request('read'))
        assert {name: reopened[0][name] for name in doc1} == doc1
        assert {name: reopened[1][name] for name in doc2} == doc2
        app.show_document(1)
        assert all(app.field_inputs[ids[name]].get() == value for name, value in SINGLE.items())
        app.pause_button.invoke()
        app.root.destroy()
    finally:
        ui.LookupDialog = real_dialog
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: customer lookup zero/one/many, cancel, stale, confirmed clear and pause/resume for {batch_id}.')


if __name__ == '__main__':
    exercise()
