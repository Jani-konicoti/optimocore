"""Verify the read-only Monitor site / line filter against disposable batches."""

import json
import subprocess
from datetime import datetime
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.test_monitor_explorer_legacy import ROOT, POWERSHELL, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source


def exercise():
    source = fingerprint_source()
    monitor = LegacyMonitor()
    workspaces = [LegacyWorkspace.create() for _ in range(5)]
    ids = [str(workspace.batch_id) for workspace in workspaces]
    exported = workspaces[0]
    exported.open_batch(exported.batch_id)
    exported.confirm(exported.batch_id, 1, '1234')
    exported.confirm(exported.batch_id, 2, '5678')
    exported.finish(exported.batch_id)
    export_batch(exported)

    prefix = 'rea_route_' + uuid4().hex[:12]
    line_a, line_b = prefix + '-A', prefix + '-B'
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    passwords = {role: uuid4().hex for role in ('a', 'b', 'denied', 'router', 'scoped')}
    setup = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
             str(ROOT / 'scripts/Test-MonitorRoutingFixture.ps1'), '-Prefix', prefix]
    subprocess.run(setup, input=json.dumps(passwords), text=True, check=True, timeout=30)
    try:
        for batch_id, line in zip(ids[:4], (line_a, line_a, line_a, line_b), strict=True):
            selected, = monitor.batches(batch_search=batch_id)['batches']
            assert monitor.route_batch(batch_id, line, '', selected['row_version'], *actor)['changed']
        print(f'Testing Monitor site / line filters on {", ".join(ids)}.', flush=True)
        inputs = ROOT / '.local/documents/1001'
        before = fingerprint(ids, inputs)
        catalog = monitor.batches(page_size=1)['site_lines']
        assert line_a in catalog and line_b in catalog
        assert {str(row['id']) for row in monitor.batches(site_line=line_a)['batches']} == set(ids[:3])
        assert [str(row['id']) for row in monitor.batches(site_line=line_b)['batches']] == [ids[3]]
        assert monitor.batches(site_line=prefix)['batches'] == []
        assert monitor.batches(site_line="' OR 1=1--")['batches'] == []
        assert len(monitor.batches(site_line='', batch_search=ids[4])['batches']) == 1
        assert monitor.batches(site_line='', batch_search=ids[0])['batches'] == []

        root = Tk()
        root.geometry('900x620')
        try:
            panel = MonitorPanel(root, monitor)
            panel.pack(fill='both', expand=True)
            root.update()

            def choose_site(index):
                panel.site_line_filter.current(index)
                panel.site_line_filter.event_generate('<<ComboboxSelected>>')
                root.update()

            panel.page_size_selector.set('2')
            choose_site(panel.site_lines.index(line_a))
            ordered = sorted(ids[:3])
            assert list(panel.table.get_children()) == ordered[:2]
            panel.next_page.invoke()
            assert panel.page == 2 and list(panel.table.get_children()) == ordered[2:]
            panel.toggle_batch_sort()
            assert panel.page == 1 and list(panel.table.get_children()) == ordered[:0:-1]
            panel.next_page.invoke()
            choose_site(panel.site_lines.index(line_b))
            assert panel.page == 1 and panel.table.get_children() == (ids[3],)
            assert line_a in panel.site_lines and line_b in panel.site_lines

            panel.batch_search.insert(0, ids[4])
            choose_site(1)
            assert panel.table.get_children() == (ids[4],)
            panel.clear_filters()
            assert panel.site_line_filter.current() == 0 and panel.page == 1
            assert panel.applied_filters['site_line'] is None and not panel.batch_search.get()

            selected, = monitor.batches('EXPORTED', batch_search=ids[0])['batches']
            panel.status.set('EXPORTED')
            panel.batch_search.insert(0, ids[0][2:])
            panel.client_filter.set(selected['client'])
            panel.job_filter.set(selected['job'])
            exported_day = datetime.strptime(selected['export_date'], '%d/%m/%Y %H:%M').date().isoformat()
            panel.date_from.insert(0, exported_day)
            panel.date_to.insert(0, exported_day)
            choose_site(panel.site_lines.index(line_b))
            assert not panel.table.get_children()
            choose_site(panel.site_lines.index(line_a))
            assert panel.table.get_children() == (ids[0],)
            root.update()
            x, y, width, _ = panel.table.bbox(ids[0], 'client')
            with patch.object(panel.batch_context, 'tk_popup') as popup:
                panel.table.event_generate('<Button-3>', x=x + width // 2, y=y + 3)
                assert panel.table.selection() == (ids[0],)
                edge = next(rule for rule in panel.grid_rules.widgets if rule.winfo_width() == 1)
                edge.event_generate('<Button-3>', x=0, y=3)
                panel.table.focus_force()
                root.update()
                panel.table.event_generate('<Shift-F10>')
                panel.table.event_generate('<App>')
                assert popup.call_count == 4
            for command in ('Cancella', 'Unisci', 'Esporta', 'Invia email'):
                assert panel.batch_context.entrycget(command, 'state') == 'disabled'
            assert panel.batch_context.entrycget('Apri cartella', 'state') == 'normal'
            with patch('datavalidation_app.monitor.os.startfile') as open_file:
                panel.batch_context.invoke('Apri cartella')
                panel.populate_batch_views()
                panel.batch_views.invoke('document-0001.pdf')
                assert open_file.call_args_list[0].args == (ROOT / '.local/legacy-validation' / ids[0], 'open')
                assert open_file.call_args_list[1].args == (ROOT / '.local/legacy-pdf' / ids[0] / 'document-0001.pdf', 'open')
                assert open_file.call_count == 2
            panel.batch_menu.invoke('Apri log export')
            assert str(json.loads(panel.log_text.get('1.0', 'end-1c'))['batch_id']) == ids[0]
            panel.explore_button.invoke()
            assert panel.explorer_window.winfo_exists() and ids[0] in panel.explorer_window.title()
            choose_site(panel.site_lines.index(line_b))
            assert not panel.table.selection() and panel.explore_button.instate(('disabled',))
        finally:
            root.destroy()
        assert fingerprint(ids, inputs) == before, 'Browsing changed SQL or fixture files.'
    finally:
        subprocess.run([*setup, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == source
    report = {'batches': ids, 'sql_entries': len(before['sql_tables']), 'files': len(before['files']),
              'source_unchanged': True, 'passed': True}
    (ROOT / '.local/evidence/monitor-site-filter-test.json').write_text(json.dumps(report), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    exercise()
