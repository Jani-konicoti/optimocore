"""Exercise the read-only Postazioni and Utenti views on the marked fixture."""

from tkinter import Tk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    key = str(batch_id)
    monitor = LegacyMonitor()
    assert not any(str(row['id']) == key for row in monitor.stations())
    assert not any(str(row['id']) == key for row in monitor.users())

    inputs = ROOT / '.local/documents/1001'
    root = Tk()
    try:
        root.geometry('900x620')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        stations = panel.postazioni_tab
        users = panel.utenti_tab
        seed = ('Test-MonitorLockViewsFixture.ps1', '-BatchId', key, '-Lock')
        try:
            for lock, shown, hidden in (('user', users, stations), ('station', stations, users)):
                run_script(*seed, lock)
                before = fingerprint([batch_id], inputs)
                for tab in (shown, hidden):
                    panel.tabs.select(tab)
                    root.update()
                    tab.refresh_button.invoke()
                assert shown.table.exists(key), shown.note.cget('text')
                assert not hidden.table.exists(key)
                assert fingerprint([batch_id], inputs) == before
        finally:
            run_script(*seed, 'clear')

        workspace.open_batch(batch_id)
        try:
            before = fingerprint([batch_id], inputs)
            selected, = monitor.batches(batch_search=key)['batches']
            panel.tabs.select(panel.postazioni_tab)
            root.update()
            assert stations.table.exists(key), stations.note.cget('text')
            assert stations.table.set(key, 'station') == selected['lock_station']
            assert stations.table.set(key, 'reviewer') == selected['lock_user']
            assert stations.table.set(key, 'status') == selected['sql_status']
            assert stations.refresh_button.winfo_viewable()
            assert panel.menubar.entrycget('Batch', 'state') == 'disabled'
            stations.refresh_button.invoke()
            panel.tabs.select(users)
            root.update()
            assert users.table.exists(key), users.note.cget('text')
            assert users.table.cget('columns')[0] == 'reviewer'
            assert users.table.set(key, 'reviewer') == selected['lock_user']
            assert users.table.set(key, 'station') == selected['lock_station']
            assert panel.menubar.entrycget('Batch', 'state') == 'disabled'
            assert panel.tools_menu.entrycget('Esporta in CSV', 'state') == 'disabled'
            assert fingerprint([batch_id], inputs) == before
        finally:
            workspace.pause(batch_id)

        assert users.table.exists(key), 'The user snapshot refreshed without an operator action.'
        users.refresh_button.focus_force()
        root.update()
        users.refresh_button.event_generate('<F5>')
        root.update()
        assert not users.table.exists(key)
        panel.tabs.select(stations)
        root.update()
        assert not stations.table.exists(key)
        panel.tabs.select(panel.batches_tab)
        root.update()
        assert panel.menubar.entrycget('Batch', 'state') == 'normal'
    finally:
        root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: Postazioni and Utenti distinguished single locks on {batch_id} and cleared both after pause and refresh.')


if __name__ == '__main__':
    exercise()
