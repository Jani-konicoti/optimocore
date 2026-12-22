"""Opt-in Windows integration test for a disposable SQL Server and Jet batch."""

import argparse
import hashlib
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk
from unittest.mock import patch

from datavalidation_app.legacy import CUSTOM_STATUSES, LegacyWorkspace
from datavalidation_app.pdf_export import OUTPUT_ROOT, export_batch
from datavalidation_app.store import WorkflowError
from datavalidation_app.ui import LookupDialog, ValidationApp


def check_published(workspace, state, locked, expected, sql_states):
    published = workspace.request('published')
    batch = published['batch']
    assert (batch['state'], batch['locked']) == (state, locked), batch
    assert batch['sql_state'] == sql_states[state], batch
    assert [(row['value'], row['status']) for row in published['documents']] == expected


def exercise(workspace, statuses=('READY', 'IN_VALIDATION', 'PAUSED', 'DONE'), *, verify_export=False,
             verify_pages=False, verify_grouped=False, verify_regroup=False):
    sql_states = dict(zip(('READY', 'IN_VALIDATION', 'PAUSED', 'DONE'), statuses, strict=True))
    source = Path('.local/documents/1001/Data.mdb')
    with source.open('rb') as stream:
        before = hashlib.file_digest(stream, 'sha256').hexdigest()
    if verify_pages:
        from PIL import Image

        original = source.with_name('reference.tif')
        original_hash = hashlib.sha256(original.read_bytes()).hexdigest()
        scan = Path('.local/legacy-validation') / str(workspace.batch_id) / 'reference.tif'
        document = workspace.request('published')['documents'][0]
        assert Path(document['image']).resolve() == scan.resolve()
        second_page = (106, 45, 130)
        second = Image.new('RGB', (32, 48), second_page)
        if verify_grouped:
            extra = scan.with_name('reference-page-3.tif')
            assert [Path(path).resolve() for path in document['images']] == [scan.resolve(), extra.resolve()]
            second.save(extra)
        else:
            with TemporaryDirectory(dir=scan.parent) as staging:
                edited = Path(staging) / scan.name
                with Image.open(scan) as image:
                    first = image.convert('RGB')
                first.save(edited, save_all=True, append_images=[second])
                edited.replace(scan)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        scripted = workspace.snapshot['batch']['scripted']
        hooks = workspace.snapshot['batch']['hooks']
        if workspace.process_id is not None:
            batch = workspace.snapshot['batch']
            assert batch['process_id'] == workspace.process_id != batch['application_id']
            wrong_process = LegacyWorkspace(workspace.batch_id, process_name=workspace.process_name,
                                            process_id=workspace.process_id + 1)
            try:
                wrong_process.batches()
            except WorkflowError as error:
                assert 'configured process ID' in str(error), error
            else:
                raise AssertionError('Invalid process ID was accepted.')
        check_published(workspace, 'READY', False, [('ABCD', 1), ('WXYZ', 1)], sql_states)
        if verify_export:
            try:
                export_batch(workspace)
            except WorkflowError as error:
                assert 'Complete and unlock' in str(error), error
            else:
                raise AssertionError('An incomplete batch exported.')
            assert not (OUTPUT_ROOT / str(workspace.batch_id)).exists()
        app.open_button.invoke()
        assert app.active and app.value.get() == 'ABCD' and app.scan is not None
        if verify_pages:
            from datavalidation_app.test_review_toolbar import check_toolbar_layout
            root.geometry('900x620')
            root.deiconify()
            root.update()
            check_toolbar_layout(app)
            assert app.page_label.cget('text') == 'Page 1 of 2'
            assert ('Image 1/3  ·  Page 1/1' if verify_grouped else 'Image 1/2  ·  Page 1/2') in app.scan_status.cget('text')
            assert app.previous_scan_page.instate(('disabled',))
            assert app.first_tiff_frame.instate(('disabled',))
            app.value.set('1234')
            if verify_grouped:
                assert app.last_tiff_frame.instate(('disabled',))
            else:
                app.last_tiff_frame.invoke()
                assert app.page_index == 1 and app.last_tiff_frame.instate(('disabled',))
                app.first_tiff_frame.invoke()
                assert app.page_index == 0 and app.value.get() == '1234'
            (app.next_scan if verify_grouped else app.next_scan_page).invoke()
            root.update()
            check_toolbar_layout(app)
            assert app.page_label.cget('text') == 'Page 2 of 2'
            assert ('Image 2/3  ·  Page 1/1' if verify_grouped else 'Image 1/2  ·  Page 2/2') in app.scan_status.cget('text')
            assert app.scan.getpixel((0, 0)) == second_page and app.next_scan_page.instate(('disabled',))
            assert app.position == 1 and app.value.get() == '1234'
            (app.previous_scan if verify_grouped else app.previous_scan_page).invoke()
            assert app.page_index == 0 and app.value.get() == '1234'
            app.review_tabs.select(app.thumbnail_tab)
            root.update()
            assert set(app.thumbnail_buttons) == {(1, 0), (1, 1), (2, 0)}
            assert all(button.cget('image') for button in app.thumbnail_buttons.values())
            if verify_grouped:
                assert [(Path(path).name, frame) for path, frame in app.scan_pages] == [
                    ('reference.tif', 0), ('reference-page-3.tif', 0),
                ]
                app.thumbnail_buttons[1, 0].invoke()
                with Image.open(scan) as image:
                    assert app.scan.tobytes() == image.convert('RGB').tobytes()
            app.thumbnail_buttons[1, 1].invoke()
            assert app.review_tabs.select() == str(app.scan_tab)
            assert app.thumbnail_selection.get() == '1:1'
            assert app.scan.getpixel((0, 0)) == second_page and app.value.get() == '1234'
            app.last_document.invoke()
            root.update()
            assert app.position == 2 and app.page_index == 0 and app.thumbnail_selection.get() == '2:0'
            assert app.last_document.instate(('disabled',)) and app.first_document.instate(('!disabled',))
            last_image = '3/3' if verify_grouped else '2/2'
            assert f'Document 2/2  ·  Image {last_image}  ·  Page 1/1' in app.scan_status.cget('text')
            app.first_document.invoke()
            root.update()
            assert app.position == 1 and app.page_index == 0 and app.thumbnail_selection.get() == '1:0'
            assert app.first_document.instate(('disabled',)) and app.last_document.instate(('!disabled',))
            assert ('Image 1/3  ·  Page 1/1' if verify_grouped else 'Image 1/2  ·  Page 1/2') in app.scan_status.cget('text')
            assert app.value.get() == '1234'
            app.review_tabs.select(app.thumbnail_tab)
            app.thumbnail_buttons[2, 0].invoke()
            assert app.position == 2 and app.page_index == 0 and app.value.get() == 'WXYZ'
            app.value.set('5678')
            app.review_tabs.select(app.thumbnail_tab)
            app.thumbnail_buttons[1, 1].invoke()
            assert app.position == 1 and app.value.get() == '1234'
            assert app.scan.getpixel((0, 0)) == second_page
            app.review_tabs.select(app.thumbnail_tab)
            app.thumbnail_buttons[2, 0].invoke()
            assert app.position == 2 and app.value.get() == '5678'
            if not verify_regroup:
                app.value.set('WXYZ')
            app.review_tabs.select(app.thumbnail_tab)
            app.thumbnail_buttons[1, 1].invoke()
            assert [row['value'] for row in workspace.request('read')['documents']] == ['ABCD', 'WXYZ']
            if verify_grouped:
                app.value.set('1234')
                app.review_tabs.select(app.thumbnail_tab)
                root.geometry('900x620')
                root.deiconify()
                root.update()
                source_tile = app.thumbnail_buttons[1, 1]
                target = (2, 0) if verify_regroup else (1, 0)
                target_tile = app.thumbnail_buttons[target]
                x0 = source_tile.winfo_rootx() + source_tile.winfo_width() // 2
                y0 = source_tile.winfo_rooty() + source_tile.winfo_height() // 2
                x1 = target_tile.winfo_rootx() + target_tile.winfo_width() // 2
                canvas = app.thumbnail_grid.master
                top = max(target_tile.winfo_rooty(), canvas.winfo_rooty())
                bottom = min(target_tile.winfo_rooty() + target_tile.winfo_height(),
                             canvas.winfo_rooty() + canvas.winfo_height())
                assert top < bottom, (top, bottom)
                y1 = (top + bottom) // 2
                source_tile.event_generate('<ButtonPress-1>', rootx=x0, rooty=y0)
                source_tile.event_generate('<Motion>', state=0x0100, rootx=x1, rooty=y1)
                assert app.thumbnail_drop_target == target, (app.thumbnail_drag, x0, y0, x1, y1)
                source_tile.event_generate('<ButtonRelease-1>', rootx=x1, rooty=y1)
                assert app.position == 1 and app.value.get() == '1234'
                from datavalidation_app.test_review_workspace import check_view_round_trip
                check_view_round_trip(app)
                if verify_regroup:
                    assert [doc['page_group'] for doc in app.records] == [['1:0'], ['3:0', '2:0']], app.note.cget('text')
                    assert set(app.thumbnail_buttons) == {(1, 0), (2, 0), (2, 1)}
                    assert workspace.request('published')['documents'][0]['page_group'] is None
                    saved = workspace.request('read')['documents']
                    assert [doc['value'] for doc in saved] == ['ABCD', 'WXYZ']
                    app.thumbnail_buttons[2, 0].invoke()
                    assert app.position == 2 and app.value.get() == '5678'
                    assert app.scan.getpixel((0, 0)) == second_page
                    app.value.set('WXYZ')
                    app.review_tabs.select(app.thumbnail_tab)
                else:
                    assert app.records[0]['page_order'] == [1, 0], app.note.cget('text')
                    assert app.scan.getpixel((0, 0)) == second_page and app.page_index == 0
                    assert workspace.request('published')['documents'][0]['page_order'] is None
                app.thumbnail_buttons[1, 0].invoke()
                assert app.position == 1 and app.value.get() == '1234'
                root.withdraw()
            app.value.set('ABCD')
        app.confirm_button.invoke()
        assert 'exactly four digits' in app.note.cget('text')
        if hooks:
            assert app.field_message.cget('text') == 'REVIEW THE OCR REFERENCE.'
            app.value.set('abcd')
            app.confirm_button.invoke()
            assert 'exactly four digits' in app.note.cget('text')
            assert app.field_message.cget('text') == 'REVIEW THE OCR REFERENCE.'
        if scripted:
            app.value.set('0000')
            app.confirm_button.invoke()
            assert 'blocked by the SQL lookup rule' in app.note.cget('text')
            if hooks:
                assert app.field_message.cget('text') == 'CHECKING REFERENCE.'
            unchanged = workspace.request('read')['documents'][0]
            assert (unchanged['value'], unchanged['status']) == ('ABCD', 1)
        app.value.set('1234')
        app.confirm_button.invoke()
        assert 'saved' in app.note.cget('text'), app.note.cget('text')
        if verify_pages and not verify_regroup:
            assert app.page_index == (0 if verify_grouped else 1) and app.scan.getpixel((0, 0)) == second_page
        if hooks:
            assert app.field_message.cget('text') == 'REFERENCE CHECK PASSED.'
        check_published(workspace, 'IN_VALIDATION', True, [('ABCD', 1), ('WXYZ', 1)], sql_states)
        app.next.invoke()
        assert app.position == 2 and app.scan is not None and app.value.get() == 'WXYZ'
        if verify_pages and not verify_regroup:
            assert app.page_index == 0 and app.page_count == 1
            # Single-page documents still expose Merge and Delete/Restore.
            # TIFF boundary controls must remain disabled, not hide that row.
            assert app.page_controls.winfo_manager() != ''
            assert app.merge_button.instate(('!disabled',))
            assert app.delete_button.instate(('!disabled',))
            assert app.split_button.instate(('disabled',))
            assert app.previous_scan_page.instate(('disabled',))
            assert app.next_scan_page.instate(('disabled',))
        app.pause_button.invoke()
        check_published(workspace, 'PAUSED', False, [('1234', 0), ('WXYZ', 1)], sql_states)
        if verify_regroup:
            assert [doc['page_group'] for doc in workspace.request('published')['documents']] == [['1:0'], ['3:0', '2:0']]
        elif verify_grouped:
            assert workspace.request('published')['documents'][0]['page_order'] == [1, 0]
        assert app.open_button.cget('text') == 'Resume batch'
        assert app.queue.set(str(workspace.batch_id), 'state') == sql_states['PAUSED']
    finally:
        root.destroy()

    # A new app and bridge instance reread SQL status and the server-side Jet file.
    workspace = LegacyWorkspace(workspace.batch_id, process_name=workspace.process_name,
                                process_id=workspace.process_id)
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        assert app.active and app.position == 2
        if verify_regroup:
            assert app.page_count == 2 and app.scan.getpixel((0, 0)) == second_page
        check_published(workspace, 'IN_VALIDATION', True, [('1234', 0), ('WXYZ', 1)], sql_states)
        app.previous.invoke()
        assert app.value.get() == '1234'
        if verify_pages and not verify_regroup:
            assert app.page_label.cget('text') == 'Page 1 of 2'
            if not verify_grouped:
                app.next_scan_page.invoke()
            assert app.scan.getpixel((0, 0)) == second_page
        app.next.invoke()
        app.confirm_button.invoke()
        assert 'exactly four digits' in app.note.cget('text')
        if hooks:
            assert app.field_message.cget('text') == 'CHECKING REFERENCE.'
        app.value.set('5678')
        app.confirm_button.invoke()
        if hooks:
            assert app.field_message.cget('text') == 'REFERENCE CHECK PASSED.'
        app.finish_button.invoke()
        check_published(workspace, 'DONE', False, [('1234', 0), ('5678', 0)], sql_states)
        assert app.open_button.cget('text') == 'Review batch'
        app.open_button.invoke()
        assert not app.active
        if verify_export:
            assert app.export_button.instate(('!disabled',))
            if not verify_regroup:
                check_export_failures(workspace, sql_states)
            app.export_button.invoke()
            assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
            assert app.export_button.instate(('disabled',))
            check_export(workspace)
            check_published(workspace, 'EXPORTED', False, [('1234', 0), ('5678', 0)],
                            {'EXPORTED': 'EXPORTED'})
            assert app.open_button.cget('text') == 'Review batch'
    finally:
        root.destroy()
    with source.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == before
    if verify_pages:
        assert hashlib.sha256(original.read_bytes()).hexdigest() == original_hash
        print(f'PASS: batch {workspace.batch_id} thumbnail clicks selected the right pages and preserved field drafts.')
        if verify_regroup:
            print(f'PASS: batch {workspace.batch_id} moved a page to document 2 and published that grouping to Jet and PDF.')
        elif verify_grouped:
            print(f'PASS: batch {workspace.batch_id} thumbnail drag persisted [1, 0] through pause, reopen and PDF export.')
    mode = 'PreProc/PostProc' if hooks else 'scripted' if scripted else 'script-free'
    status = 'EXPORTED' if verify_export else sql_states['DONE']
    print(f"PASS: {mode} legacy batch {workspace.batch_id} reached unlocked {status} "
          'with both Jet values persisted.')


