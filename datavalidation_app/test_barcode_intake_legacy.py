"""Replay configured barcode review from TIFF intake to Monitor and PDF export."""

from argparse import ArgumentParser
from hashlib import sha256
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory
from tkinter import Tk, Toplevel

from PIL import Image, ImageDraw, ImageOps
from reportlab.graphics.barcode.code128 import Code128
from reportlab.graphics.barcode.code39 import Standard39

from datavalidation_app.barcode_import import (
    BARCODE, group_frame_reads, read_barcode_frames, read_barcode_rows, write_codereader_results,
)
from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import LegacyMonitor
from datavalidation_app.test_field_scopes_legacy import values
from datavalidation_app.test_legacy import check_export
from datavalidation_app.test_monitor_legacy import fingerprint_source
from datavalidation_app.test_ocr_legacy import import_with_controls
from datavalidation_app.test_review_workspace import invoke
from datavalidation_app.test_text_fields_legacy import expect_rejected
from datavalidation_app.ui import ValidationApp

ROOT = Path(__file__).resolve().parents[1]


def run_original_reader(directory, scan_count):
    powershell = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run(
        [str(powershell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
         '-File', str(ROOT / 'scripts/Read-CodeReader.ps1'), '-FrameDirectory', str(directory)],
        cwd=directory, capture_output=True, check=True, timeout=60 + 10 * scan_count,
    )
    return Path(directory) / '4ServiceBarcodeRecognition.txt'


def read_original_barcode_frames(scans):
    """Adapt the original's one-row-per-file output for per-frame comparison."""
    with TemporaryDirectory(prefix='barcode-reference-', dir=ROOT / '.local') as directory:
        frames = []
        for scan in scans:
            with Image.open(scan) as source:
                for index in range(source.n_frames):
                    source.seek(index)
                    frame = Path(directory) / f'{len(frames):08d}.tif'
                    with source.convert('RGB') as image:
                        image.save(frame)
                    frames.append(frame)
        return read_barcode_rows(run_original_reader(directory, len(frames)), frames)


def draw_barcode(image, digits, y, *, code128=False):
    barcode = Code128(digits) if code128 else Standard39(digits, checksum=0)
    barcode.validate()
    barcode.encode()
    draw = ImageDraw.Draw(image)
    x = 45
    for symbol in barcode.decompose():
        if code128:
            width = 4 * (ord(symbol.lower()) - ord('a') + 1)
            black = symbol.isupper()
        else:
            width = 9 if symbol.isupper() else 3
            black = symbol.lower() == 'b'
        if black:
            draw.rectangle((x, y, x + width - 1, y + 95), fill='black')
        x += width


def compare_readers(scans, short, long, conflict):
    frame_counts = [1, 1, 2, 1, 2]
    with TemporaryDirectory() as directory:
        combined = Path(directory) / 'two-codes.tif'
        with Image.new('RGB', (1120, 485), 'white') as image:
            draw_barcode(image, short, 145)
            draw_barcode(image, conflict, 300, code128=True)
            image.save(combined)
        inputs = [*scans, combined]
        original = read_original_barcode_frames(inputs)
        replacement = read_barcode_frames(inputs, [*frame_counts, 1])
    expected = [set(), {short}, set(), set(), {long}, {short}, {conflict}, {short, conflict}]
    for rows in (original, replacement):
        eligible = [{code for code in row if BARCODE.fullmatch(code)} for row in rows]
        assert eligible == expected, eligible
    assert group_frame_reads(original[:-1], frame_counts) == group_frame_reads(replacement[:-1], frame_counts)
    print('PASS: both readers agreed on all eight TIFF frames, document groups and candidate locations.', flush=True)


def compare_native_rows(short, long):
    with TemporaryDirectory(dir=ROOT / '.local', prefix='barcode-native-') as directory:
        original, replacement = Path(directory) / 'original', Path(directory) / 'replacement'
        original.mkdir()
        replacement.mkdir()
        with Image.new('RGB', (1120, 485), 'white') as blank, blank.copy() as first, blank.copy() as second:
            draw_barcode(first, short, 145)
            draw_barcode(second, long, 145, code128=True)
            blank.save(original / '10-blank.tif')
            with blank.copy() as legacy:
                draw_barcode(legacy, '111111', 145)
                legacy.save(original / '01-legacy-code39.tif')
            first.save(original / '02-code39.TIF')
            second.save(original / '03-code128.tif')
            with first.copy() as two, second.copy() as reversed_two:
                draw_barcode(two, long, 300, code128=True)
                two.save(original / '04-two.tif')
                with two.crop((0, 270, two.width, two.height)) as lower, ImageOps.invert(lower) as inverse:
                    two.paste(inverse, (0, 270))
                    two.save(original / '12-mixed.tif')
                draw_barcode(reversed_two, short, 300)
                reversed_two.save(original / '05-reversed.tif')
            with first.transpose(Image.Transpose.ROTATE_90) as rotated, ImageOps.invert(first) as inverted:
                rotated.save(original / '06-rotate.tif')
                inverted.save(original / '07-invert.tif')
            first.save(original / '08-other-extension.tiff')
            blank.save(original / '09-first-blank.tif', save_all=True, append_images=[first])
            second.save(original / '11-first-code.tif', save_all=True, append_images=[first])
        for scan in original.iterdir():
            copyfile(scan, replacement / scan.name)
        vendor = run_original_reader(original, 12).read_bytes()
        output = write_codereader_results(replacement)
        expected = (
            f'01-legacy-code39.tif|111111\r\n02-code39.TIF|{short}\r\n03-code128.tif|{long}\r\n'
            f'04-two.tif|{short}|{long}\r\n05-reversed.tif|{long}|{short}\r\n'
            f'06-rotate.tif|{short}\r\n07-invert.tif|{short}\r\n'
            f'09-first-blank.tif|\r\n10-blank.tif|\r\n11-first-code.tif|{long}\r\n'
            f'12-mixed.tif|{short}|{long}\r\n'
        ).encode('utf-8')
        assert vendor == expected, vendor
        assert output.read_bytes() == vendor, output.read_bytes()
        expect_rejected(lambda: write_codereader_results(replacement), 'already exists')
        assert output.read_bytes() == vendor
    print('PASS: eleven native CodeReader result rows matched byte for byte.', flush=True)


def exercise(*, recognize=False, compare_original=False):
    source = fingerprint_source()
    manual = '000000345678'
    short = '000000123456'
    long = '00123456789012345679'
    conflict = '99987654321098765432'
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        scans = []
        samples = [(manual, '1234'), (short, '5678'), ('', ''), (long, '9012')]
        if recognize:
            samples.append((conflict, '3456'))
        for index, (barcode, reference) in enumerate(samples, 1):
            scan = folder / f'{index:02}.tif'
            frame = Image.new('RGB', (1120, 485), (255, 255, 240 + index))
            ImageDraw.Draw(frame).text((30, 40), f'Reference {reference}\nComplete barcode {barcode}', fill='black')
            if recognize and index == 2:
                draw_barcode(frame, short, 145)
            if recognize and index == 4:
                draw_barcode(frame, long, 145, code128=True)
            if recognize and index == 5:
                draw_barcode(frame, short, 145)
                second = Image.new('RGB', frame.size, 'white')
                draw_barcode(second, conflict, 145, code128=True)
                frame.save(scan, save_all=True, append_images=[second])
            elif index == 3:
                frame.save(scan, save_all=True, append_images=[Image.new('RGB', frame.size, 'lavender')])
            else:
                frame.save(scan)
            scans.append(scan)
        digests = [sha256(scan.read_bytes()).digest() for scan in scans]
        if compare_original:
            compare_readers(scans, short, long, conflict)
            compare_native_rows(short, long)
        results = None
        if not recognize:
            results = folder / 'CodeReader.txt'
            results.write_text(f'01.tif|bad\n02.tif|{short}\n03.tif|\n04.tif|{long}\n', encoding='utf-8')
            expect_rejected(lambda: LegacyWorkspace.import_tiff_folder(folder, barcode_results=results, barcode_fields=True),
                            '12 or 20 digits')
            results.write_text(f'01.tif|\n02.tif|{short}\n03.tif|\n04.tif|{long}\n', encoding='utf-8')
        root = Tk()
        root.withdraw()
        try:
            app = import_with_controls(root, folder, barcode_results=results, barcode_fields=True, windows_ocr=False)
            workspace = app.workspace
            batch_id = workspace.batch_id
            print(f'Testing configured barcode intake on {batch_id}.', flush=True)
            monitor = LegacyMonitor()
            job = monitor.job_definition(batch_id)
            assert [field['name'] for field in job['fields']] == ['REFERENCE', 'BARCODECOMPLETO', 'BARCODE']
            assert app.active and 'Job Barcode review fixture' in app.batch_header.cget('text')
            assert [len(doc['images']) for doc in app.records] == [1, 2, 1] + ([1] if recognize else [])
            assert [sha256(Path(path).read_bytes()).digest()
                    for doc in app.records for path in doc['images']] == digests
            initial = values(workspace.request('published'))
            expected_initial = [('', 1), (short, 1), (long, 1)] + ([('', 1)] if recognize else [])
            assert [row['BARCODECOMPLETO'] for row in initial] == expected_initial, initial
            assert [row['BARCODE'] for row in initial] == [('', 1)] * len(expected_initial)
            ids = {field['name']: field['id'] for field in app.records[0]['fields']}
            invoke(app, 'Unresolved documents…')
            queue = app.exceptions_window
            assert len(queue.positions) == len(expected_initial)
            assert root.grab_current() is None

            def confirm(name, value):
                field = ids[name]
                app.field_inputs[field].set(value)
                app.field_buttons[field].invoke()

            confirm('BARCODECOMPLETO', '')
            assert 'exactly 12 or 20 digits' in app.note.cget('text')
            assert values(workspace.request('read')) == initial
            expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
            if recognize:
                app.show_document(4)
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == ''
                assert any(widget.cget('text') == 'Check scan' for widget in app.multi_editor.winfo_children()
                           if 'text' in widget.keys())
                field = next(field for field in app.records[3]['fields'] if field['name'] == 'BARCODECOMPLETO')
                assert set(field['ocr_value'].split('|')) == {short, conflict}
                assert 'Conflicting barcodes' in queue.table.item('4', 'values')[0]
                assert 'Barcode missing' in queue.table.item('1', 'values')[0]
                locations = app.records[3]['barcode_locations']
                assert {(hit['value'], hit['frame']) for hit in locations} == {(short, 0), (conflict, 1)}
                app.root.geometry('900x620')
                root.update()
                chooser = app.barcode_candidates
                assert chooser.winfo_viewable()
                assert chooser.winfo_rootx() + chooser.winfo_width() <= app.root.winfo_rootx() + app.root.winfo_width()
                assert chooser.winfo_rooty() + chooser.winfo_height() <= app.root.winfo_rooty() + app.root.winfo_height()
                app.field_inputs[ids['REFERENCE']].set('3456')
                app.barcode_candidates.current(1)
                app.barcode_candidates.event_generate('<<ComboboxSelected>>')
                assert app.page_index == 1 and app.scan_pages[1][1] == 1
                assert 'Page 2/2' in app.scan_status.cget('text'), app.scan_status.cget('text')
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == conflict
                assert app.field_inputs[ids['REFERENCE']].get() == '3456'
                assert app.field_inputs[ids['BARCODE']].get() == ''
                assert values(workspace.request('read')) == initial, 'Preview must not confirm either field.'
                app.barcode_candidates.current(0)
                app.barcode_candidates.event_generate('<<ComboboxSelected>>')
                assert app.page_index == 0 and app.field_inputs[ids['BARCODECOMPLETO']].get() == short
            review = [(2, '5678', short), (3, '9012', long)]
            if not recognize:
                review.insert(0, (1, '1234', manual))
            for position, reference, barcode in review:
                if app.position != position:
                    app.show_document(position)
                confirm('REFERENCE', reference)
                confirm('BARCODECOMPLETO', barcode)
            if recognize:
                app.show_document(2)
                confirm('BARCODE', short)
            staged = values(workspace.request('read'))
            unresolved = [('', 1)] if recognize else []
            first_full = ('', 1) if recognize else (manual, 0)
            first_derived = ('', 1) if recognize else (manual, 1)
            assert [row['BARCODECOMPLETO'] for row in staged] == [first_full, (short, 0), (long, 0)] + unresolved
            assert [row['BARCODE'] for row in staged] == [first_derived, (short, 0 if recognize else 1), (long[3:], 1)] + unresolved
            assert values(workspace.request('published')) == initial
            if recognize:
                assert set(queue.positions.values()) == {1, 3, 4}
                app.show_document(1)
                app.field_inputs[ids['REFERENCE']].set('1234')
                queue.next.invoke()
                assert app.position == 3, 'The queue should skip fully confirmed document 2.'
                queue.next.invoke()
                assert app.position == 4 and app.field_inputs[ids['REFERENCE']].get() == '3456'
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == short
                assert queue.next.instate(('disabled',))
                queue.previous.invoke()
                assert app.position == 3
                queue.previous.invoke()
                assert app.position == 1 and app.field_inputs[ids['REFERENCE']].get() == '1234'
                assert queue.previous.instate(('disabled',))
                assert values(workspace.request('read')) == staged
            expect_rejected(lambda: workspace.finish(batch_id), 'Confirm every document')
            invoke(app, 'Pause batch')
            app.root.destroy()

            reopened = LegacyWorkspace(batch_id)
            published = reopened.request('published')
            assert published['batch']['state'] == 'PAUSED' and not published['batch']['locked']
            assert values(published) == staged
            app = ValidationApp(Toplevel(root), reopened, legacy=True)
            app.open_batch()
            assert values(reopened.request('read')) == staged
            invoke(app, 'Unresolved documents…')
            queue = app.exceptions_window
            assert set(queue.positions.values()) == ({1, 3, 4} if recognize else {1, 2, 3})
            expected_barcodes = [manual, short, long[3:]]
            if recognize:
                app.show_document(1)
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == ''
                confirm('REFERENCE', '1234')
                confirm('BARCODECOMPLETO', manual)
                app.show_document(4)
                expect_rejected(lambda: reopened.finish(batch_id), 'Confirm every document')
                field = next(field for field in app.records[3]['fields'] if field['name'] == 'BARCODECOMPLETO')
                assert set(field['ocr_value'].split('|')) == {short, conflict}
                assert app.records[3]['barcode_locations'] == locations
                app.barcode_candidates.current(1)
                app.barcode_candidates.event_generate('<<ComboboxSelected>>')
                assert app.page_index == 1
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == conflict
                assert app.field_inputs[ids['BARCODE']].get() == ''
                confirm('REFERENCE', '3456')
                confirm('BARCODECOMPLETO', conflict)
                row = values(reopened.request('read'))[3]
                assert row['BARCODECOMPLETO'] == (conflict, 0) and row['BARCODE'] == (conflict[3:], 1)
                expected_barcodes.append(conflict[3:])
            for position, expected in enumerate(expected_barcodes, 1):
                if app.position != position:
                    app.show_document(position)
                assert app.field_inputs[ids['BARCODE']].get() == expected
                confirm('BARCODE', expected)
            invoke(app, 'Complete batch')
            assert not queue.positions and queue.summary.cget('text') == 'No unresolved documents.'
            assert reopened.request('published')['batch']['state'] == 'DONE'
            invoke(app, 'Export PDFs')
            check_export(reopened)
            snapshot = monitor.batch_snapshot(batch_id)
            assert snapshot['batch']['sql_state'] == 'EXPORTED' and not snapshot['batch']['locked']
            assert snapshot['batch']['declared_documents'] == len(expected_barcodes)
            assert [row['BARCODE'] for row in values(snapshot)] == [(code, 0) for code in expected_barcodes]
            if recognize:
                app.show_document(4)
                app.barcode_candidates.current(0)
                app.barcode_candidates.event_generate('<<ComboboxSelected>>')
                assert app.page_index == 0
                assert app.field_inputs[ids['BARCODECOMPLETO']].get() == conflict, 'Read-only preview changed a value.'
            assert [sha256(scan.read_bytes()).digest() for scan in scans] == digests
        finally:
            root.destroy()
            assert fingerprint_source() == source, 'Source batch 1001 changed.'
    print(f'PASS: {batch_id} imported, corrected a missing barcode, reopened pending derivations and exported.')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--recognize', action='store_true', help='Decode the synthetic TIFFs with the replacement reader.')
    parser.add_argument('--compare-original', action='store_true', help='Compare both readers before running recognition intake.')
    args = parser.parse_args()
    exercise(recognize=args.recognize or args.compare_original, compare_original=args.compare_original)
