"""Exercise Storici's known archive source and CSV through the Monitor UI."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


def exercise():
    def stored():
        return fingerprint([], ROOT / '.local/documents/1001')

    source = fingerprint_source()
    baseline = stored()
    tag = f'rea_storici_{uuid4().hex[:12]}'
    fixture = 'Test-MonitorStoriciFixture.ps1'
    root = Tk()
    try:
        run_script(fixture, '-Tag', tag)
        before = stored()
        root.geometry('800x680')
        monitor = LegacyMonitor()
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        root.update()
        assert panel.tools_menu.index('Storici') is not None
        panel.tools_menu.invoke('Storici')
        view = panel.storici_view
        assert panel.tabs.select() == str(view)

        def search(**values):
            for key, value in values.items():
                entry = view.filters[key]
                entry.delete(0, 'end')
                entry.insert(0, value)
            view.search_button.invoke()
            root.update()
            return [view.table.item(item, 'values') for item in view.table.get_children()]

        all_tagged = search(username=tag)
        assert len(all_tagged) == 3 and all(row[:3] == ('REA-BATCH-001', 'CAMBIA PRIORITA', tag)
                                           for row in all_tagged)
        rows = search(date_from='2024-01-10', date_to='2024-01-11')
        first = ('REA-BATCH-001', 'CAMBIA PRIORITA', tag, '2024-01-10T00:00:00', 'Ready, reviewed')
        second = ('REA-BATCH-001', 'CAMBIA PRIORITA', tag, '2024-01-11T23:59:59', '=Pending')
        assert rows == [first, second]
        panel.tabs.select(panel.sessions_view)
        panel.tabs.select(view)
        assert view.filters['username'].get() == tag and len(view.table.get_children()) == 2
        assert len(monitor.storici(date_from='2024-01-12', username=tag)) == 1
        assert len(monitor.storici(date_to='2024-01-10', username=tag)) == 1

        with TemporaryDirectory(dir=ROOT / '.local/evidence') as folder:
            for selected in (False, True):
                if selected:
                    view.table.selection_set(view.table.get_children()[1])
                    root.update()
                path = Path(folder) / f'storici-{selected}.csv'
                with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
                    view.export_button.invoke()
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    header, *exported = list(csv.reader(stream))
                assert header == ['Batch ID', 'Activity', 'User', 'Recorded at (SQL time)', 'Status']
                escaped = (*second[:-1], "'=Pending")
                assert [tuple(row) for row in exported] == ([escaped] if selected else [first, escaped])

        assert not search(date_to='2024-02-30') and 'valid' in view.note.cget('text')
        assert view.export_button.instate(('disabled',))
        assert not search(date_to='2024-01-11', username=tag + '_missing')
        assert 'No archive entries' in view.note.cget('text')
        assert stored() == before
    finally:
        root.destroy()
        run_script(fixture, '-Tag', tag, '-Remove')
    assert stored() == baseline
    assert fingerprint_source() == source
    print(f'PASS: Storici filters and full/selected CSV; {len(before["sql_tables"])} SQL entries '
          f'and {len(before["files"])} source files unchanged.')


if __name__ == '__main__':
    exercise()