def check_export_failures(workspace, sql_states):
    from reportlab.pdfgen.canvas import Canvas

    destination = OUTPUT_ROOT / str(workspace.batch_id)
    try:
        workspace.request('record-export')
    except WorkflowError as error:
        assert 'export log are required' in str(error), error
    else:
        raise AssertionError('SQL marked a batch exported with no PDFs.')

    original_save = Canvas.save
    saved_count = 0

    def fail_second_save(canvas):
        nonlocal saved_count
        saved_count += 1
        if saved_count == 2:
            raise OSError('Simulated write failure')
        original_save(canvas)

    with patch.object(Canvas, 'save', fail_second_save):
        try:
            export_batch(workspace)
        except WorkflowError as error:
            assert 'Could not export' in str(error), error
        else:
            raise AssertionError('A partial PDF set was exported.')
    assert not destination.exists()
    check_published(workspace, 'DONE', False, [('1234', 0), ('5678', 0)], sql_states)

    request = workspace.request

    def fail_status_update(action, **options):
        if action == 'record-export':
            assert sorted(path.name for path in destination.iterdir()) == [
                'document-0001.pdf', 'document-0002.pdf', 'export-log.json',
            ]
            raise WorkflowError('Simulated SQL failure.')
        return request(action, **options)

    with patch.object(workspace, 'request', side_effect=fail_status_update):
        try:
            export_batch(workspace)
        except WorkflowError as error:
            assert 'SQL did not mark the batch exported' in str(error), error
        else:
            raise AssertionError('The interrupted SQL update reported export success.')
    check_published(workspace, 'DONE', False, [('1234', 0), ('5678', 0)], sql_states)
    print('PASS: missing PDFs, a failed write, and an interrupted status update all preserved DONE.')


