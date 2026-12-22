"""Replay the demo's conditional barcode derivation on disposable SQL/Jet data."""

import hashlib
from pathlib import Path
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_monitor_explorer_legacy import run_script
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(barcode_fields=True)
    batch_id = workspace.batch_id
    print(f'Testing demo barcode derivation on {batch_id}.', flush=True)
    data = Path(__file__).resolve().parents[1] / '.local/legacy-validation' / str(batch_id)
    published_hash = hashlib.sha256((data / 'Data.mdb').read_bytes()).hexdigest()
    try:
        for mode, message in (('unsupported-rule', 'unsupported additional field'),
                              ('bad-target', 'plain document BARCODE target')):
            run_script('Test-BarcodeRuleFixture.ps1', batch_id, mode)
            expect_rejected(lambda: workspace.open_batch(batch_id), message)
            assert hashlib.sha256((data / 'Data.mdb').read_bytes()).hexdigest() == published_hash
            assert not (data / f'{batch_id}.mdb').exists()
    finally:
        run_script('Test-BarcodeRuleFixture.ps1', batch_id, 'valid')
    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_batch()
        root.update()
        right, bottom = root.winfo_rootx() + root.winfo_width(), root.winfo_rooty() + root.winfo_height()
        for control in (*app.field_entries.values(), *app.field_buttons.values()):
            assert control.winfo_viewable()
            assert control.winfo_rootx() + control.winfo_width() <= right
            assert control.winfo_rooty() + control.winfo_height() <= bottom
        assert app.scan_preview and app.scan_viewport.winfo_width() > 100
        ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        full, derived = ids['BARCODECOMPLETO'], ids['BARCODE']
        initial = values(workspace.request('published'))
        work = data / f'{batch_id}.mdb'
        before = hashlib.sha256(work.read_bytes()).hexdigest()
        for invalid in ('', '1' * 11, '1' * 13, '1' * 19, '1' * 21,
                        'a' * 12, '１２３４５６７８９０１２', '12345678901\n'):
            expect_rejected(lambda: workspace.confirm(batch_id, 1, invalid, field_id=full),
                            'exactly 12 or 20 digits')
        assert hashlib.sha256(work.read_bytes()).hexdigest() == before

        def confirm(field_id, value):
            app.field_inputs[field_id].set(value)
            app.field_entries[field_id].focus_force()
            root.update()
            app.field_entries[field_id].event_generate('<KeyPress-Return>')
            root.update()

        # Original compiled MID uses zero-based index 3, not VB's one-based Mid.
        app.field_inputs[ids['REFERENCE']].set('4321')
        app.field_inputs[derived].set('obsolete draft')
        complete = '00123456789012345679'
        confirm(full, complete)
        assert app.field_inputs[derived].get() == '23456789012345679'
        assert app.field_inputs[ids['REFERENCE']].get() == '4321'
        saved = values(workspace.request('read'))
        assert saved[0]['BARCODECOMPLETO'] == (complete, 0)
        assert saved[0]['BARCODE'] == ('23456789012345679', 1)
        assert saved[1] == initial[1]
        assert values(workspace.request('published')) == initial
        expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
        confirm(derived, '23456789012345679')
        assert values(workspace.request('read'))[0]['BARCODE'][1] == 0
        confirm(full, complete)
        assert values(workspace.request('read'))[0]['BARCODE'][1] == 0

        # A source change invalidates prior target confirmation, retaining zeros.
        confirm(full, '000000123456')
        assert app.field_inputs[derived].get() == '000000123456'
        assert values(workspace.request('read'))[0]['BARCODE'] == ('000000123456', 1)
        confirm(ids['REFERENCE'], '1234')
        app.show_document(2)
        app.field_inputs[ids['REFERENCE']].set('5678')
        confirm(full, '99987654321098765432')
        assert app.field_inputs[derived].get() == '87654321098765432'
        assert app.field_inputs[ids['REFERENCE']].get() == '5678'
        expected = values(workspace.request('read'))

        # Failed publication keeps both the source and derived work recoverable.
        request = workspace.request
        def blocked(action, **options):
            if action == 'pause':
                raise WorkflowError('Simulated publication failure')
            return request(action, **options)
        with patch.object(workspace, 'request', side_effect=blocked):
            app.run(app.pause)
        assert 'Simulated publication failure' in app.note.cget('text')
        assert values(workspace.request('read')) == expected
        app.pause()
        fresh = LegacyWorkspace(batch_id)
        assert values(fresh.request('published')) == expected
        root.destroy()
        root = Tk()
        root.geometry('900x620')
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        assert values(fresh.request('read')) == expected
        for position, reference in ((1, '1234'), (2, '5678')):
            app.show_document(position)
            confirm(ids['REFERENCE'], reference)
            confirm(derived, app.field_inputs[derived].get())
        assert all(row['BARCODE'][1] == 0 for row in values(fresh.request('read'))), values(fresh.request('read'))
        app.finish()
        final = fresh.request('published')
        assert final['batch']['state'] == 'DONE'
        expected = values(final)
        assert [row['BARCODE'] for row in expected] == [('000000123456', 0), ('87654321098765432', 0)]
        snapshot = LegacyMonitor().batch_snapshot(batch_id)
        assert len(snapshot['documents']) == 2
        destination = export_batch(fresh)
        check_export(fresh)
        output = {path.name: path.read_bytes() for path in destination.iterdir()}
        export_batch(fresh)
        assert output == {path.name: path.read_bytes() for path in destination.iterdir()}
        assert fresh.request('published')['batch']['state'] == 'EXPORTED'
        assert values(fresh.request('published')) == expected
    finally:
        root.destroy()
        assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: {batch_id} derived both barcode branches, re-reviewed changes, reopened and exported.', flush=True)


if __name__ == '__main__':
    exercise()
