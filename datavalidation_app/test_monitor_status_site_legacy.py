"""Combined status/site acceptance and labeled standalone export failure evidence."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from reportlab.pdfgen.canvas import Canvas

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor, MonitorPanel, StatusDialog
from datavalidation_app.pdf_export import OUTPUT_ROOT, export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.test_monitor_explorer_legacy import ROOT, POWERSHELL, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_monitor_status_legacy import status_audit
from datavalidation_app.test_text_fields_legacy import expect_rejected


def exercise():
    protected = fingerprint_source()
    workspace = LegacyWorkspace.create()
    batch_id = workspace.batch_id
    print(f'Testing combined status/site and export outcomes on {batch_id}.', flush=True)
    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    prefix = 'rea_route_' + uuid4().hex[:12]
    passwords = {role: uuid4().hex for role in ('a', 'b', 'denied', 'router', 'scoped')}
    line_a, line_b = prefix+'-A', prefix+'-B'
    setup = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
             str(ROOT / 'scripts/Test-MonitorRoutingFixture.ps1'), '-Prefix', prefix]
    subprocess.run(setup, input=json.dumps(passwords), text=True, check=True, timeout=30)
    root = Tk()
    root.withdraw()
    outcomes = []
    try:
        monitor = LegacyMonitor()
        selected, = monitor.batches(batch_search=str(batch_id))['batches']
        monitor.route_batch(batch_id, line_a, prefix+'_a', selected['row_version'], *actor)
        panel = MonitorPanel(root, monitor)
        panel.batch_search.insert(0, str(batch_id))
        panel.status.set('READY')
        panel.refresh()
        panel.site_line_filter.current(panel.site_lines.index(line_a))
        panel.site_line_filter.event_generate('<<ComboboxSelected>>')
        root.update()
        assert panel.table.get_children() == (str(batch_id),)
        panel.table.selection_set(str(batch_id))
        panel.update_selection()

        class SubmitStatus(StatusDialog):
            def body(self, master):
                control = super().body(master)
                self.username.insert(0, actor[0])
                self.password.insert(0, actor[1])
                self.after(100, self.submit)
                return control

            def submit(self):
                self.validate()
                if 'PAUSED' in self.destinations:
                    self.status.set('PAUSED')
                    self.ok()
                else:
                    self.cancel()

        root.deiconify()
        root.update()
        with patch('datavalidation_app.monitor.StatusDialog', SubmitStatus):
            panel.batch_menu.invoke('Change status')
        assert not panel.table.get_children(), panel.note.cget('text')
        assert len(status_audit(batch_id)) == 1

        def check_filters(status):
            before = fingerprint([batch_id], ROOT / '.local/documents/1001')
            panel.status.set(status)
            panel.site_line_filter.current(panel.site_lines.index(line_a))
            panel.refresh()
            assert panel.table.get_children() == (str(batch_id),)
            for line in (line_b, ''):
                assert not monitor.batches(status, site_line=line, batch_search=str(batch_id))['batches']
            panel.site_line_filter.current(panel.site_lines.index(line_b))
            panel.site_line_filter.event_generate('<<ComboboxSelected>>')
            root.update()
            assert not panel.table.get_children()
            panel.site_line_filter.current(panel.site_lines.index(line_a))
            panel.site_line_filter.event_generate('<<ComboboxSelected>>')
            root.update()
            assert panel.table.get_children() == (str(batch_id),)
            panel.table.selection_set(str(batch_id))
            panel.update_selection()
            panel.explore_button.invoke()
            assert panel.explorer_window.winfo_exists()
            if status == 'EXPORTED':
                panel.batch_menu.invoke('Open export log')
                assert json.loads(panel.log_text.get('1.0', 'end-1c'))['batch_id'] == batch_id
            assert fingerprint([batch_id], ROOT / '.local/documents/1001') == before

        check_filters('PAUSED')
        expect_rejected(lambda: workspace.open_batch(batch_id), 'assigned fixture reviewer')
        login = {'username': prefix+'_a', 'password': passwords['a']}
        workspace.open_batch(batch_id, review_login=login)
        workspace.confirm(batch_id, 1, '1234')
        workspace.pause(batch_id)
        fresh = LegacyWorkspace(batch_id)
        fresh.open_batch(batch_id, review_login=login)
        assert fresh.request('read')['documents'][0]['value'] == '1234'
        fresh.confirm(batch_id, 2, '5678')
        fresh.finish(batch_id)
        check_filters('DONE')
        assert not monitor.batches('PAUSED', site_line=line_a, batch_search=str(batch_id))['batches']

        destination = OUTPUT_ROOT / str(batch_id)

        def state():
            snapshot = LegacyWorkspace(batch_id).request('published')
            assert not snapshot['batch']['locked']
            assert [doc['value'] for doc in snapshot['documents']] == ['1234', '5678']
            return snapshot['batch']['sql_state']

        def record(case, injected):
            outcomes.append({'case': case, 'injected_failure': injected, 'sql_status': state(),
                             'output_published': destination.exists(),
                             'observed_at_utc': datetime.now(timezone.utc).isoformat()})

        save = Canvas.save
        calls = 0

        def fail_second_pdf(canvas):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError('Injected second PDF write failure')
            return save(canvas)

        with patch.object(Canvas, 'save', fail_second_pdf):
            expect_rejected(lambda: export_batch(fresh), 'Could not export')
        assert not destination.exists() and state() == 'DONE'
        record('second_pdf_write_failed', True)

        request = fresh.request

        def fail_sql_record(action, **kwargs):
            if action == 'record-export':
                raise WorkflowError('Injected export status write failure')
            return request(action, **kwargs)

        with patch.object(fresh, 'request', side_effect=fail_sql_record):
            expect_rejected(lambda: export_batch(fresh), 'SQL did not mark')
        assert destination.is_dir() and state() == 'DONE'
        record('status_commit_failed_after_publication', True)
        hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in destination.iterdir()}
        export_batch(fresh)
        assert state() == 'EXPORTED'
        assert {p.name: sha256(p.read_bytes()).hexdigest() for p in destination.iterdir()} == hashes
        record('retry_verified_existing_set', False)
        assert len(list(destination.glob('*.pdf'))) == 2
        check_filters('EXPORTED')
        assert not monitor.batches('DONE', site_line=line_a, batch_search=str(batch_id))['batches']
        assert len(status_audit(batch_id)) == 1
    finally:
        root.destroy()
        subprocess.run([*setup, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == protected
    report = {'passed': True, 'batch': batch_id, 'source_unchanged': True,
              'manual_status_audit_count': 1, 'outcomes': outcomes,
              'scope': 'Standalone fixture export function; no vendor scheduler or dispatcher executed.'}
    (ROOT / '.local/evidence/status-site-export-test.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    exercise()