def check_export(workspace):
    from PIL import Image, ImageChops, ImageSequence
    from pypdf import PdfReader

    destination = OUTPUT_ROOT / str(workspace.batch_id)
    documents = [doc for doc in workspace.request('published')['documents'] if not doc.get('deleted')]
    paths = sorted(destination.glob('*.pdf'))
    assert sorted(file.name for file in destination.iterdir()) == [
        *(f"document-{doc['position']:04d}.pdf" for doc in documents), 'export-log.json',
    ]
    log = json.loads((destination / 'export-log.json').read_text(encoding='utf-8'))
    assert (log['batch_id'], log['event']) == (workspace.batch_id, 'pdfs_saved')
    digests = []
    for file, document, entry in zip(paths, documents, log['documents'], strict=True):
        reader = PdfReader(file)
        assert reader.metadata.title == f"Batch {workspace.batch_id} / Document {document['position']}"
        sources = [Path(path) for path in document.get('images') or (document['image'],)]
        frames = []
        for source in sources:
            with Image.open(source) as scan:
                frames.extend(frame.convert('RGB') for frame in ImageSequence.Iterator(scan))
        order = document.get('page_order')
        assert entry.get('page_order') == order
        expected_frames = [frames[index] for index in order] if order else frames
        group = document.get('page_group')
        assert entry.get('page_group') == group
        if group:
            expected_frames = []
            for page in document['pages']:
                with Image.open(page['image']) as scan:
                    scan.seek(page['frame'])
                    expected_frames.append(scan.convert('RGB'))
        for page, frame in zip(reader.pages, expected_frames, strict=True):
            assert len(page.images) == 1
            exported = page.images[0].image.convert('RGB')
            assert exported.size == frame.size
            assert ImageChops.difference(exported, frame).getbbox() is None
        assert len(reader.pages) == entry['pages'] == len(expected_frames)
        if len(sources) > 1:
            assert entry['sources'] == [{'source': source.name,
                                         'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
                                        for source in sources]
        digests.append(hashlib.sha256(file.read_bytes()).hexdigest())
    assert [doc['pdf_sha256'] for doc in log['documents']] == digests
    assert export_batch(workspace) == destination
    assert [hashlib.sha256(file.read_bytes()).hexdigest() for file in paths] == digests
    print(f'PASS: batch {workspace.batch_id} has {len(paths)} matching PDFs and an export log. Retry kept their hashes.')


def right_click_thumbnail(app, position, index):
    app.review_tabs.select(app.thumbnail_tab)
    app.root.update()
    button = app.thumbnail_buttons[position, index]
    assert button.winfo_viewable()
    menu = app.thumbnail_menu
    with patch.object(menu, 'tk_popup') as popup:
        button.event_generate('<Button-3>', x=10, y=10)
        popup.assert_called_once()
    return menu


def exercise_split(workspace):
    from PIL import Image
    from datavalidation_app.test_monitor_legacy import fingerprint_source

    source = fingerprint_source()
    original = workspace.request('published')['documents']
    extra = Path(original[0]['images'][1])
    color = (103, 45, 133)
    Image.new('RGB', (32, 48), color).save(extra)
    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        root.geometry('900x620')
        app.open_button.invoke()
        assert app.active and app.split_button.instate(('disabled',))
        assert app.last_edited_button.instate(('disabled',))
        app.value.set('1234')
        assert app.first_pending_button.instate(('!disabled',))
        app.first_pending_button.invoke()
        assert app.position == 1 and app.value.get() == '1234'
        app.confirm_button.invoke()
        app.next.invoke()
        app.value.set('WXYZ')
        app.confirm_button.invoke()
        assert 'exactly four digits' in app.note.cget('text')
        app.value.set('5678')
        app.last_edited_button.invoke()
        assert app.position == 1 and app.value.get() == '1234'
        app.next.invoke()
        assert app.position == 2 and app.value.get() == '5678'
        app.previous.invoke()
        app.value.set('4321')
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        thumbnails = tuple(button.preview_image for button in app.thumbnail_buttons.values())
        first, second, next_doc = (app.thumbnail_buttons[key].grid_info() for key in ((1, 0), (1, 1), (2, 0)))
        assert first['row'] == second['row'] < next_doc['row'] and next_doc['column'] == 0
        menu = right_click_thumbnail(app, 1, 0)
        assert menu.entrycget(0, 'state') == menu.entrycget(1, 'state') == 'disabled'
        menu = right_click_thumbnail(app, 1, 1)
        assert menu.entrycget(0, 'state') == 'normal' and menu.entrycget(1, 'state') == 'disabled'
        assert app.position == 1 and app.page_index == 0 and app.value.get() == '4321'
        menu.invoke(0)
        root.update()
        assert app.review_tabs.select() == str(app.thumbnail_tab)
        assert tuple(button.preview_image for button in app.thumbnail_buttons.values()) == thumbnails
        assert len({button.grid_info()['row'] for button in app.thumbnail_buttons.values()}) == 3
        assert [doc['document'] for doc in app.records] == [1, 3, 2], app.note.cget('text')
        assert [doc['page_group'] for doc in app.records] == [['1:0'], ['3:0'], ['2:0']]
        assert [(doc['value'], doc['status']) for doc in app.records] == [('1234', 0), ('1234', 1), ('WXYZ', 1)]
        assert app.position == 2 and app.page_index == 0 and app.scan.getpixel((0, 0)) == color
        assert app.value.get() == '4321' and app.finish_button.instate(('disabled',))
        app.last_document.invoke()
        assert app.position == 3 and app.thumbnail_selection.get() == '3:0'
        assert app.last_document.instate(('disabled',))
        assert app.value.get() == '5678'
        working = workspace.request('read')['documents']
        app.first_pending_button.invoke()
        assert app.position == 2 and app.records[1]['document'] == 3
        assert app.thumbnail_selection.get() == '2:0' and app.value.get() == '4321'
        assert workspace.request('read')['documents'] == working
        app.first_document.invoke()
        assert app.position == 1 and app.thumbnail_selection.get() == '1:0'
        assert app.first_document.instate(('disabled',))
        assert app.value.get() == '4321'
        app.last_document.invoke()
        assert app.position == 3 and app.value.get() == '5678'
        app.confirm_button.invoke()
        app.first_pending_button.invoke()
        assert app.position == 2
        assert app.value.get() == '4321'
        app.value.set('2468')
        app.confirm_button.invoke()
        assert app.first_pending_button.instate(('disabled',))
        app.first_pending_button.invoke()
        assert app.position == 2
        app.previous.invoke()
        assert app.value.get() == '4321'
        app.confirm_button.invoke()
        app.pause_button.invoke()
        check_published(workspace, 'PAUSED', False, [('4321', 0), ('2468', 0), ('5678', 0)], {'PAUSED': 'PAUSED'})
    finally:
        root.destroy()

    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, LegacyWorkspace(workspace.batch_id), legacy=True)
        app.open_button.invoke()
        assert [doc['document'] for doc in app.records] == [1, 3, 2]
        assert app.last_edited_button.instate(('disabled',))
        assert app.first_pending_button.instate(('disabled',))
        app.finish_button.invoke()
        app.export_button.invoke()
        assert 'Batch exported' in app.note.cget('text'), app.note.cget('text')
        check_published(workspace, 'EXPORTED', False, [('4321', 0), ('2468', 0), ('5678', 0)],
                        {'EXPORTED': 'EXPORTED'})
        check_export(workspace)
    finally:
        root.destroy()
    assert fingerprint_source() == source
    print(f'PASS: batch {workspace.batch_id} split at the selected thumbnail, kept all drafts, and exported three documents.')


