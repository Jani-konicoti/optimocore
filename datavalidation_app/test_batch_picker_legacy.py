"""Verify manual DataValidation job selection and resume on the marked SQL/Jet fixture."""

import json
import subprocess
from tkinter import Tk
from unittest.mock import patch
from uuid import uuid4

from datavalidation_app.batch_picker import BatchPicker
from datavalidation_app.legacy import CUSTOM_STATUSES, LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_monitor_explorer_legacy import POWERSHELL, ROOT, fingerprint
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import open_picked_review


def exercise():
    source = fingerprint_source()
    monitor = LegacyMonitor()
    ready = LegacyWorkspace.create(demo_review=True)
    interrupted = LegacyWorkspace.create(process_name='Picker review', statuses=CUSTOM_STATUSES)
    locked, finished, assigned, routed, race = (LegacyWorkspace.create() for _ in range(5))
    interrupted.open_batch(interrupted.batch_id)
    interrupted.confirm(interrupted.batch_id, 1, '1234')
    interrupted.pause(interrupted.batch_id)
    locked.open_batch(locked.batch_id)
    finished.open_batch(finished.batch_id)
    finished.confirm(finished.batch_id, 1, '1234')
    finished.confirm(finished.batch_id, 2, '5678')
    finished.finish(finished.batch_id)

    def monitor_row(workspace):
        row, = monitor.batches(batch_search=str(workspace.batch_id))['batches']
        return row

    credentials = json.loads((ROOT / '.local/fixture/credentials.json').read_text(encoding='utf-8-sig'))
    actor = credentials['app_user'], credentials['app_password']
    tag = f'rea_route_{uuid4().hex[:12]}'
    setup = [str(POWERSHELL), '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
             str(ROOT / 'scripts/Test-MonitorRoutingFixture.ps1'), '-Prefix', tag]
    passwords = {role: uuid4().hex for role in ('a', 'b', 'denied', 'router', 'scoped')}
    subprocess.run(setup, input=json.dumps(passwords), text=True, check=True, timeout=30)
    try:
        assert monitor.assign_batch(assigned.batch_id, tag + '_a', monitor_row(assigned)['row_version'], *actor)['changed']
        assert monitor.route_batch(routed.batch_id, tag + '-B', '', monitor_row(routed)['row_version'], *actor)['changed']
        ids = [workspace.batch_id for workspace in (ready, interrupted, locked, finished, assigned, routed, race)]
        print(f'Testing DataValidation picker with ready {ids[0]}, interrupted {ids[1]}, and four ineligible batches.', flush=True)
        before = fingerprint(ids, ROOT / '.local/documents/1001')
        root = Tk()
        opened = []
        try:
            picker = BatchPicker(root, lambda workspace: opened.append(
                open_picked_review(root, workspace, classic_review=True)))
            picker.pack(fill='both', expand=True)
            for width, height in ((900, 620), (880, 410)):
                root.geometry(f'{width}x{height}')
                root.update()
                assert root.title() == 'Apri Batch'
                assert picker.batches.heading('name', 'text') == 'Nome'
                assert picker.jobs.winfo_rootx() < picker.batches.winfo_rootx()
                for widget in (picker.jobs, picker.batches, picker.profile, picker.sign_in_button,
                               picker.refresh_button, picker.next_button, picker.open_button, picker.close_button):
                    assert widget.winfo_viewable()
                    assert widget.winfo_rootx() + widget.winfo_width() <= root.winfo_rootx() + width
                    assert widget.winfo_rooty() + widget.winfo_height() <= root.winfo_rooty() + height
            assert not picker.batches.get_children() and picker.open_button.instate(('disabled',))
            assert picker.profile_ids[picker.profile.get()] in {profile['id'] for profile in LegacyWorkspace.review_profiles()}
            assert LegacyWorkspace.review_queue(2_147_483_647) == []
            all_ids = {row['id'] for rows in picker.jobs_by_row.values() for row in rows}
            assert {str(ready.batch_id), str(interrupted.batch_id)} <= all_ids
            assert not ({'1001', *(str(batch_id) for batch_id in ids[2:6])} & all_ids)

            def select_job(workspace):
                job, = [key for key, rows in picker.jobs_by_row.items()
                        if any(row['id'] == str(workspace.batch_id) for row in rows)]
                picker.jobs.selection_set(job)
                root.update()
                return str(workspace.batch_id)

            ready_id = select_job(ready)
            assert ready_id in picker.batches.get_children()
            assert str(interrupted.batch_id) not in picker.batches.get_children()
            assert picker.open_button.instate(('disabled',))
            expect_rejected(lambda: LegacyWorkspace.acquire_from_queue(picker.batches_by_row[ready_id], 2_147_483_647),
                            'no longer eligible')
            assert fingerprint(ids, ROOT / '.local/documents/1001') == before
            picker.batches.selection_set(ready_id)
            root.update()
            assert picker.open_button.cget('text') == 'Apri (INVIO)'
            picker.open_button.invoke()
            first, = opened
            assert first.active and first.batch_id == ready.batch_id and first.position == 1
            first.pause_button.invoke()

            # Another session acquires the ready batch after the picker loaded it.
            race_id = select_job(race)
            picker.batches.selection_set(race_id)
            root.update()
            race.open_batch(race.batch_id)
            picker.open_button.invoke()
            assert len(opened) == 1 and race_id not in picker.batches_by_row
            assert 'no longer eligible' in picker.note.cget('text')
            race.pause(race.batch_id)
            root.geometry('900x620')
            picker.jobs.focus_force()
            root.update()
            picker.jobs.event_generate('<F5>')
            root.update()
            assert race_id in picker.batches_by_row

            interrupted_id = select_job(interrupted)
            assert ready_id not in picker.batches.get_children()
            picker.batches.selection_set(interrupted_id)
            root.update()
            assert picker.open_button.cget('text') == 'Riprendi (INVIO)'
            picker.batches.focus_force()
            root.update()
            picker.batches.event_generate('<Return>')
            root.update()
            assert len(opened) == 2
            app = opened[-1]
            assert app.classic_review
            assert app.active and app.batch_id == interrupted.batch_id and app.position == 2
            assert app.workspace.process_name == 'Picker review'
            assert app.records[0]['value'] == '1234' and app.records[0]['status'] == 0
            assert monitor_row(interrupted)['sql_status'] == CUSTOM_STATUSES[1]
            app.value.set('5678')
            app.confirm_button.invoke()
            app.finish_button.invoke()
            assert monitor_row(interrupted)['sql_status'] == CUSTOM_STATUSES[3]
            assert interrupted_id not in picker.batches_by_row

            process = f'Picker automatic {tag}'
            created = [LegacyWorkspace.create(process_name=process, statuses=CUSTOM_STATUSES) for _ in range(4)]
            ordered = sorted(created, key=lambda workspace: workspace.batch_id)
            for workspace, priority in zip(ordered, (5, 1, 1, 1), strict=True):
                monitor.set_priority(workspace.batch_id, priority, monitor_row(workspace)['row_version'], *actor)
            expected = ordered[2]
            expected.open_batch(expected.batch_id)
            expected.confirm(expected.batch_id, 1, '1234')
            expected.pause(expected.batch_id)
            picker.refresh()
            select_job(expected)
            assert not picker.batches.selection() and picker.next_button.instate(('!disabled',))
            ordered[1].open_batch(ordered[1].batch_id)
            picker.next_button.invoke()
            assert len(opened) == 3 and opened[-1].batch_id == expected.batch_id
            assert opened[-1].position == 2 and opened[-1].records[0]['value'] == '1234'
            opened[-1].pause_button.invoke()
            ordered[1].pause(ordered[1].batch_id)

            profile_before = picker.profile.get()
            with patch('datavalidation_app.batch_picker.ReviewLoginDialog') as dialog:
                dialog.return_value.result = (tag + '_a', 'incorrect')
                picker.sign_in_button.invoke()
                assert 'Sign-in failed' in picker.note.cget('text')
                assert picker.profile.get() == profile_before
                dialog.return_value.result = (tag + '_a', passwords['a'])
                picker.sign_in_button.invoke()
            assert picker.profile.get() != profile_before
            assigned_id = select_job(assigned)
            assert str(routed.batch_id) not in picker.batches_by_row
            picker.batches.selection_set(assigned_id)
            root.update()
            picker.open_button.invoke()
            assert len(opened) == 4 and opened[-1].batch_id == assigned.batch_id
            opened[-1].pause_button.invoke()
        finally:
            root.destroy()
    finally:
        try:
            monitor.assign_batch(assigned.batch_id, actor[0], monitor_row(assigned)['row_version'], *actor)
            monitor.route_batch(routed.batch_id, '', actor[0], monitor_row(routed)['row_version'], *actor)
        finally:
            subprocess.run([*setup, '-Remove'], check=True, timeout=30)
    assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print('PASS: sign-in, profiles, manual and automatic selection, stale acquisition, resume, and source 1001 integrity.')


if __name__ == '__main__':
    exercise()
