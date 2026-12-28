"""Opt-in SQL/Jet/Tk checks for Monitor on the marked isolated fixture."""

from argparse import ArgumentParser
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from tkinter import Tk

from PIL import Image
from pypdf import PdfReader

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import ALL_CLIENTS, ALL_JOBS, ALL_STATUSES, LegacyMonitor, MonitorPanel
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.ui import ValidationApp
from monitor_app.__main__ import open_monitor

ROOT = Path(__file__).resolve().parents[1]


def view_action(panel, label):
    name = panel.menubar.entrycget('Visualizza', 'menu')
    panel.nametowidget(name).invoke(label)


def fingerprint_source():
    ps = Path(os.environ['WINDIR']) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([str(ps), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
                             str(ROOT / 'scripts/Read-MonitorSource.ps1')], capture_output=True,
                            text=True, check=True, timeout=35)
    return {'sql': json.loads(result.stdout), 'files': {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / '.local/documents/1001').iterdir() if path.suffix in ('.mdb', '.tif')
    }}


def exercise():
    before = fingerprint_source()
    workspace = LegacyWorkspace.create(hooks=True)
    batch_id = str(workspace.batch_id)
    print(f'Testing Monitor on isolated batch {batch_id}.', flush=True)
    root = Tk()
    root.withdraw()
    monitor_root = open_monitor()
    monitor_root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        assert not hasattr(app, 'monitor'), 'DataValidation must not embed Monitor'
        assert monitor_root.title() == 'Optimo Monitor'
        monitor, = (child for child in monitor_root.winfo_children() if isinstance(child, MonitorPanel))
        monitor.batch_search.insert(0, batch_id)
        view_action(monitor, 'Aggiorna')
        assert monitor.table.set(batch_id, 'status') == 'READY'
        assert monitor.table.set(batch_id, 'id') == batch_id
        assert monitor.table.set(batch_id, 'name') == 'Reference review'
        assert 'EXPORTED' in monitor.status_filter.cget('values')
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        monitor.batch_menu.invoke('Apri log export')
        assert f'No export log exists for batch {batch_id}' in monitor.note.cget('text')
        assert monitor.log_window is None

        app.open_button.invoke()
        assert app.active
        app.value.set('1234')
        app.confirm_button.invoke()
        app.next.invoke()
        app.value.set('5678')
        app.confirm_button.invoke()
        app.finish_button.invoke()
        assert not app.active

        monitor.status.set('DONE')
        view_action(monitor, 'Aggiorna')
        assert monitor.table.set(batch_id, 'status') == 'DONE'
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        app.export_button.invoke()
        assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
        view_action(monitor, 'Aggiorna')
        assert not monitor.table.exists(batch_id), 'Exported batch remained in DONE filter'
        assert not monitor.table.selection() and str(monitor.batch_menu.entrycget('Apri log export', 'state')) == 'disabled'
        monitor.status.set('EXPORTED')
        view_action(monitor, 'Aggiorna')
        assert monitor.table.set(batch_id, 'status') == 'EXPORTED'
        assert all(monitor.table.set(row, 'status') == 'EXPORTED' for row in monitor.table.get_children())
        monitor.table.selection_set(batch_id)
        monitor.update_selection()
        monitor.batch_menu.invoke('Apri log export')
        assert monitor.log_window is not None
        log = json.loads(monitor.log_text.get('1.0', 'end-1c'))
        assert str(log['batch_id']) == batch_id and len(log['documents']) == 2
        destination = OUTPUT_ROOT / batch_id
        published = workspace.request('published')
        assert published['batch']['sql_state'] == 'EXPORTED' and not published['batch']['locked']
        assert [d['value'] for d in published['documents']] == ['1234', '5678']
        for entry, document in zip(log['documents'], published['documents'], strict=True):
            pdf = destination / entry['pdf']
            assert entry['document'] == document['document']
            assert hashlib.sha256(pdf.read_bytes()).hexdigest() == entry['pdf_sha256']
            scan = Path(document['image'])
            assert hashlib.sha256(scan.read_bytes()).hexdigest() == entry['source_sha256']
            reader = PdfReader(pdf)
            with Image.open(scan) as image:
                assert len(reader.pages) == image.n_frames == entry['pages']
                for index, page in enumerate(reader.pages):
                    image.seek(index)
                    assert page.images[0].image.convert('RGB').tobytes() == image.convert('RGB').tobytes()
        monitor.log_window.destroy()
        monitor.status.set(ALL_STATUSES)
        view_action(monitor, 'Aggiorna')
        assert monitor.table.exists(batch_id)
        monitor.batch_search.delete(0, 'end')
        view_action(monitor, 'Aggiorna')
        assert monitor.table.exists('1001')
        monitor.status.set("DONE' OR 1=1--")
        view_action(monitor, 'Aggiorna')
        assert not monitor.table.get_children(), 'Status filter did not use equality parameters'
        assert monitor.found_label.cget('text') == 'Trovati 0'

        # Exercise the merge resolution: explicit configured process ID on this identity schema.
        custom = LegacyWorkspace.create(process_name='Monitor custom process',
                                        process_id=300000000 + secrets.randbelow(90000000),
                                        statuses=('Awaiting review', 'Reviewing', 'Review paused', 'Ready for export'))
        assert custom.batches()[0]['process_id'] == custom.process_id != custom.batch_id
        monitor.status.set('Awaiting review')
        monitor.batch_search.insert(0, str(custom.batch_id))
        view_action(monitor, 'Aggiorna')
        assert monitor.table.set(str(custom.batch_id), 'status') == 'Awaiting review'
        assert fingerprint_source() == before, 'Source batch 1001 or its scans/data changed'
        report = {'passed': True, 'batch': workspace.batch_id, 'custom_process_batch': custom.batch_id,
                  'source_unchanged': True, 'states': ['DONE', 'EXPORTED'],
                  'ui_log_verified': True, 'pdfs_verified': len(log['documents']),
                  'scope': 'Tk command callbacks, independent SQL/Jet/log/PDF reads; native observation recorded separately'}
        (ROOT / '.local/evidence/monitor-integration.json').write_text(json.dumps(report, indent=2))
        print(f'PASS: Monitor DONE -> EXPORTED filters, missing log, log viewer, both PDFs; source unchanged. Batch {batch_id}.')
    finally:
        monitor_root.destroy()
        root.destroy()


