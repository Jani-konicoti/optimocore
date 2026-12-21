"""Exercise Monitor Sessions via Tk, SQL and the actual CSV writer."""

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
    source = fingerprint_source()
    tag = f'rea_session_{uuid4().hex[:12]}'
    run_script('Test-MonitorSessionsFixture.ps1', '-Tag', tag)
    root = Tk()
    try:
        root.geometry('800x680')
        panel = MonitorPanel(root, LegacyMonitor())
        panel.pack(fill='both', expand=True)
        before = fingerprint([], ROOT / '.local/documents/1001')
        root.update()
        assert panel.tools_menu.index('Sessions') is not None
        panel.tools_menu.invoke('Sessions')
        view = panel.sessions_view
        assert panel.tabs.select() == str(view)

        def search(**values):
            for key, value in values.items():
                view.filters[key].delete(0, 'end')
                view.filters[key].insert(0, value)
            view.search_button.invoke()
            root.update()
            return [view.table.item(item, 'values') for item in view.table.get_children()]

        rows = search(date_from='2024-01-10', date_to='2024-01-11', username=tag, line='Sessions A')
        assert rows == [
            ('Review, first', tag, '2024-01-10T08:00:00', '2024-01-10T08:08:00', 'Sessions A', '480'),
            ('=Second', tag, '2024-01-11T23:59:00', '', 'Sessions A', '0'),
        ]
        panel.tabs.select(panel.batches_tab)
        panel.tabs.select(view)
        assert view.filters['username'].get() == tag and len(view.table.get_children()) == 2
        with TemporaryDirectory(dir=ROOT / '.local/evidence') as folder:
            for selected in (False, True):
                if selected:
                    view.table.selection_set(view.table.get_children()[1])
                    root.update()
                path = Path(folder) / f'sessions-{selected}.csv'
                with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
                    view.export_button.invoke()
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    header, *exported = list(csv.reader(stream))
                assert header == ['Process', 'User', 'Start (SQL time)', 'End (SQL time)', 'Site / line', 'Seconds']
                second = ("'=Second", *rows[1][1:])
                assert [tuple(row) for row in exported] == ([second] if selected else [rows[0], second])
            existing = path.read_bytes()
            with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(path)):
                view.export_button.invoke()
            assert path.read_bytes() == existing and 'already exists' in view.note.cget('text')
        protected_path = ROOT / '.local/documents/1001' / f'{tag}.csv'
        with patch('datavalidation_app.monitor_sessions.filedialog.asksaveasfilename', return_value=str(protected_path)):
            view.export_button.invoke()
        assert not protected_path.exists() and 'protected' in view.note.cget('text')
        assert not search(date_to='2024-02-30') and 'valid' in view.note.cget('text')
        assert view.export_button.instate(('disabled',))
        assert not search(date_to='2024-01-11', line='Unknown line')
        assert 'No sessions' in view.note.cget('text')
        assert fingerprint([], ROOT / '.local/documents/1001') == before
    finally:
        root.destroy()
        run_script('Test-MonitorSessionsFixture.ps1', '-Tag', tag, '-Remove')
    assert fingerprint_source() == source
    print(f'PASS: Sessions filters and full/selected CSV; {len(before["sql_tables"])} SQL entries and '
          f'{len(before["files"])} source files unchanged.')


if __name__ == '__main__':
    exercise()