def exercise_tiff_import():
    from PIL import Image

    template = Path('.local/documents/1001/Data.mdb')
    template_hash = hashlib.sha256(template.read_bytes()).hexdigest()
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        with (folder / 'readme.txt').open('w', encoding='utf-8') as stream:
            stream.write('Ignore non-TIFF files.')
        try:
            LegacyWorkspace.import_tiff_folder(folder)
        except WorkflowError as error:
            assert 'no TIFF files' in str(error)
        else:
            raise AssertionError('A folder without TIFF files was accepted.')
        corrupt = folder / 'broken.tif'
        corrupt.write_text('Not a TIFF.', encoding='utf-8')
        try:
            LegacyWorkspace.import_tiff_folder(folder)
        except WorkflowError as error:
            assert 'readable TIFF' in str(error)
        else:
            raise AssertionError('An invalid scan was accepted.')
        corrupt.unlink()

        colors = [(173, 45, 30), (32, 102, 170), (68, 119, 52), (145, 38, 168)]
        Image.new('RGB', (36, 44), colors[3]).save(folder / '03.tif')
        Image.new('RGB', (36, 44), colors[0]).save(folder / '01.tif')
        Image.new('RGB', (36, 44), colors[1]).save(folder / '02.TIFF', save_all=True,
                                                   append_images=[Image.new('RGB', (36, 44), colors[2])])
        inputs = sorted(folder.glob('0*'))
        digests = [hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs]
        workspace = LegacyWorkspace.import_tiff_folder(folder)
        print(f'Testing imported isolated batch {workspace.batch_id}.', flush=True)
        published = workspace.request('published')
        assert published['batch']['state'] == 'READY'
        documents = published['documents']
        assert [doc['value'] for doc in documents] == ['', '', '']
        assert [doc['ocr_outcome'] for doc in documents] == ['', '', '']
        assert [hashlib.sha256(Path(doc['image']).read_bytes()).hexdigest() for doc in documents] == digests

        root = Tk()
        root.withdraw()
        try:
            app = ValidationApp(root, workspace, legacy=True)
            app.open_button.invoke()
            assert app.active and len(app.records) == 3 and app.position == 1
            assert [app.documents.item(item, 'values') for item in app.documents.get_children()] == [
                ('Pending', ''), ('Pending', ''), ('Pending', '')]
            app.ocr_filter.current(2)
            app.ocr_filter.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.documents.get_children() == () and app.no_ocr_matches.winfo_manager() == 'pack'
            app.ocr_filter.current(0)
            app.ocr_filter.event_generate('<<ComboboxSelected>>')
            root.update()
            assert app.documents.get_children() == ('1', '2', '3') and not app.no_ocr_matches.winfo_manager()
            app.review_tabs.select(app.thumbnail_tab)
            root.update()
            for key, color in zip(((1, 0), (2, 0), (2, 1), (3, 0)), colors, strict=True):
                app.thumbnail_buttons[key].invoke()
                assert app.position == key[0] and app.page_index == key[1]
                assert app.scan.getpixel((0, 0)) == color and app.value.get() == ''
            app.value.set('1234')
            app.confirm_button.invoke()
            app.pause_button.invoke()
            check_published(workspace, 'PAUSED', False, [('', 1), ('', 1), ('1234', 0)], {'PAUSED': 'PAUSED'})
        finally:
            root.destroy()
        assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs] == digests
    assert hashlib.sha256(template.read_bytes()).hexdigest() == template_hash
    print(f'PASS: imported batch {workspace.batch_id} opened in DataValidation with three documents and four TIFF pages.')


