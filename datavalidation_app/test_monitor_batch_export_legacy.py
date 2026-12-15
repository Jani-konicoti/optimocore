"""Verify read-only Monitor CSV export across pages on the local SQL/Jet fixture."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


def export(panel, path):
    with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
        panel.batch_export_button.invoke()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.reader(stream))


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
        with TemporaryDirectory(dir=evidence) as folder:
            root = Tk()
            try:
                root.geometry('800x680')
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
                panel.next_page.invoke()
                assert panel.page == 2 and panel.table.get_children() == tuple(ids[2:4])
                panel.next_page.invoke()
                assert panel.page == 3 and panel.table.get_children() == (ids[4],)
                panel.table.selection_set(ids[4])
                panel.job_filter.set('Unapplied edit')

                directory = Path(folder)
                headers = ['Batch ID', 'Name', 'Client', 'Job', 'SQL status', 'Priority',
                           'Assigned reviewer', 'Site / line']
                ascending = export(panel, directory / 'ascending.csv')
                assert ascending[0] == [*headers, 'Insertion date']
                assert [row[0] for row in ascending[1:]] == ids[:5]
                assert ascending[1] == [ids[0], "'=Example", 'CSV fixture', tag, 'READY', '1', '', '', '2024-01-10']
                assert ascending[2] == [ids[1], 'Note, with comma', 'CSV fixture', tag, 'READY', '2',
                                        'Reviewer', '', '2024-01-10']
                assert ascending[5][-1] == '2024-01-11'
                assert panel.note.cget('text') == 'Batches exported: 5'

                panel.job_filter.set(tag)
                panel.toggle_batch_sort()
                assert panel.page == 1 and panel.table.get_children() == tuple(ids[4:2:-1])
                assert export(panel, directory / 'descending.csv') == [ascending[0], *reversed(ascending[1:])]

                panel.status.set('EXPORTED')
                panel.refresh()
                assert panel.table.get_children() == (ids[7],)
                assert export(panel, directory / 'exported.csv') == [
                    [*headers, 'Export date'], [ids[7], 'Exported', 'CSV fixture', tag, 'EXPORTED',
                                               '0', '', '', '2024-01-10']]
                panel.job_filter.set('No matching job')
                panel.refresh()
                assert not panel.table.get_children() and panel.batch_export_button.instate(('disabled',))
            finally:
                root.destroy()
        assert fingerprint(ids, inputs) == seeded, 'Export changed fixture SQL or files.'
    finally:
        run_script(setup, *arguments, '-Remove')
    assert fingerprint([], inputs) == baseline, 'Fixture cleanup changed persisted data.'
    assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print('Passed both sort directions, all three pages, applied filters, both date columns and source 1001 integrity.')


if __name__ == '__main__':
    exercise()
