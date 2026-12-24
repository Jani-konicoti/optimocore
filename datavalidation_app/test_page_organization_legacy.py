"""Exercise the page organization editor on a disposable SQL/Jet batch."""

from hashlib import sha256
from pathlib import Path
from tkinter import Tk

from PIL import Image

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp


def exercise():
    source = fingerprint_source()
    workspace = LegacyWorkspace.create(grouped=True)
    batch_id = workspace.batch_id
    print(f'Testing page organization on {batch_id}.', flush=True)
    original = workspace.request('published')
    scan = Path(original['documents'][0]['images'][0])
    frames = [Image.new('RGB', (80, 100), color) for color in ('white', 'tomato')]
    frames[0].save(scan, save_all=True, append_images=frames[1:])
    folder = scan.parent
    work = folder / f'{batch_id}.mdb'
    published = folder / 'Data.mdb'
    root = Tk()
    root.geometry('900x620')
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.sync_review_menus()
        assert app.tools_menu.entrycget('Organize pages…', 'state') == 'disabled'
        app.open_batch()
        root.update()
        app.value.set('1234')
        before = sha256(work.read_bytes()).digest(), sha256(published.read_bytes()).digest()
        invoke(app, 'Organize pages…')
        dialog = app.page_organization
        dialog.select('1:1')
        dialog.up.invoke()
        assert dialog.order() == ([1, 2], [['1:1', '1:0', '3:0'], ['2:0']])
        assert (sha256(work.read_bytes()).digest(), sha256(published.read_bytes()).digest()) == before
        dialog.destroy()
        assert app.value.get() == '1234'
        assert workspace.request('read')['batch']['grouping'] == original['batch']['grouping']
        snapshot = workspace.request('read')
        expect_rejected(
            lambda: workspace.regroup_pages(batch_id, [['1:0', '1:1', '3:0'], ['2:0']],
                                            snapshot['batch']['grouping'], document_order=[1, 1]),
            'every current document exactly once',
        )

        invoke(app, 'Organize pages…')
        dialog = app.page_organization
        dialog.select('1:1')
        dialog.up.invoke()
        dialog.select('3:0')
        dialog.destination.current(0)
        dialog.destination.event_generate('<<ComboboxSelected>>')
        dialog.transfer.invoke()
        dialog.select('document-2')
        dialog.up.invoke()
        expected = [['2:0', '3:0'], ['1:1', '1:0']]
        assert dialog.order() == ([2, 1], expected)
        assert (sha256(work.read_bytes()).digest(), sha256(published.read_bytes()).digest()) == before
        dialog.save_button.invoke()
        assert not dialog.winfo_exists()
        assert sha256(published.read_bytes()).digest() == before[1]
        assert app.position == 2 and app.page_index == 1 and app.value.get() == '1234'
        assert [row['document'] for row in app.records] == [2, 1]
        assert [row['page_group'] for row in app.records] == expected
        after_save = sha256(work.read_bytes()).digest()
        expect_rejected(lambda: workspace.regroup_pages(batch_id, expected, None, document_order=[2, 1]),
                        'The grouping changed')
        assert sha256(work.read_bytes()).digest() == after_save
        app.confirm_button.invoke()
        invoke(app, 'Pause batch')
        root.destroy()

        fresh = LegacyWorkspace(batch_id)
        snapshot = fresh.request('published')
        assert snapshot['batch']['sql_state'] == 'PAUSED' and not snapshot['batch']['locked']
        assert [row['page_group'] for row in snapshot['documents']] == expected
        root = Tk()
        app = ValidationApp(root, fresh, legacy=True)
        app.open_batch()
        assert [row['document'] for row in app.records] == [2, 1]
        assert [row['page_group'] for row in app.records] == expected
        app.show_document(1)
        app.value.set('5678')
        app.confirm_button.invoke()
        invoke(app, 'Complete batch')
        invoke(app, 'Export PDFs')
        check_export(fresh)
        final = LegacyMonitor().batch_snapshot(batch_id)
        assert final['batch']['sql_state'] == 'EXPORTED' and not final['batch']['locked']
        assert [row['page_group'] for row in final['documents']] == expected
    finally:
        if root.winfo_exists():
            root.destroy()
        assert fingerprint_source() == source
    print(f'PASS: {batch_id} preserved the edited page order through pause, reopen and PDF export.')


if __name__ == '__main__':
    exercise()
