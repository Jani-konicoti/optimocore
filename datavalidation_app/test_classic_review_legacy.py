"""Exercise the Italian workspace on the disposable correspondence job."""

from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app import classic_review
from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.review_preferences import ReviewPreferencesDialog, load_preferences
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.ui import LookupDialog, ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(customer_review=True)
    batch_id = workspace.batch_id
    root = Tk()
    print(f'Testing the classic review on {batch_id}.', flush=True)
    try:
        with TemporaryDirectory() as folder, patch(
            'datavalidation_app.review_preferences.CLASSIC_PREFERENCES_PATH', Path(folder) / 'classic.json'
        ):
            app = ValidationApp(root, workspace, legacy=True, classic_review=True)
            app.open_batch()
            published_before = values(workspace.request('published'))
            ids = {field['name']: field['id'] for field in app.records[0]['fields']}
            assert app.customer_review and app.active
            assert app.menubar.entrycget('Visualizza', 'label') == 'Visualizza'
            assert app.review_tabs.tab(app.scan_tab, 'text') == 'Inserimento'
            assert app.review_tabs.tab(app.thumbnail_tab, 'text') == 'Miniature'
            assert app.preview.cget('background') == classic_review.SCAN_BED
            for geometry in ('900x620', '1330x698'):
                root.geometry(geometry)
                root.update()
                assert app.scan_preview and app.field_viewport.winfo_viewable()
                assert app.preview.winfo_rootx() > app.field_viewport.winfo_rootx()
                assert app.scan_status.winfo_viewable()
                assert all(button.winfo_viewable() for button in app.classic_page_tools.values())
            assert app.field_entries[ids['RECEIPT_DATE']].cget('background') == classic_review.PENDING
            drafts = app.field_inputs[ids['CONTACT_NAME']]
            drafts.set('Synthetic draft')
            root.geometry('900x620')
            root.update()

            class ChooseFont(ReviewPreferencesDialog):
                def classic_body(self, parent):
                    focus = super().classic_body(parent)
                    self.field_font_family.set('Arial')
                    self.after(60, self.ok)
                    return focus

            with patch('datavalidation_app.ui.ReviewPreferencesDialog', ChooseFont):
                app.edit_review_preferences()
            assert load_preferences(classic=True).field_font_family == 'Arial'
            assert root.tk.splitlist(app.field_entries[ids['CONTACT_NAME']].cget('font'))[0] == 'Arial'
            assert drafts.get() == 'Synthetic draft'
            app.view_menu.invoke('Miniature')
            root.update()
            assert len(app.thumbnail_buttons) == 2
            assert app.thumbnail_buttons[2, 0].cget('text') == 'Documento 2 - Pagina 2'
            app.view_menu.invoke('Inserimento')
            root.update()
            assert drafts.get() == 'Synthetic draft' and app.scan_preview
            assert values(workspace.request('read')) == published_before

            app.show_document(2)
            lookup = ids['LOOKUP_BARCODE']
            app.field_inputs[lookup].set('00555000111')
            seen = []

            class SelectCustomer(LookupDialog):
                def body(self, parent):
                    table = super().body(parent)
                    seen.extend(table.item(row, 'values') for row in table.get_children())
                    self.after(80, self.ok)
                    return table

            with patch('datavalidation_app.ui.LookupDialog', SelectCustomer):
                app.confirm_field(lookup)
            assert len(seen) == 2 and seen[0][0] == 'Alpha Synthetic Ltd'
            assert app.field_inputs[ids['CUSTOMER_CODE']].get() == '000050'
            invoke(app, 'Pause batch')
            final = workspace.request('published')
            assert final['batch']['sql_state'] == 'PAUSED' and not final['batch']['locked']
            assert values(final)[1]['CUSTOMER_CODE'] == ('000050', 0)
    finally:
        root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: classic layout, thumbnail round trip, customer lookup and publication on {batch_id}.')


if __name__ == '__main__':
    exercise()
