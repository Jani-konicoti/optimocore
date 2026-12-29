"""Exercise the read-only Postazioni view while DataValidation owns a fixture batch."""

from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    key = str(batch_id)
    monitor = LegacyMonitor()
    assert not any(str(row['id']) == key for row in monitor.stations())

    root = Tk()
    try:
        root.geometry('900x620')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        workspace.open_batch(batch_id)
        try:
            before = fingerprint([batch_id], ROOT / '.local/documents/1001')
            selected, = monitor.batches(batch_search=key)['batches']
            panel.tabs.select(panel.postazioni_tab)
            root.update()
            stations = panel.postazioni_tab
            assert stations.table.exists(key), stations.note.cget('text')
            assert stations.table.set(key, 'station') == selected['lock_station']
            assert stations.table.set(key, 'reviewer') == selected['lock_user']
            assert stations.table.set(key, 'status') == selected['sql_status']
            assert stations.refresh_button.winfo_viewable()
            assert panel.menubar.entrycget('Batch', 'state') == 'disabled'
            stations.refresh_button.invoke()
            assert fingerprint([batch_id], ROOT / '.local/documents/1001') == before
        finally:
            workspace.pause(batch_id)

        assert stations.table.exists(key), 'The station snapshot refreshed without an operator action.'
        panel.view_menu.invoke('Aggiorna')
        assert not stations.table.exists(key)
        panel.tabs.select(panel.batches_tab)
        root.update()
        assert panel.menubar.entrycget('Batch', 'state') == 'normal'
    finally:
        root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: Postazioni showed the station lock for {batch_id}, then cleared it after pause and refresh.')


if __name__ == '__main__':
    exercise()
