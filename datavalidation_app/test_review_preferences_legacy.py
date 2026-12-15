"""Verify field fonts without changing Jet drafts, scans or published PDFs."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, ttk, font as tkfont
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.review_preferences import ReviewPreferences, load_preferences
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_legacy import check_export
from datavalidation_app.ui import ValidationApp

ROOT = Path(__file__).resolve().parents[1]


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(text_fields=True)
    batch_id = workspace.batch_id
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    hashes = lambda paths: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    scans = hashes(folder.glob('*.tif'))
    print(f'Testing field font preferences on {batch_id}.', flush=True)
    with TemporaryDirectory() as directory, patch(
        'datavalidation_app.review_preferences.PREFERENCES_PATH', Path(directory) / 'preferences.json'
    ):
        root = Tk()
        root.withdraw()
        try:
            app = ValidationApp(root, workspace, legacy=True)
            app.open_batch()
            fields = {f['name']: f['id'] for f in app.records[0]['fields']}
            app.field_inputs[fields['DOCUMENT_NOTE']].set('Unsaved first')
            app.show_document(2)
            app.field_inputs[fields['DOCUMENT_NOTE']].set('Unsaved second')
            app.field_inputs[fields['BATCH_NOTE']].set('Shared draft')
            drafts = dict(app.document_drafts)
            working = workspace.request('read')
            data_hash = hashlib.sha256((folder / 'Data.mdb').read_bytes()).hexdigest()
            preference = ReviewPreferences('Fit width', 2, 8, 'Cyan', 18)
            with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                dialog.return_value.result = preference
                app.edit_review_preferences()
            assert load_preferences() == preference
            assert app.document_drafts == drafts
            assert app.field_inputs[fields['DOCUMENT_NOTE']].get() == 'Unsaved second'
            assert app.field_inputs[fields['BATCH_NOTE']].get() == 'Shared draft'
            assert workspace.request('read')['documents'] == working['documents']
            assert hashlib.sha256((folder / 'Data.mdb').read_bytes()).hexdigest() == data_hash
            for widget in app.multi_editor.winfo_children():
                if isinstance(widget, (ttk.Label, ttk.Entry, ttk.Combobox)):
                    assert tkfont.Font(root=root, font=widget.cget('font')).actual('size') == 18
            app.show_document(1)
            assert app.field_inputs[fields['DOCUMENT_NOTE']].get() == 'Unsaved first'
            for position, reference, kind, note in [(1, '1234', 'Invoice', 'First note'),
                                                       (2, '5678', 'Other', 'Second note')]:
                for name, value in [('REFERENCE', reference), ('DOCUMENT_TYPE', kind), ('DOCUMENT_NOTE', note)]:
                    workspace.confirm(batch_id, position, value, field_id=fields[name])
            workspace.confirm(batch_id, 2, 'Team demo', field_id=fields['BATCH_NOTE'])
            workspace.confirm(batch_id, 2, '15/12/2026', field_id=fields['BATCH_DATE'])
            workspace.pause(batch_id)
        finally:
            root.destroy()

        reopened_root = Tk()
        reopened_root.withdraw()
        try:
            fresh = LegacyWorkspace(batch_id)
            app = ValidationApp(reopened_root, fresh, legacy=True)
            app.open_batch()
            assert app.review_preferences == preference
            controls = [w for w in app.multi_editor.winfo_children() if isinstance(w, (ttk.Entry, ttk.Combobox))]
            assert controls and all(tkfont.Font(root=reopened_root, font=w.cget('font')).actual('size') == 18 for w in controls)
            fresh.finish(batch_id)
            destination = export_batch(fresh)
            pdfs = hashes(destination.glob('*.pdf'))
            assert len(pdfs) == 2
            with patch('datavalidation_app.ui.ReviewPreferencesDialog') as dialog:
                dialog.return_value.result = ReviewPreferences(field_font_size=10)
                app.edit_review_preferences()
            assert export_batch(fresh) == destination
            assert hashes(destination.glob('*.pdf')) == pdfs
            check_export(fresh)
            assert hashes(folder.glob('*.tif')) == scans
            (ROOT / '.local/evidence/field-font-preferences.json').write_text(json.dumps({
                'batch_id': batch_id, 'state': fresh.request('published')['batch']['sql_state'],
                'font_reopened': 18, 'drafts_preserved': True, 'tiffs_unchanged': True,
                'repeat_pdf_hashes_unchanged': True,
            }, indent=2), encoding='utf-8')
        finally:
            reopened_root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} reopened at 18pt and reached EXPORTED; drafts, TIFFs and PDFs preserved.', flush=True)


if __name__ == '__main__':
    exercise()
