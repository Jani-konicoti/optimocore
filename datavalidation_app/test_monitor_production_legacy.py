"""Check the read-only production batch detail against stored counts and activity."""

import subprocess
from tkinter import Tk
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    source = fingerprint_source()
    batch_id = LegacyWorkspace.create(grouped=True).batch_id
    key = str(batch_id)
    monitor = LegacyMonitor()
    selected, = monitor.batches(batch_search=key)['batches']
    seed = ('Test-MonitorProductionFixture.ps1', '-BatchId', key)
    username = 'rea_stat_' + uuid4().hex[:12]
    password = uuid4().hex
    account = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
               str(ROOT / 'scripts/Test-MonitorStatisticsFixture.ps1'), '-Username', username]
    inputs = ROOT / '.local/documents/1001'
    try:
        run_script(*seed)
        login = {'username': username, 'password': password}
        for scope in ('user', 'profile'):
            subprocess.run([*account, '-DenyProduction', scope], input=password, text=True, check=True, timeout=30)
            before_denial = fingerprint([batch_id], inputs)
            expect_rejected(lambda: monitor.production(review_login=login), 'production permission')
            assert fingerprint([batch_id], inputs) == before_denial
        baseline = fingerprint([batch_id], inputs)
        criteria = dict(client=selected['client'], job=selected['job'], status='READY',
                        date_from='2001-12-19', date_to='2001-12-19')
        rows = monitor.production(**criteria)
        row, = [entry for entry in rows if entry['id'] == key]
        counts = selected['documents'], selected['pages'], selected['images']
        assert tuple(row[column] for column in ('documents', 'files', 'images')) == counts
        for date in ('2001-12-20', '2001-12-21'):
            assert all(entry['id'] != key for entry in monitor.production(date_from=date, date_to=date))
        for field in ('client', 'job', 'line', 'status'):
            assert all(entry['id'] != key for entry in monitor.production(**(criteria | {field: '<missing>'})))
        expect_rejected(lambda: monitor.production(date_from='2001-02-30'), 'YYYY-MM-DD')
        expect_rejected(lambda: monitor.production(date_from='2001-12-20', date_to='2001-12-19'), 'first production date')
        root = Tk()
        try:
            root.geometry('900x620')
            panel = MonitorPanel(root, monitor)
            panel.pack(fill='both', expand=True)
            production = panel.produzione_tab
            panel.tabs.select(production)
            root.update()
            for field, value in criteria.items():
                production.filters[field].insert(0, value)
            panel.view_menu.invoke('Aggiorna')
            assert production.table.exists(key), production.note.cget('text')
            assert tuple(int(production.table.set(key, c)) for c in ('documents', 'files', 'images')) == counts
            assert production.note.cget('text').startswith(f'Batch {len(rows)}')
            assert panel.menubar.entrycget('Batch', 'state') == 'disabled'
            assert panel.tools_menu.entrycget('Esporta in CSV', 'state') == 'disabled'
        finally:
            root.destroy()
        assert fingerprint([batch_id], inputs) == baseline
    finally:
        subprocess.run([*account, '-Mode', 'remove'], check=True, timeout=30)
        run_script(*seed, '-Remove')
    assert fingerprint_source() == source
    print(f'PASS: Produzione matched stored counts, filters and permissions on {batch_id}. Source 1001 matched.')


if __name__ == '__main__':
    exercise()
