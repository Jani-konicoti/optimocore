"""Verify read-only Monitor CSV export across pages on the local SQL/Jet fixture."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.ui import ValidationApp
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


def export(panel, path):
    with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
        panel.batch_export_button.invoke()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.reader(stream))


def sql_counts(prefix):
    return {row['id']: (row['documents'], row['pages'], row['images'])
            for row in json.loads(run_script('Read-MonitorCounts.ps1', '-IdPrefix', str(prefix)))}


def check_grid_counts(panel, ids, counts):
    seen = []
    while True:
        for batch_id in panel.table.get_children():
            assert tuple(int(panel.table.set(batch_id, key)) for key in ('documents', 'pages', 'images')) == counts[batch_id]
            seen.append(batch_id)
        if panel.next_page.instate(('disabled',)):
            break
        panel.next_page.invoke()
    assert seen == ids, seen


def check_published_split():
    import hashlib
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = str(workspace.batch_id)
    before = sql_counts(batch_id)[batch_id]
    assert before == (2, 3, 3), before
    folder = ROOT / '.local/legacy-validation' / batch_id
    scans = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob('*.tif')}
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_batch()
        app.show_scan_page(1)
        assert app.split_button.instate(('!disabled',))
        app.split_button.invoke()
        assert len(app.records) == 3
        assert sql_counts(batch_id)[batch_id] == before, 'An unpublished split changed SQL counts.'
        app.pause()
        after = sql_counts(batch_id)[batch_id]
        assert after == (3, 3, 3), after
        from datavalidation_app.monitor_counts import count_comparison
        stored, calculated = count_comparison(LegacyMonitor().batch_snapshot(batch_id))
        assert stored == calculated == {'documents': 3, 'pages': 3, 'images': 3}
        assert len(LegacyWorkspace(int(batch_id)).request('published')['documents']) == 3
        baseline = fingerprint([batch_id], ROOT / '.local/documents/1001')
        panel = MonitorPanel(root, LegacyMonitor())
        panel.batch_search.insert(0, batch_id)
        panel.refresh()
        assert panel.table.get_children() == (batch_id,)
        assert panel.table.set(batch_id, 'note') == ''
        check_grid_counts(panel, [batch_id], {batch_id: after})
        panel.table.selection_set(batch_id)
        panel.update_selection()
        assert panel.batch_menu.entrycget('Compare published counts', 'state') == 'normal'
        with patch('datavalidation_app.monitor.messagebox.showinfo') as display:
            panel.batch_menu.invoke('Compare published counts')
        assert 'Counts match.' in display.call_args.args[1]
        assert fingerprint([batch_id], ROOT / '.local/documents/1001') == baseline
        with TemporaryDirectory(dir=ROOT / '.local/evidence') as directory:
            result = export(panel, Path(directory) / 'split.csv')
            assert tuple(map(int, result[1][5:8])) == after
        assert fingerprint([batch_id], ROOT / '.local/documents/1001') == baseline
        assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob('*.tif')} == scans
        (ROOT / '.local/evidence/monitor-counts.json').write_text(json.dumps({
            'batch_id': int(batch_id), 'before': before, 'after': after,
            'published_state': 'PAUSED', 'scans_unchanged': True, 'readonly_grid_csv': True,
        }, indent=2), encoding='utf-8')
        print(f'PASS: grouped batch {batch_id} published split {before} -> {after}; grid/CSV matched SQL.', flush=True)
    finally:
        root.destroy()


def exercise():
    source = fingerprint_source()
    inputs = ROOT / '.local/documents/1001'
    baseline = fingerprint([], inputs)
    tag = 'REA-CSV-' + uuid4().hex[:12]
    prefix = str(1_000_000 + uuid4().int % 9_000_000)
    ids = [f'{prefix}{index}' for index in range(1, 10)]
    setup = 'Test-MonitorBatchExportFixture.ps1'
    arguments = ('-Tag', tag, '-IdPrefix', prefix)
    evidence = ROOT / '.local/evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    print('Testing filtered CSV export with five matching batches across three pages.', flush=True)
    try:
        run_script(setup, *arguments)
        seeded = fingerprint(ids, inputs)
        counts = sql_counts(prefix)
        assert len(counts) == 9
        with TemporaryDirectory(dir=evidence) as folder:
            root = Tk()
            try:
                root.geometry('900x620')
                panel = MonitorPanel(root, LegacyMonitor())
                panel.pack(fill='both', expand=True)
                root.update()
                assert panel.batch_export_button.winfo_ismapped()
                assert panel.batch_export_button.winfo_width() == panel.batch_export_button.winfo_reqwidth()

                panel.status.set('READY')
                panel.client_filter.set('CSV fixture')
                panel.job_filter.set(tag)
                panel.site_line_filter.current(1)
                panel.batch_search.insert(0, prefix)
                panel.date_from.insert(0, '2024-01-10')
                panel.date_to.insert(0, '2024-01-11')
                panel.page_size_selector.set('2')
                panel.refresh()
                assert panel.table.get_children() == tuple(ids[:2]), panel.note.cget('text')
                assert panel.table.set(ids[0], 'note') == tag
                root.update()
                filter_controls = (panel.client_filter, panel.job_filter, panel.status_filter,
                                   panel.site_line_filter, panel.batch_search, panel.date_from, panel.date_to)
                assert len({control.winfo_rooty() for control in filter_controls}) == 1
                for control in filter_controls:
                    assert control.winfo_viewable() and control.winfo_width() >= control.winfo_reqwidth()
                    assert control.winfo_rootx() + control.winfo_width() <= root.winfo_rootx() + 900
                for column in ('status', 'priority', 'documents', 'pages', 'images'):
                    x, _, width, _ = panel.table.bbox(ids[0], column)
                    assert x >= 0 and x + width <= panel.table.winfo_width(), column
                assert panel.tools_menu.index('Sessions') is not None
                assert panel.tools_menu.index('Storici') is not None
                assert panel.selection_totals.cget('text') == 'Select batches to see totals'
                panel.table.selection_set(ids[:2])
                root.update()
                documents, pages, images = map(sum, zip(counts[ids[0]], counts[ids[1]], strict=True))
                totals = f'2 batches selected · {documents} documents · {pages} pages · {images} images'
                assert panel.selection_totals.cget('text') == totals
                assert panel.selection_totals.winfo_width() == panel.selection_totals.winfo_reqwidth()
                assert panel.explore_button.instate(('disabled',))
                for action in ('Open export log', 'Inspect job', 'Status history', 'Batch history',
                               'Change priority', 'Change status', 'Unlock batch', 'Assign reviewer', 'Assign site/line'):
                    assert str(panel.batch_menu.entrycget(action, 'state')) == 'disabled'
                with patch.object(panel.monitor, 'batch_snapshot') as snapshot:
                    panel.explore_batch()
                    snapshot.assert_not_called()
                panel.refresh()
                assert set(panel.table.selection()) == set(ids[:2])
                assert panel.selection_totals.cget('text') == totals
                check_grid_counts(panel, ids[:5], counts)
                assert panel.page == 3 and panel.table.get_children() == (ids[4],)
                assert not panel.table.selection()
                assert panel.selection_totals.cget('text') == 'Select batches to see totals'
                panel.table.selection_set(ids[4])
                root.update()
                documents, pages, images = counts[ids[4]]
                assert panel.selection_totals.cget('text') == (
                    f'1 batch selected · {documents} documents · {pages} pages · {images} images')
                assert panel.explore_button.instate(('!disabled',))
                assert str(panel.batch_menu.entrycget('Inspect job', 'state')) == 'normal'
                priority_state = 'normal' if panel.visible_batches[ids[4]]['priority_available'] else 'disabled'
                assert str(panel.batch_menu.entrycget('Change priority', 'state')) == priority_state
                panel.job_filter.set('Unapplied edit')

                directory = Path(folder)
                headers = ['Batch ID', 'Name', 'Client', 'Job', 'SQL status', 'Documents', 'Pages', 'Images', 'Priority',
                           'Assigned reviewer', 'Site / line']
                ascending = export(panel, directory / 'ascending.csv')
                assert ascending[0] == [*headers, 'Insertion date']
                assert [row[0] for row in ascending[1:]] == ids[:5]
                assert ascending[1] == [ids[0], "'=Example", 'CSV fixture', tag, 'READY', *map(str, counts[ids[0]]), '1', '', '', '2024-01-10']
                assert ascending[2] == [ids[1], 'Note, with comma', 'CSV fixture', tag, 'READY', *map(str, counts[ids[1]]), '2',
                                        'Reviewer', '', '2024-01-10']
                for record in ascending[1:]:
                    assert tuple(map(int, record[5:8])) == counts[record[0]]
                assert ascending[5][-1] == '2024-01-11'
                assert panel.note.cget('text') == 'Batches exported: 5'

                panel.job_filter.set(tag)
                panel.toggle_batch_sort()
                assert panel.page == 1 and panel.table.get_children() == tuple(ids[4:2:-1])
                check_grid_counts(panel, list(reversed(ids[:5])), counts)
                assert export(panel, directory / 'descending.csv') == [ascending[0], *reversed(ascending[1:])]

                panel.status.set('EXPORTED')
                panel.refresh()
                assert panel.table.get_children() == (ids[7],)
                assert export(panel, directory / 'exported.csv') == [
                    [*headers, 'Export date'], [ids[7], 'Exported', 'CSV fixture', tag, 'EXPORTED',
                                               *map(str, counts[ids[7]]), '0', '', '', '2024-01-10']]
                panel.job_filter.set('No matching job')
                panel.refresh()
                assert not panel.table.get_children() and panel.batch_export_button.instate(('disabled',))
                assert panel.selection_totals.cget('text') == 'Select batches to see totals'
            finally:
                root.destroy()
        assert fingerprint(ids, inputs) == seeded, 'Totals or export changed fixture SQL or files.'
    finally:
        run_script(setup, *arguments, '-Remove')
    assert fingerprint([], inputs) == baseline, 'Fixture cleanup changed persisted data.'
    check_published_split()
    assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print('Passed selected totals, both sort directions, paging, applied filters, date columns and source 1001 integrity.')


if __name__ == '__main__':
    exercise()
