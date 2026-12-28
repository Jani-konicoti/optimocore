"""Authorized site/line routing and review acquisition on disposable SQL/Jet data."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, RoutingDialog, ReviewLoginDialog
from datavalidation_app.test_monitor_explorer_legacy import ROOT, POWERSHELL, run_script
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing Monitor site/line routing on {batch_id}.', flush=True)
    folder = ROOT / '.local/legacy-validation' / str(batch_id)
    files = {p: sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.is_file()}
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    prefix = 'rea_route_' + uuid4().hex[:12]
    passwords = {role: uuid4().hex for role in ('a', 'b', 'denied', 'router', 'scoped')}
    line_a, line_b = prefix + '-A', prefix + '-B'
    user_a, user_b = prefix + '_a', prefix + '_b'
    setup = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
             str(ROOT / 'scripts/Test-MonitorRoutingFixture.ps1'), '-Prefix', prefix]
    subprocess.run(setup, input=json.dumps(passwords), text=True, check=True, timeout=30)
    root = Tk()
    root.withdraw()
    try:
        monitor = LegacyMonitor()

        def row():
            return monitor.batches(batch_search=str(batch_id))['batches'][0]

        def route(line, user, selected=None, account=actor):
            return monitor.route_batch(batch_id, line, user, (selected or row())['row_version'], *account)

        options = monitor.routing_options(batch_id)
        assert line_a in options['lines'] and line_b in options['lines']
        assert user_a in options['reviewers'][line_a] and user_b not in options['reviewers'][line_a]
        original = row()
        expect_rejected(lambda: route(line_b, '', account=(prefix+'_scoped', passwords['scoped'])), 'routing permission')
        expect_rejected(lambda: route(line_a, '', account=(prefix+'_denied', passwords['denied'])), 'routing permission')
        expect_rejected(lambda: route(line_a, user_a, account=(prefix+'_router', passwords['router'])), 'assignment permission')
        expect_rejected(lambda: route(prefix+'-unknown', ''), 'configured site/line')
        expect_rejected(lambda: route(line_a, user_b), 'eligible reviewer')
        expect_rejected(lambda: route("x'; UPDATE Batches SET Priority=9;--", ''), 'configured site/line')
        expect_rejected(lambda: monitor.route_batch(1001, line_a, '', original['row_version'], *actor), 'disposable')
        assert row() == original

        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.refresh()
        panel.table.selection_set(str(batch_id))
        panel.update_selection()
        assert str(panel.batch_menu.entrycget('Assegna sede/linea', 'state')) != 'disabled'

        class SubmitRoute(RoutingDialog):
            def body(self, master):
                control = super().body(master)
                self.site_line.set(line_a)
                self.update_reviewers()
                assert user_b not in self.assignee['values']
                self.assignee.set(user_a)
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(100, self.ok)
                return control

        root.deiconify()
        root.update()
        with patch('datavalidation_app.monitor.RoutingDialog', SubmitRoute):
            panel.batch_menu.invoke('Assegna sede/linea')
        assigned = row()
        assert (assigned['site_line'], assigned['assignee'], assigned['sql_status']) == (line_a, user_a, 'READY')
        assert panel.table.set(str(batch_id), 'site_line') == line_a
        assert {p: sha256(p.read_bytes()).hexdigest() for p in files} == files
        assert route(line_a, user_a)['changed'] is False
        assert route(line_a, user_a, account=(prefix+'_scoped', passwords['scoped']))['changed'] is False
        expect_rejected(lambda: route(line_b, user_b, original), 'changed')
        expect_rejected(lambda: workspace.open_batch(batch_id, review_login={'username': user_b, 'password': passwords['b']}), 'assigned fixture reviewer')

        class SubmitLogin(ReviewLoginDialog):
            def body(self, master):
                control = super().body(master)
                self.password.insert(0, passwords['a'])
                self.after(100, self.ok)
                return control

        app = ValidationApp(root, workspace, legacy=True)
        with patch('datavalidation_app.ui.ReviewLoginDialog', SubmitLogin):
            app.open_batch()
        assert app.active
        expect_rejected(lambda: route(line_b, user_b), 'locked')
        workspace.confirm(batch_id, 1, '1234')
        workspace.pause(batch_id)
        assert row()['site_line'] == line_a

        # Leave assignment at the site level: wrong-site credentials still cannot acquire it.
        route(line_b, '')
        assert user_a not in monitor.reviewers(batch_id) and user_b in monitor.reviewers(batch_id)
        second = LegacyWorkspace(batch_id)
        expect_rejected(lambda: second.open_batch(batch_id, review_login={'username': user_a, 'password': passwords['a']}), 'eligible fixture reviewer')
        class SubmitSiteLogin(ReviewLoginDialog):
            def body(self, master):
                control = super().body(master)
                assert self.username.instate(('!readonly',))
                self.username.insert(0, user_b)
                self.password.insert(0, passwords['b'])
                self.after(100, self.ok)
                return control

        site_app = ValidationApp(root, second, legacy=True)
        with patch('datavalidation_app.ui.ReviewLoginDialog', SubmitSiteLogin):
            site_app.open_batch()
        assert site_app.active
        assert second.request('read')['documents'][0]['value'] == '1234'
        second.confirm(batch_id, 2, '5678')
        second.pause(batch_id)
        # Routing-only actors can clear the site while preserving an empty user assignment.
        route('', '', account=(prefix+'_router', passwords['router']))
        second.open_batch(batch_id)
        second.finish(batch_id)
        assert row()['sql_status'] == 'DONE' and row()['site_line'] == ''
        assert [d['value'] for d in LegacyWorkspace(batch_id).request('published')['documents']] == ['1234', '5678']
        tables = json.loads(run_script('Read-MonitorFingerprint.ps1'))
        events = [e for e in json.loads(tables['dbo.Operations'] or '[]')
                  if e['IDBatch'] == str(batch_id) and e['Activity'] == 'ASSEGNA BATCH']
        assert len(events) == 3
        assert all('Site/line:' in e['Notes'] for e in events)
        assert [e['UserName'] for e in sorted(events, key=lambda e: e['IDOperation'])] == [actor[0], actor[0], prefix+'_router']
        Path('.local/evidence/monitor-routing-results.json').write_text(json.dumps({
            'passed': True, 'batch': batch_id, 'audit_events': 3, 'final_state': 'DONE',
            'source_unchanged': fingerprint_source() == protected}, indent=2), encoding='utf-8')
    finally:
        root.destroy()
        subprocess.run([*setup, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    print(f'PASS: {batch_id} routed, reviewer-checked, paused/reopened, cleared and completed with three audit events.')


if __name__ == '__main__':
    exercise()
