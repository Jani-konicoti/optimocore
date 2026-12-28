from argparse import ArgumentParser
from tkinter import Tk

from datavalidation_app.legacy import CUSTOM_STATUSES, LegacyWorkspace
from datavalidation_app.pdf_export import export_batch
from datavalidation_app.monitor import MonitorPanel
from datavalidation_app.store import WorkflowError, Workspace
from datavalidation_app.ui import ValidationApp, open_picked_review


if __name__ == '__main__':
    parser = ArgumentParser(description='Standalone Optimo Data Validation')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--legacy-fixture', metavar='MODE_OR_BATCH_ID',
                      help='Create or reopen a disposable SQL Server and Jet fixture batch.')
    mode.add_argument('--export-pdf', metavar='BATCH_ID', type=int,
                      help='Export a completed isolated legacy batch to PDFs.')
    mode.add_argument('--monitor', action='store_true', help='Open the read-only isolated SQL batch Monitor.')
    mode.add_argument('--batch-picker', action='store_true', help='Choose an eligible DataValidation job and batch.')
    mode.add_argument('--import-tiff-folder', metavar='FOLDER', help='Import and open TIFFs on the isolated fixture.')
    mode.add_argument('--import-tiff-files', metavar='FILE', nargs='+', help='Import selected TIFF documents on the isolated fixture.')
    mode.add_argument('--watch-zip-folder', metavar='FOLDER', help='Watch a local folder for TIFF ZIPs on the isolated fixture.')
    ocr = parser.add_mutually_exclusive_group()
    ocr.add_argument('--ocr-results', metavar='FILE',
                     help='Prefill pending references from UTF-8 filename|reference OCR results.')
    ocr.add_argument('--windows-ocr', action='store_true',
                     help='Read TIFF pages with Windows OCR and prefill unambiguous references.')
    parser.add_argument('--barcode-results', metavar='FILE',
                        help='Group TIFFs into documents using ordered CodeReader results.')
    parser.add_argument('--barcode-fields', action='store_true',
                        help='Recognize complete barcodes for review, or use supplied --barcode-results.')
    parser.add_argument('--ocr-results-format', choices=('reference', 'standard'),
                        help='Use standard for OCR_Standard filename|template|result rows.')
    parser.add_argument('--process-name', help='Select the legacy process name. Default: REA Validation.')
    parser.add_argument('--process-id', type=int, help='Set or verify the selected legacy process ID.')
    parser.add_argument('--classic-review', action='store_true',
                        help='Use the Italian reference layout in the DataValidation workspace.')
    parser.add_argument('--statuses', nargs=4, metavar=('START', 'ACTIVE', 'PAUSED', 'DONE'),
                        help='SQL status names for a new-workflow fixture batch.')
    args = parser.parse_args()
    importing = bool(args.import_tiff_folder or args.import_tiff_files)
    if args.ocr_results and not importing:
        parser.error('--ocr-results requires --import-tiff-folder or --import-tiff-files.')
    if args.windows_ocr and not importing:
        parser.error('--windows-ocr requires --import-tiff-folder or --import-tiff-files.')
    if args.barcode_results and not importing:
        parser.error('--barcode-results requires --import-tiff-folder or --import-tiff-files.')
    if args.barcode_fields and not importing:
        parser.error('--barcode-fields requires --import-tiff-folder or --import-tiff-files.')
    if args.ocr_results_format and not args.ocr_results:
        parser.error('--ocr-results-format requires --ocr-results.')
    selectors = dict(process_name=args.process_name, process_id=args.process_id)
    if args.statuses and args.legacy_fixture != 'new-workflow':
        parser.error('--statuses requires --legacy-fixture new-workflow.')
    if any(value is not None for value in selectors.values()) and (
        not (args.legacy_fixture or args.export_pdf)
        or args.legacy_fixture in ('new', 'new-scripted', 'new-hooks', 'new-picker', 'new-multi', 'new-fill',
                                   'new-grouped', 'new-fields', 'new-field-scopes', 'new-text-fields', 'new-numeric-fields',
                                   'new-numeric-codes', 'new-compact-dates', 'new-setright', 'new-barcode-fields', 'new-optional-fields',
                                   'new-dependent-list', 'new-demo-review', 'new-customer-review')
    ):
        parser.error('Process options require a fixture batch ID or new-workflow.')
    try:
        if args.watch_zip_folder:
            from datavalidation_app.zip_intake import watch_zip_folder
            try:
                watch_zip_folder(args.watch_zip_folder)
            except KeyboardInterrupt:
                pass
            raise SystemExit(0)
        if args.monitor:
            root = Tk()
            root.title('Optimo Monitor')
            root.geometry('1120x720')
            root.minsize(800, 500)
            panel = MonitorPanel(root)
            panel.pack(fill='both', expand=True)
            panel.refresh()
            root.mainloop()
            raise SystemExit(0)
        if args.batch_picker:
            from datavalidation_app.batch_picker import BatchPicker

            root = Tk()
            BatchPicker(root, lambda workspace: open_picked_review(
                root, workspace, classic_review=args.classic_review)).pack(fill='both', expand=True)
            root.mainloop()
            raise SystemExit(0)
        if args.export_pdf is not None:
            destination = export_batch(LegacyWorkspace(args.export_pdf, **selectors))
            print(f'Exported PDFs to {destination}')
            raise SystemExit(0)
        if importing:
            importer = LegacyWorkspace.import_tiff_files if args.import_tiff_files else LegacyWorkspace.import_tiff_folder
            workspace = importer(
                args.import_tiff_files or args.import_tiff_folder, ocr_results=args.ocr_results,
                ocr_results_format=args.ocr_results_format or 'reference', windows_ocr=args.windows_ocr,
                barcode_results=args.barcode_results, barcode_fields=args.barcode_fields)
            print(f'Imported isolated legacy batch {workspace.batch_id}.', flush=True)
        elif args.legacy_fixture in ('new', 'new-scripted', 'new-hooks', 'new-workflow', 'new-picker', 'new-multi',
                                   'new-fill', 'new-grouped', 'new-fields', 'new-field-scopes', 'new-text-fields',
                                   'new-numeric-fields', 'new-numeric-codes', 'new-compact-dates', 'new-setright', 'new-barcode-fields',
                                   'new-optional-fields', 'new-dependent-list', 'new-demo-review', 'new-customer-review'):
            workspace = LegacyWorkspace.create(scripted=args.legacy_fixture == 'new-scripted',
                                               hooks=args.legacy_fixture == 'new-hooks',
                                               picker=args.legacy_fixture == 'new-picker',
                                               multi=args.legacy_fixture == 'new-multi',
                                               fill=args.legacy_fixture == 'new-fill',
                                               grouped=args.legacy_fixture == 'new-grouped',
                                               job_fields=args.legacy_fixture == 'new-fields',
                                               field_scopes=args.legacy_fixture == 'new-field-scopes',
                                               text_fields=args.legacy_fixture == 'new-text-fields',
                                               numeric_fields=args.legacy_fixture == 'new-numeric-fields',
                                               numeric_codes=args.legacy_fixture == 'new-numeric-codes',
                                               compact_dates=args.legacy_fixture == 'new-compact-dates',
                                               setright=args.legacy_fixture == 'new-setright',
                                               barcode_fields=args.legacy_fixture == 'new-barcode-fields',
                                               optional_fields=args.legacy_fixture == 'new-optional-fields',
                                               dependent_list=args.legacy_fixture == 'new-dependent-list',
                                               demo_review=args.legacy_fixture == 'new-demo-review',
                                               customer_review=args.legacy_fixture == 'new-customer-review',
                                               statuses=(args.statuses or CUSTOM_STATUSES)
                                               if args.legacy_fixture == 'new-workflow' else None,
                                               **selectors)
            print(f'Created isolated legacy batch {workspace.batch_id}.')
        elif args.legacy_fixture:
            workspace = LegacyWorkspace(int(args.legacy_fixture), **selectors)
        else:
            workspace = Workspace()
    except (ValueError, WorkflowError) as error:
        parser.exit(1, f'{error}\n')
    root = Tk()
    try:
        app = ValidationApp(root, workspace, legacy=bool(args.legacy_fixture or importing),
                            classic_review=args.classic_review)
        if importing:
            app.run(app.open_batch)
    except WorkflowError as error:
        root.destroy()
        parser.exit(1, f'{error}\n')
    root.mainloop()
