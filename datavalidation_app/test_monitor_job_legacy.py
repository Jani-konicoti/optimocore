"""Verify Monitor job inspection on fresh isolated SQL/Jet batches."""

import hashlib
import json
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.monitor_job import TRANSITIONS
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source


def table_rows(table):
    return [table.item(row, 'values') for row in table.get_children()]


def exercise():
    source_before = fingerprint_source()
    simple = LegacyWorkspace.create()
    fields = LegacyWorkspace.create(job_fields=True)
    simple.open_batch(simple.batch_id)
    simple.confirm(simple.batch_id, 1, '1234')
    fields.open_batch(fields.batch_id)
    for position, reference, choice in ((1, '1234', 'Invoice'), (2, '5678', 'Delivery note')):
        reference_field, type_field, date_field = fields.request('read')['documents'][position - 1]['fields']
        fields.confirm(fields.batch_id, position, reference, field_id=reference_field['id'])
        fields.confirm(fields.batch_id, position, choice, field_id=type_field['id'])
    fields.confirm(fields.batch_id, 1, '29/02/2024', field_id=date_field['id'])
    fields.pause(fields.batch_id)
    print(f'Checking job inspector on simple {simple.batch_id} and job-fields {fields.batch_id}.', flush=True)

    ids = [simple.batch_id, fields.batch_id]
    inputs = ROOT / '.local/input'
    monitor = LegacyMonitor()
    root = Tk()
    root.withdraw()
    panel = MonitorPanel(root, monitor)
    passed = []

    def open_inspector(batch_id):
        panel.batch_search.delete(0, 'end')
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        assert panel.table.exists(str(batch_id)), panel.note.cget('text')
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        assert str(panel.batch_menu.entrycget('Inspect job', 'state')) != 'disabled'
        panel.batch_menu.invoke('Inspect job')
        assert panel.job_window and panel.job_window.winfo_exists(), panel.note.cget('text')
        panel.job_window.withdraw()
        root.update()
        return panel.job_window.winfo_children()[0]

    try:
        for workspace in (simple, fields):
            before = fingerprint(ids, inputs)
            batch_id = workspace.batch_id
            definition = monitor.job_definition(batch_id)
            viewer = open_inspector(batch_id)
            assert definition['batch_id'] == str(batch_id)
            assert 'documents' not in definition and 'scan_paths' not in definition
            assert all('value' not in field and 'status' not in field for field in definition['fields'])
            assert [(field['name'], field['field_type']) for field in definition['fields']] == (
                [('REFERENCE', 'R')] if workspace is simple else
                [('REFERENCE', 'R'), ('DOCUMENT_TYPE', 'L'), ('BATCH_DATE', 'D')]
            )
            assert definition['fields'][0]['picture'] == '^[0-9]{4}$'
            if workspace is simple:
                assert {row['name'] for row in definition['statuses']} == {'READY', 'PAUSED', 'DONE'}
                assert definition['job']['id'] == 2
                assert simple.request('read')['batch']['locked']
                assert simple.request('published')['documents'][0]['value'] == 'ABCD'
            else:
                assert definition['job']['id'] == batch_id
                assert definition['statuses'] == []
                assert definition['fields'][1]['document_field']
                assert definition['fields'][2]['batch_field']
                viewer.tabs.select(0)
                viewer.fields.selection_set('1')
                root.update()
                assert dict(table_rows(viewer.field_details))['List definition'] == 'Invoice~Delivery note~Other'
                viewer.fields.selection_set('2')
                root.update()
                assert dict(table_rows(viewer.field_details))['Format or pattern'] == 'DD/MM/YYYY'
                assert dict(table_rows(viewer.field_details))['Default value'] == ''
            viewer.tabs.select(1)
            root.update()
            process, = definition['processes']
            assert process['name'] == 'REA Validation'
            assert [process[key] for _, _, key in TRANSITIONS] == [
                'READY', 'READY', 'IN_VALIDATION', 'PAUSED', 'ERROR', 'DONE', 'DONE', 'DONE',
            ]
            assert table_rows(viewer.transitions) == [(label, column, process[key])
                                                       for label, column, key in TRANSITIONS]
            viewer.tabs.select(2)
            root.update()
            assert [row[0] for row in table_rows(viewer.statuses)] == [row['name'] for row in definition['statuses']]
            panel.job_window.destroy()
            after = fingerprint(ids, inputs)
            assert before == after, 'Browsing changed SQL, Jet, TIFF, history, exports, or locks.'
            passed.append({'batch': batch_id, 'sql_entries': len(before['sql_tables']), 'files': len(before['files']),
                           'fingerprint': hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()})

        # The Monitor action routes only to its dedicated SQL reader.
        with patch('datavalidation_app.monitor.LegacyWorkspace.request', wraps=fields.request) as request:
            assert monitor.job_definition(fields.batch_id)['job']['id'] == fields.batch_id
            request.assert_called_once_with('monitor-job')
        published = ROOT / '.local/legacy-validation' / str(fields.batch_id) / 'Data.mdb'
        hidden = published.with_suffix('.test-missing')
        before = fingerprint(ids, inputs)
        published.rename(hidden)
        try:
            relocated = fingerprint(ids, inputs)
            viewer = open_inspector(fields.batch_id)
            assert len(viewer.fields.get_children()) == 3
            panel.job_window.destroy()
            assert fingerprint(ids, inputs) == relocated
        finally:
            hidden.rename(published)
        assert fingerprint(ids, inputs) == before
        passed.append({'batch': fields.batch_id, 'case': 'published Jet unavailable', 'unchanged': True})
        try:
            monitor.job_definition('../1001')
        except WorkflowError:
            pass
        else:
            raise AssertionError('An invalid batch ID reached the inspector.')
    finally:
        root.destroy()
    assert fingerprint_source() == source_before
    report = {'passed': True, 'cases': passed, 'source_unchanged': True}
    (ROOT / '.local/evidence/monitor-job-acceptance.json').write_text(
        json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    exercise()