def exercise_multiple_fields(workspace):
    source = Path('.local/documents/1001/Data.mdb')
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        app.open_button.invoke()
        assert app.active and app.scan is not None and len(app.records) == 2
        fields = {item['name']: item['id'] for item in app.records[0]['fields']}
        reference, box = fields['REFERENCE'], fields['BOX_CODE']
        assert set(app.field_inputs) == {reference, box} and reference != box
        app.field_buttons[reference].invoke()
        assert 'exactly four digits' in app.note.cget('text')
        app.field_inputs[box].set('1234')
        app.field_buttons[box].invoke()
        assert 'exactly three digits' in app.note.cget('text')
        pending = workspace.request('read')['documents'][0]
        assert [(f['value'], f['status']) for f in pending['fields']] == [('ABCD', 1), ('BAD', 1)]
        app.field_inputs[box].set('101')
        app.field_inputs[reference].set('1234')
        app.review_tabs.select(app.thumbnail_tab)
        root.update()
        app.thumbnail_buttons[2, 0].invoke()
        assert app.position == 2 and app.field_inputs[reference].get() == 'WXYZ'
        app.review_tabs.select(app.thumbnail_tab)
        app.thumbnail_buttons[1, 0].invoke()
        assert app.position == 1 and app.field_inputs[reference].get() == '1234'
        assert app.field_inputs[box].get() == '101'
        app.field_buttons[reference].invoke()
        assert app.field_inputs[box].get() == '101'
        app.pause_button.invoke()
        published = workspace.request('published')
        assert published['batch']['state'] == 'PAUSED' and not published['batch']['locked']
        assert [(f['value'], f['status']) for f in published['documents'][0]['fields']] == [('1234', 0), ('BAD', 1)]
        assert published['documents'][0]['status'] == 1 and published['batch']['confirmed'] == 0
    finally:
        root.destroy()

    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, LegacyWorkspace(workspace.batch_id), legacy=True)
        app.open_button.invoke()
        assert app.active and app.position == 1
        assert app.field_inputs[reference].get() == '1234' and app.field_inputs[box].get() == 'BAD'
        app.field_inputs[box].set('101')
        app.field_buttons[box].invoke()
        assert app.records[0]['status'] == 0
        app.next.invoke()
        app.field_inputs[reference].set('5678')
        app.field_buttons[reference].invoke()
        assert app.finish_button.instate(('disabled',))
        app.field_inputs[box].set('202')
        app.field_buttons[box].invoke()
        assert app.finish_button.instate(('!disabled',))
        app.finish_button.invoke()
        published = workspace.request('published')
        assert published['batch']['state'] == 'DONE' and not published['batch']['locked']
        assert [[(f['name'], f['value'], f['status']) for f in doc['fields']] for doc in published['documents']] == [
            [('REFERENCE', '1234', 0), ('BOX_CODE', '101', 0)],
            [('REFERENCE', '5678', 0), ('BOX_CODE', '202', 0)],
        ]
    finally:
        root.destroy()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    print(f'PASS: batch {workspace.batch_id} persisted four individually confirmed fields across two Jet documents.')