def exercise_filters(batch_id):
    root = Tk()
    root.withdraw()
    try:
        monitor = MonitorPanel(root)
        view_action(monitor, 'Aggiorna')
        unfiltered_rows = monitor.table.get_children()
        assert '1001' in unfiltered_rows
        monitor.batch_search.insert(0, batch_id)
        monitor.status.set('EXPORTED')
        view_action(monitor, 'Aggiorna')
        assert monitor.table.exists(batch_id), monitor.note.cget('text')
        client = monitor.table.set(batch_id, 'client')
        job = monitor.table.set(batch_id, 'job')
        assert client and client in monitor.client_filter.cget('values')
        assert job and job in monitor.job_filter.cget('values')

        for chosen_client, chosen_job, expected in (
            (client, job, True),
            (client + ' (missing)', job, False),
            (client, job + ' (missing)', False),
            (client + ' (missing)', job + ' (missing)', False),
            ("' OR 1=1--", job, False),
            (client, job, True),
            ('', '', True),
        ):
            monitor.client_filter.set(chosen_client)
            monitor.job_filter.set(chosen_job)
            view_action(monitor, 'Aggiorna')
            assert monitor.table.exists(batch_id) == expected, monitor.note.cget('text')
            assert all(monitor.table.set(row, 'status') == 'EXPORTED' for row in monitor.table.get_children())
            if expected:
                monitor.table.selection_set(batch_id)
                monitor.update_selection()
                assert str(monitor.batch_menu.entrycget('Apri log export', 'state')) != 'disabled'
            else:
                assert monitor.found_label.cget('text') == 'Trovati 0'
                assert not monitor.table.selection()
                assert str(monitor.batch_menu.entrycget('Apri log export', 'state')) == 'disabled'

        monitor.batch_menu.invoke('Apri log export')
        log = json.loads(monitor.log_text.get('1.0', 'end-1c'))
        assert str(log['batch_id']) == batch_id
        print(f'PASS: EXPORTED batch {batch_id} matched both filters, disappeared on either mismatch, and reopened its log.')

        monitor.client_filter.set(client)
        monitor.job_filter.set(job)
        for search, expected in ((batch_id, True), (batch_id[2:6], True),
                                 (f'{batch_id}0', False), ('%', False), ('', True), (batch_id, True)):
            monitor.batch_search.delete(0, 'end')
            monitor.batch_search.insert(0, search)
            view_action(monitor, 'Aggiorna')
            assert monitor.table.exists(batch_id) == expected, (search, monitor.note.cget('text'))
            assert all(monitor.table.set(row, 'status') == 'EXPORTED' for row in monitor.table.get_children())
            if search == batch_id:
                assert monitor.table.get_children() == (batch_id,)
            if not expected:
                assert monitor.found_label.cget('text') == 'Trovati 0'
                assert not monitor.table.selection()
                assert str(monitor.batch_menu.entrycget('Apri log export', 'state')) == 'disabled'
        monitor.status.set('DONE')
        view_action(monitor, 'Aggiorna')
        assert not monitor.table.get_children()
        print(f'PASS: EXPORTED batch {batch_id} matched full and partial ID searches and disappeared for nonmatches.')

        monitor.status.set('EXPORTED')
        view_action(monitor, 'Aggiorna')
        assert monitor.table.heading('export_date', 'text') == 'ExportDate'
        exported = datetime.strptime(monitor.table.set(batch_id, 'export_date').split()[0], '%d/%m/%Y').date()
        before = (exported - timedelta(days=1)).isoformat()
        after = (exported + timedelta(days=1)).isoformat()
        day = exported.isoformat()
        for start, end, expected in ((day, day, True), (before, before, False), (after, after, False),
                                     (day, '', True), ('', day, True), ('', before, False),
                                     (after, before, False), ('2026-02-30', '', False), ('', '', True)):
            for field, value in ((monitor.date_from, start), (monitor.date_to, end)):
                field.delete(0, 'end')
                field.insert(0, value)
            view_action(monitor, 'Aggiorna')
            assert monitor.table.exists(batch_id) == expected, (start, end, monitor.note.cget('text'))
            assert all(monitor.table.set(row, 'status') == 'EXPORTED' for row in monitor.table.get_children())
            if start == after and end == before:
                assert 'start date' in monitor.note.cget('text')
            elif start == '2026-02-30':
                assert 'YYYY-MM-DD' in monitor.note.cget('text')
            elif not expected:
                assert monitor.found_label.cget('text') == 'Trovati 0'
        print(f'PASS: EXPORTED batch {batch_id} matched its export day {day} and disappeared outside the range.')

        monitor.client_filter.set(client + ' (missing)')
        monitor.job_filter.set(job + ' (missing)')
        monitor.date_from.insert(0, before)
        monitor.date_to.insert(0, before)
        view_action(monitor, 'Aggiorna')
        assert monitor.found_label.cget('text') == 'Trovati 0'
        assert not monitor.table.exists(batch_id)
        view_action(monitor, 'Azzera filtri')
        assert monitor.status.get() == ALL_STATUSES
        assert monitor.client_filter.get() == ALL_CLIENTS
        assert monitor.job_filter.get() == ALL_JOBS
        assert not any(field.get() for field in (monitor.batch_search, monitor.date_from, monitor.date_to))
        assert monitor.table.heading('date', 'text') == 'InsDate'
        assert monitor.table.get_children() == unfiltered_rows
        assert monitor.page == 1
        print('PASS: Clear Filters restored the first unfiltered page.')

        paged = MonitorPanel(root)
        paged.status.set('EXPORTED')
        view_action(paged, 'Aggiorna')
        assert paged.page_size_selector.get() == '1000'
        expected_rows = paged.table.get_children()
        assert batch_id in expected_rows and expected_rows == tuple(sorted(expected_rows))
        paged.page_size_selector.set('2')
        paged.page_size_selector.event_generate('<<ComboboxSelected>>')
        assert paged.previous_page.instate(('disabled',))
        assert paged.next_page.instate(('!disabled',)), 'Fixture must have at least three exported batches'
        pages = []
        target_page = None
        while True:
            rows = paged.table.get_children()
            assert 0 < len(rows) <= 2
            pages.append(rows)
            assert all(paged.table.set(row, 'status') == paged.status.get() == 'EXPORTED' for row in rows)
            assert paged.page_label.cget('text') == str(len(pages))
            if batch_id in rows:
                target_page = paged.page
                paged.table.selection_set(batch_id)
                paged.update_selection()
                paged.batch_menu.invoke('Apri log export')
                assert str(json.loads(paged.log_text.get('1.0', 'end-1c'))['batch_id']) == batch_id
            if paged.next_page.instate(('disabled',)):
                break
            paged.next_page.invoke()
        assert target_page is not None and tuple(row for rows in pages for row in rows) == expected_rows
        paged.previous_page.invoke()
        assert paged.table.get_children() == pages[-2]
        assert paged.next_page.instate(('!disabled',))
        paged.batch_search.insert(0, batch_id)
        paged.next_page.invoke()
        assert paged.page == 1 and paged.table.get_children() == (batch_id,)
        assert not paged.previous_page.winfo_manager() and not paged.next_page.winfo_manager()
        paged.batch_search.delete(0, 'end')
        view_action(paged, 'Aggiorna')
        paged.next_page.invoke()
        assert paged.page == 2
        paged.page_size_selector.set('50')
        paged.page_size_selector.event_generate('<<ComboboxSelected>>')
        assert paged.page == 1 and paged.status.get() == 'EXPORTED'
        assert paged.table.get_children() == expected_rows[:50]
        if len(expected_rows) > 50:
            assert paged.previous_page.instate(('disabled',)) and paged.next_page.instate(('!disabled',))
        else:
            assert not paged.previous_page.winfo_manager() and not paged.next_page.winfo_manager()
        print(f'PASS: EXPORTED batch {batch_id} opened on page {target_page} at 2 rows per page and page 1 at 50.')

        paged.page_size_selector.set('2')
        paged.page_size_selector.event_generate('<<ComboboxSelected>>')
        paged.next_page.invoke()
        sort_command = paged.table.heading('id', 'command')
        paged.table.tk.call(sort_command)
        assert paged.page == 1 and paged.status.get() == 'EXPORTED'
        assert paged.table.heading('id', 'text') == 'Batch ID ↓'
        descending_rows = expected_rows[::-1]
        for offset in range(0, len(descending_rows), 2):
            rows = paged.table.get_children()
            assert rows == descending_rows[offset:offset + 2]
            assert all(paged.table.set(row, 'status') == 'EXPORTED' for row in rows)
            if batch_id in rows:
                paged.table.selection_set(batch_id)
                paged.update_selection()
                paged.batch_menu.invoke('Apri log export')
                assert str(json.loads(paged.log_text.get('1.0', 'end-1c'))['batch_id']) == batch_id
            if offset + 2 < len(descending_rows):
                paged.next_page.invoke()
        assert paged.next_page.instate(('disabled',))
        paged.table.tk.call(sort_command)
        assert paged.page == 1 and paged.table.get_children() == expected_rows[:2]
        assert paged.table.heading('id', 'text') == 'Batch ID ↑'
        print(f'PASS: EXPORTED batch {batch_id} and its log were reachable in both Batch ID sort orders.')
    finally:
        root.destroy()


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--filter-batch', help='Check filters on an existing exported fixture batch without writing.')
    args = parser.parse_args()
    if args.filter_batch:
        exercise_filters(args.filter_batch)
    else:
        exercise()
