"""Verify the published Jet History view against isolated SQL/Jet data."""

from tkinter import Tk, ttk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    empty_id = LegacyWorkspace.create().batch_id
    print(f'Testing published Jet history on {batch_id} and {empty_id}.', flush=True)
    fixture = 'Test-MonitorBatchHistoryFixture.ps1'
    run_script(fixture, '-BatchId', batch_id, '-Case', 'Published')
    run_script(fixture, '-BatchId', empty_id, '-Case', 'Empty')
    workspace.open_batch(batch_id)
    root = Tk()
    try:
        run_script(fixture, '-BatchId', batch_id, '-Case', 'Working')
        monitor = LegacyMonitor()
        root.geometry('800x680')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)

        def show(selected):
            panel.batch_search.delete(0, 'end')
            panel.batch_search.insert(0, str(selected))
            panel.refresh()
            panel.table.selection_set(str(selected))
            panel.update_selection()
            root.update()
            assert panel.batch_history_button.instate(('!disabled',))
            assert panel.batch_history_button.winfo_width() == panel.batch_history_button.winfo_reqwidth()
            assert panel.sessions_button.winfo_width() == panel.sessions_button.winfo_reqwidth()
            panel.batch_history_button.invoke()
            root.update()
            window = panel.batch_history_window
            assert window.title().endswith(f'Batch {selected}')
            return window.winfo_children()[0].winfo_children()

        def rows(selected):
            table = next(widget for widget in show(selected) if isinstance(widget, ttk.Treeview))
            return [table.item(item, 'values') for item in table.get_children()]

        def stored():
            return fingerprint([batch_id, empty_id], ROOT / '.local/documents/1001')

        before = stored()
        assert rows(batch_id) == [
            ('Published review', '2026-12-08 09:15:22', 'Fixture station', 'Fixture reviewer'),
            ('Published intake', '2026-12-08 08:10:03', 'Fixture intake', 'Fixture intake user'),
        ]
        assert monitor.status_history(batch_id) == []
        assert any(widget.cget('text') == 'No history entries have been published for this batch.'
                   for widget in show(empty_id) if isinstance(widget, ttk.Label))
        assert stored() == before

        workspace.pause(batch_id)
        run_script(fixture, '-BatchId', empty_id, '-Case', 'NoTable')
        before = stored()
        assert rows(batch_id) == [('Working review', '2026-12-08 10:04:07', 'Review station', 'Working reviewer')]
        assert any(widget.cget('text') == 'The published database has no local History table.'
                   for widget in show(empty_id) if isinstance(widget, ttk.Label))
        assert monitor.batch_history(1001)['available']
        assert stored() == before
    finally:
        root.destroy()
        if workspace.request('published')['batch']['locked']:
            workspace.pause(batch_id)
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} displayed published Jet history before and after pause; '
          f'{empty_id} showed empty and missing-table states. '
          f'Browsing preserved {len(before["sql_tables"])} SQL entries and {len(before["files"])} files.')


if __name__ == '__main__':
    exercise()