def exercise_picker(workspace):
    source = Path('.local/documents/1001/Data.mdb')
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    root = Tk()
    root.withdraw()
    try:
        app = ValidationApp(root, workspace, legacy=True)
        fill = workspace.snapshot['batch']['lookup_fill']
        assert workspace.snapshot['batch']['picker'] or fill
        app.open_button.invoke()
        assert app.active and app.scan is not None
        field_ids = {field['name']: field['id'] for field in app.records[0]['fields']}
        reference, box = field_ids['REFERENCE'], field_ids.get('BOX_CODE')

        def submit(prefix):
            if fill:
                app.field_inputs[reference].set(prefix)
                app.field_buttons[reference].invoke()
            else:
                app.value.set(prefix)
                app.confirm_button.invoke()

        def field_values(document):
            return [(f['value'], f['status']) for f in document['fields']]

        pending = [('ABCD', 1), ('BAD', 1)] if fill else [('ABCD', 1)]
        submit('99')
        assert 'No matching references' in app.note.cget('text')
        first = workspace.request('read')['documents'][0]
        assert field_values(first) == pending
        if fill:
            submit('77')
            assert 'invalid box code' in app.note.cget('text')
            assert field_values(workspace.request('read')['documents'][0]) == pending

        def confirm_with_picker(code):
            seen = []
            shown_box_codes = []

            def operate_dialog():
                dialog = next((w for w in root.winfo_children()
                               if isinstance(w, LookupDialog) and w.winfo_viewable()), None)
                if dialog is None:
                    root.after(25, operate_dialog)
                    return
                seen.extend(dialog.table.get_children())
                if 'box_code' in dialog.table['columns']:
                    shown_box_codes.extend(dialog.table.set(key, 'box_code') for key in seen)
                if code in seen:
                    dialog.table.selection_set(code)
                    dialog.ok()
                else:
                    dialog.cancel()

            job = root.after(25, operate_dialog)
            try:
                submit('12')
            finally:
                root.after_cancel(job)
            assert seen == ['1234', '1256'], seen
            assert shown_box_codes == (['101', '306'] if fill else [])

        confirm_with_picker(None)
        assert 'Lookup canceled' in app.note.cget('text')
        first = workspace.request('read')['documents'][0]
        assert field_values(first) == pending
        try:
            workspace.confirm(workspace.batch_id, 1, '12', selection='5678', field_id=reference)
        except WorkflowError as error:
            assert 'no longer available' in str(error)
        else:
            raise AssertionError('A nonmatching selection was accepted.')
        if fill:
            try:
                workspace.confirm(workspace.batch_id, 1, '12', selection='1256', selection_box='999', field_id=reference)
            except WorkflowError as error:
                assert 'result changed' in str(error)
            else:
                raise AssertionError('A lookup row with stale displayed values was accepted.')
            assert field_values(workspace.request('read')['documents'][0]) == pending
            app.field_inputs[box].set('999')
        confirm_with_picker('1256')
        if fill:
            assert app.field_inputs[reference].get() == '1256' and app.field_inputs[box].get() == '306'
            assert field_values(workspace.request('read')['documents'][0]) == [('1256', 0), ('306', 0)]
            assert field_values(workspace.request('published')['documents'][0]) == pending
            app.pause_button.invoke()
            paused = workspace.request('published')
            assert paused['batch']['state'] == 'PAUSED' and not paused['batch']['locked']
            assert field_values(paused['documents'][0]) == [('1256', 0), ('306', 0)]
            app.open_button.invoke()
            assert app.position == 2
        else:
            assert app.value.get() == '1256'
            app.next.invoke()
        submit('56')
        if fill:
            assert app.field_inputs[reference].get() == '5678', app.note.cget('text')
            assert app.field_inputs[box].get() == '202'
        else:
            assert app.value.get() == '5678', app.note.cget('text')
        app.finish_button.invoke()
        check_published(workspace, 'DONE', False, [('1256', 0), ('5678', 0)],
                        {'DONE': 'DONE'})
        if fill:
            assert [field_values(doc) for doc in workspace.request('published')['documents']] == [
                [('1256', 0), ('306', 0)], [('5678', 0), ('202', 0)],
            ]
    finally:
        root.destroy()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    saved = '1256 / 306 and 5678 / 202' if fill else '1256 and 5678'
    print(f'PASS: batch {workspace.batch_id}; zero and cancel left Jet unchanged; matched values {saved} persisted.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch_id', type=int, nargs='?', help='An unused clone ID. Omit to create a clone.')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--scripted', action='store_true', help='Create a new scripted lookup fixture batch.')
    modes.add_argument('--hooks', action='store_true', help='Create a fixture batch with PreProc and PostProc messages.')
    modes.add_argument('--workflow', action='store_true', help='Create a fixture batch with a different process ID and status names.')
    modes.add_argument('--picker', action='store_true', help='Create a fixture batch with lookup results.')
    modes.add_argument('--multi', action='store_true', help='Create a fixture batch with two fields per document.')
    modes.add_argument('--fill', action='store_true', help='Create a fixture batch with multi-field lookup fill.')
    modes.add_argument('--pdf', action='store_true', help='Run the completed-batch PDF export fixture test.')
    modes.add_argument('--pages', action='store_true', help='Create a disposable batch for multipage TIFF review.')
    modes.add_argument('--grouped', action='store_true', help='Test multiple TIFF files under one document.')
    modes.add_argument('--regroup', action='store_true', help='Test moving a TIFF page between documents.')
    modes.add_argument('--split', action='store_true', help='Test splitting a document at a TIFF page.')
    modes.add_argument('--import-tiffs', action='store_true', help='Import and open a synthetic TIFF folder.')
    args = parser.parse_args()
    if args.batch_id and (args.scripted or args.hooks or args.workflow or args.picker or args.multi or args.fill
                          or args.pages or args.grouped or args.regroup or args.split or args.import_tiffs):
        parser.error('Omit creation options when testing a specific existing batch.')
    if args.import_tiffs:
        exercise_tiff_import()
        raise SystemExit(0)
    if args.workflow:
        workspace = LegacyWorkspace.create(process_name='Fixture correction', process_id=300000000 + secrets.randbelow(90000000),
                                           statuses=CUSTOM_STATUSES)
        print(f'Configured process {workspace.process_id}.', flush=True)
    else:
        workspace = LegacyWorkspace(args.batch_id) if args.batch_id else LegacyWorkspace.create(
            scripted=args.scripted, hooks=args.hooks, picker=args.picker, multi=args.multi, fill=args.fill,
            grouped=args.grouped or args.regroup or args.split)
    print(f'Testing isolated legacy batch {workspace.batch_id}.', flush=True)
    if args.split:
        exercise_split(workspace)
    elif args.multi:
        exercise_multiple_fields(workspace)
    elif args.picker or args.fill:
        exercise_picker(workspace)
    elif args.workflow:
        exercise(workspace, CUSTOM_STATUSES)
    else:
        exercise(workspace, verify_export=args.pdf or args.grouped or args.regroup,
                 verify_pages=args.pages or args.grouped or args.regroup,
                 verify_grouped=args.grouped or args.regroup, verify_regroup=args.regroup)
