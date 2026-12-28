"""Opt-in read-only statistics acceptance on disposable SQL/Jet data."""

import csv
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, POWERSHELL, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    source = fingerprint_source()
    mixed = LegacyWorkspace.create(optional_fields=True)
    grouped = LegacyWorkspace.create(grouped=True)
    ids = [str(mixed.batch_id), str(grouped.batch_id)]
    monitor = LegacyMonitor()
    name, password = 'rea_stat_' + uuid4().hex[:12], uuid4().hex
    login = dict(username=name, password=password)
    command = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorStatisticsFixture.ps1'), '-Username', name]

    def account(mode='allow', seed=False):
        args = command + ['-Mode', mode]
        if seed:
            args += ['-SeedBatch', ids[0]]
        subprocess.run(args, input=password, text=True, check=True, capture_output=True, timeout=40)

    def selection(batch_ids=ids):
        return [dict(id=str(batch), row_version=monitor.batches(batch_search=str(batch))['batches'][0]['row_version'])
                for batch in batch_ids]

    def unchanged(action):
        before = fingerprint(ids, ROOT / '.local/documents/1001')
        result = action()
        assert fingerprint(ids, ROOT / '.local/documents/1001') == before, 'Statistics changed stored SQL or files.'
        return result

    root = None
    print(f'Testing read-only Monitor statistics on {", ".join(ids)}.', flush=True)
    try:
        fields = mixed.request('published')['documents'][0]['fields']
        expected_fields = sum(not field['batch_field'] for field in fields)
        shared_fields = sum(field['batch_field'] for field in fields)
        account(seed=True)
        # Extend a referenced TIFF, leaving the SQL page/image counts deliberately unchanged.
        snapshot = grouped.request('published')
        scan = Path(snapshot['documents'][0]['images'][0])
        with Image.new('RGB', (50, 70), 'orange') as a, Image.new('RGB', (50, 70), 'blue') as b:
            a.save(scan, save_all=True, append_images=[b])
        selected = selection()
        rows = unchanged(lambda: monitor.statistics(selected, review_login=login))
        first, second = rows
        assert [row['id'] for row in rows] == ids
        assert (first['documents'], first['documents_pending'], first['documents_deleted']) == (2, 1, 1)
        assert first['fields'] == 2 * expected_fields + shared_fields
        assert (first['fields_ok'], first['fields_forced'], first['fields_pending'], first['fields_deleted']) == (
            1, 1, expected_fields - 2 + shared_fields, expected_fields)
        assert 'statistics-test' in first['users']
        assert (second['documents'], second['files'], second['frames']) == (2, 3, 4)
        assert second['fields_pending'] == 2
        print('PASS: published field states, shared fields and multi-frame counts.', flush=True)
        assert unchanged(lambda: monitor.statistics(selected[:1], review_login=login)) == rows[:1]
        for value in ([], [selected[0], selected[0]], [{'id': '../1001', 'row_version': selected[0]['row_version']}],
                      [{'id': ids[0], 'row_version': 'invalid'}]):
            unchanged(lambda: expect_rejected(lambda: monitor.statistics(value, review_login=login), 'Select'))
        for mode in ('user-denied', 'profile-denied', 'inactive', 'expired', 'site-denied', 'area-denied'):
            account(mode)
            unchanged(lambda: expect_rejected(lambda: monitor.statistics(selected, review_login=login), 'statistics permission'))
        print('PASS: user/profile, active membership, area and site permissions.', flush=True)
        account()
        unchanged(lambda: expect_rejected(lambda: monitor.statistics(selected, review_login=dict(
            username=name, password='wrong')), 'statistics permission'))

        # A live review is never inspected by this action; published state remains the source after pause.
        grouped.open_batch(grouped.batch_id)
        locked = selection()
        unchanged(lambda: expect_rejected(lambda: monitor.statistics(locked, review_login=login), 'locked'))
        grouped.confirm(grouped.batch_id, 1, '1234')
        grouped.pause(grouped.batch_id)
        unchanged(lambda: expect_rejected(lambda: monitor.statistics(selected, review_login=login), 'changed'))
        selected = selection()
        assert unchanged(lambda: monitor.statistics(selected, review_login=login))[1]['fields_ok'] == 1
        print('PASS: locked/stale selections and published review state after pause.', flush=True)

        # A separate working file with different unpublished content must not be counted.
        folder = ROOT / '.local/legacy-validation' / ids[1]
        working = folder / f'{ids[1]}.mdb'
        working_hash = working.read_bytes()
        try:
            working.write_bytes(b'Statistics must not open the unpublished working copy')
            assert unchanged(lambda: monitor.statistics(selected, review_login=login))[1]['fields_ok'] == 1
        finally:
            working.write_bytes(working_hash)
        original = scan.read_bytes()
        try:
            scan.write_bytes(b'Broken TIFF')
            unchanged(lambda: expect_rejected(lambda: monitor.statistics(selected, review_login=login), 'Cannot count'))
        finally:
            scan.write_bytes(original)

        root = Tk()
        root.geometry('900x620')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        # The two IDs need not share a prefix; select the complete visible fixture page for this replay.
        panel.page_size_selector.set('1000')
        panel.refresh()
        panel.table.selection_remove(panel.table.selection())
        panel.update_selection()
        assert panel.statistics_button.instate(('disabled',))
        with patch.object(monitor, 'statistics', wraps=monitor.statistics) as fetch:
            panel.show_statistics()
            fetch.assert_not_called()
        panel.table.selection_set(*ids)
        panel.update_selection()
        root.update()
        assert panel.statistics_button.instate(('!disabled',))
        assert panel.batch_context.entrycget('Statistiche', 'state') == 'normal'
        panel.table.see(ids[0])
        root.update()
        x, y, width, height = panel.table.bbox(ids[0])
        with patch.object(panel.batch_context, 'tk_popup') as popup:
            panel.table.event_generate('<Button-3>', x=x + 12, y=y + height // 2)
            assert set(panel.table.selection()) == set(ids)
            panel.table.focus_force()
            root.update()
            panel.table.event_generate('<Shift-F10>')
            assert popup.call_count == 2
            assert panel.batch_context.entrycget('Statistiche', 'state') == 'normal'
        before = fingerprint(ids, ROOT / '.local/documents/1001')
        panel.batch_context.invoke('Statistiche')
        root.update()
        window = panel.statistics_window
        assert window is not None and window.winfo_exists(), panel.note.cget('text')
        assert set(window.table.get_children()) == set(ids)
        assert window.grab_current() is None
        assert window.close_button.winfo_viewable()
        assert window.export_button.winfo_viewable()
        assert window.close_button.winfo_rooty() + window.close_button.winfo_height() <= window.winfo_rooty() + window.winfo_height()
        assert window.winfo_width() <= 900 and window.winfo_height() <= 620
        window.table.xview_moveto(1)
        root.update()
        assert window.table.xview()[0] > 0
        displayed = [list(map(str, window.table.item(row, 'values'))) for row in window.table.get_children()]
        headers = [window.table.heading(column, 'text') for column in window.table['columns']]
        assert headers[0] == 'Batch ID' and {'Scan files', 'TIFF frames', 'Field values'} <= set(headers)
        # Export the loaded report even if either grid selection changes.
        panel.table.selection_set(ids[0])
        panel.update_selection()
        window.table.selection_set(ids[1])
        picker = 'datavalidation_app.monitor_sessions.filedialog.asksaveasfilename'
        with TemporaryDirectory(dir=ROOT / '.local/evidence') as folder:
            path = Path(folder) / 'statistics.csv'
            with patch(picker, return_value=''):
                window.export_button.invoke()
                assert not list(Path(folder).iterdir())
            with patch.object(monitor, 'statistics', side_effect=AssertionError('Export queried SQL')), patch(
                picker, return_value=str(path)
            ):
                window.export_button.invoke()
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    assert list(csv.reader(stream)) == [headers, *displayed]
                original_csv = path.read_bytes()
                window.export_button.invoke()
                assert path.read_bytes() == original_csv
                assert 'already exists' in window.export_feedback.cget('text')
            for directory in (ROOT / '.local/documents/1001', ROOT / '.local/legacy-validation' / ids[1],
                              ROOT / '.local/legacy-pdf'):
                protected = directory / f'statistics-{uuid4().hex}.csv'
                with patch(picker, return_value=str(protected)):
                    window.export_button.invoke()
                assert 'outside' in window.export_feedback.cget('text') and not protected.exists()
        assert fingerprint(ids, ROOT / '.local/documents/1001') == before
        print('PASS: statistics CSV matched the displayed snapshot, rejected protected paths and left SQL/files unchanged.', flush=True)
        window.close_button.invoke()
        panel.table.selection_set(ids[0])
        panel.update_selection()
        panel.statistics_button.invoke()
        root.update()
        assert panel.statistics_window.table.get_children() == (ids[0],)
        panel.statistics_window.table.focus_force()
        root.update()
        panel.statistics_window.event_generate('<Escape>')
        root.update()
        assert not panel.statistics_window.winfo_exists()
        assert fingerprint(ids, ROOT / '.local/documents/1001') == before
    finally:
        if root is not None:
            root.destroy()
        account('remove')
        assert fingerprint_source() == source
    print(f'PASS: {ids} statistics matched published fields/frames, checked permissions, and changed no SQL or files.')


if __name__ == '__main__':
    exercise()
