"""Verify the Monitor status-history window against the isolated SQL audit."""

from datetime import datetime
import json
from tkinter import Tk, ttk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_monitor_status_legacy import status_audit


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    other_id = LegacyWorkspace.create().batch_id
    monitor = LegacyMonitor()
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']

    def version():
        selected, = monitor.batches(batch_search=str(batch_id))['batches']
        return selected['row_version']

    assert monitor.status_history(batch_id) == []
    assert monitor.set_priority(batch_id, 7, version(), *actor)['changed']
    for status in ('PAUSED', 'READY'):
        assert monitor.set_status(batch_id, status, version(), *actor)['changed']
    audit = sorted(status_audit(batch_id), key=lambda row: (row['TimeStampOp'], int(row['IDOperation'])), reverse=True)
    assert [(row['UserName'], row['Status'], row['Notes']) for row in audit] == [
        (actor[0], 'PAUSED', 'PAUSED -> READY'), (actor[0], 'READY', 'READY -> PAUSED')]
    expected = [(datetime.fromisoformat(row['TimeStampOp']), actor[0], old, new)
                for row, (old, new) in zip(audit, [('PAUSED', 'READY'), ('READY', 'PAUSED')])]

    workspace.open_batch(batch_id)
    root = Tk()
    try:
        root.geometry('800x680')
        panel = MonitorPanel(root, monitor)
        panel.pack(fill='both', expand=True)
        before = fingerprint([batch_id, other_id], ROOT / '.local/documents/1001')

        def show(selected):
            panel.batch_search.delete(0, 'end')
            panel.batch_search.insert(0, str(selected))
            panel.refresh()
            panel.table.selection_set(str(selected))
            panel.update_selection()
            root.update()
            assert panel.status_history_button.instate(('!disabled',))
            assert panel.status_history_button.winfo_width() == panel.status_history_button.winfo_reqwidth()
            panel.status_history_button.invoke()
            root.update()
            return panel.status_history_window.winfo_children()[0].winfo_children()

        table = next(widget for widget in show(batch_id) if isinstance(widget, ttk.Treeview))
        rows = [table.item(item, 'values') for item in table.get_children()]
        assert [(datetime.fromisoformat(stamp), user, old, new) for stamp, user, old, new in rows] == expected
        assert any(widget.cget('text') == 'No manual status changes recorded for this batch.'
                   for widget in show(other_id) if isinstance(widget, ttk.Label))
        assert fingerprint([batch_id, other_id], ROOT / '.local/documents/1001') == before
    finally:
        root.destroy()
        workspace.pause(batch_id)
    assert fingerprint_source() == source
    print(f'PASS: {batch_id} displayed two exact audit rows while locked; {other_id} was empty. '
          f'Browsing preserved {len(before["sql_tables"])} SQL entries and {len(before["files"])} files.')


if __name__ == '__main__':
    exercise()
