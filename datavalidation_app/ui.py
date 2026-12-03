import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import simpledialog, ttk

from datavalidation_app.pdf_export import export_batch, order_pages
from datavalidation_app.monitor import MonitorPanel
from datavalidation_app.store import WorkflowError

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None

FIXTURE_IMAGES = Path(__file__).resolve().parents[1] / '.local' / 'documents' / '1001'


class LookupDialog(simpledialog.Dialog):
    def __init__(self, parent, prefix, choices):
        self.prefix = prefix
        self.choices = choices
        self.fills_row = 'box_code' in choices[0]
        super().__init__(parent, title='Choose a reference')

    def body(self, parent):
        content = ttk.Frame(parent, padding=(12, 8))
        content.pack(fill='both', expand=True)
        ttk.Label(content, text=f'{len(self.choices)} matches for {self.prefix}').pack(anchor='w')
        if self.fills_row:
            ttk.Label(content, text='The selected row saves both the reference and box code.').pack(anchor='w', pady=(2, 0))
        results = ttk.Frame(content)
        results.pack(fill='both', expand=True, pady=(8, 0))
        columns = ('code', 'box_code', 'description') if self.fills_row else ('code', 'description')
        self.table = ttk.Treeview(results, columns=columns, show='headings',
                                  selectmode='browse', height=min(8, len(self.choices)))
        self.table.heading('code', text='Reference')
        self.table.heading('description', text='Description')
        self.table.column('code', width=95, stretch=False)
        if self.fills_row:
            self.table.heading('box_code', text='Box code')
            self.table.column('box_code', width=80, stretch=False)
        self.table.column('description', width=260)
        self.table.pack(side='left', fill='both', expand=True)
        scroll = ttk.Scrollbar(results, orient='vertical', command=self.table.yview)
        scroll.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=scroll.set)
        for choice in self.choices:
            self.table.insert('', 'end', iid=choice['code'], values=tuple(choice[key] for key in columns))
        first = self.choices[0]['code']
        self.table.selection_set(first)
        self.table.focus(first)
        self.table.bind('<Double-1>', self.accept_row)
        return self.table

    def buttonbox(self):
        controls = ttk.Frame(self, padding=(16, 0, 16, 12))
        controls.pack(fill='x')
        ttk.Button(controls, text='Cancel', command=self.cancel).pack(side='right')
        label = 'Save selected values' if self.fills_row else 'Use selected'
        ttk.Button(controls, text=label, command=self.ok).pack(side='right', padx=(0, 8))
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)

    def accept_row(self, event):
        row = self.table.identify_row(event.y)
        if row:
            self.table.selection_set(row)
            self.ok()

    def validate(self):
        return bool(self.table.selection())

    def apply(self):
        self.result = self.table.selection()[0]


class ValidationApp:
    def __init__(self, root, workspace, *, legacy=False):
        self.root = root
        self.workspace = workspace
        self.legacy = legacy
        self.batch_id = None
        self.position = None
        self.records = []
        self.scan = None
        self.scan_preview = None
        self.scan_document = None
        self.scan_pages = []
        self.page_index = self.page_count = 0
        self.document_drafts = {}
        self.thumbnail_buttons = {}
        self.thumbnail_drag = None
        self.thumbnail_drop_target = None
        self.thumbnail_selection = tk.StringVar(master=root)
        self.field_inputs = {}
        self.field_buttons = {}
        self.value = tk.StringVar()
        root.title('Optimo Data Validation')
        root.geometry('1120x720')
        root.minsize(900, 620)

        ttk.Style().configure('Title.TLabel', font=('Segoe UI', 21, 'bold'))
        ttk.Style().configure('Section.TLabel', font=('Segoe UI', 13, 'bold'))
        parent = root
        if legacy:
            self.tabs = ttk.Notebook(root)
            self.tabs.pack(fill='both', expand=True)
            parent = ttk.Frame(self.tabs)
            self.tabs.add(parent, text='Data Validation')
            self.monitor = MonitorPanel(self.tabs)
            self.tabs.add(self.monitor, text='Monitor')
            self.tabs.bind('<<NotebookTabChanged>>', self.refresh_monitor)
        frame = ttk.Frame(parent, padding=(24, 18))
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Data Validation', style='Title.TLabel').pack(anchor='w')
        description = 'Isolated SQL Server and Jet fixture' if legacy else 'Local workspace · Synthetic documents'
        ttk.Label(frame, text=description).pack(anchor='w', pady=(3, 16))
        ttk.Separator(frame).pack(fill='x')

        content = ttk.Panedwindow(frame, orient='horizontal')
        content.pack(fill='both', expand=True, pady=14)
        queue = ttk.Frame(content, padding=(0, 4, 16, 0))
        content.add(queue, weight=1)
        ttk.Label(queue, text='Batch queue', style='Section.TLabel').pack(anchor='w', pady=(0, 8))
        self.queue = ttk.Treeview(queue, columns=('state',), show='tree headings', height=6, selectmode='browse')
        self.queue.heading('#0', text='Batch')
        self.queue.heading('state', text='State')
        self.queue.column('#0', width=144, minwidth=130)
        self.queue.column('state', width=155 if legacy else 92, minwidth=86)
        self.queue.pack(fill='x')
        self.queue.bind('<<TreeviewSelect>>', self.update_open_button)
        self.queue.bind('<Double-1>', lambda _: self.run(self.open_batch))
        self.queue.bind('<Return>', lambda _: self.run(self.open_batch))
        self.open_button = ttk.Button(queue, text='Open batch', command=lambda: self.run(self.open_batch))
        self.open_button.pack(anchor='w', pady=(10, 18))
        ttk.Label(queue, text='Documents', style='Section.TLabel').pack(anchor='w', pady=(0, 8))
        self.documents = ttk.Treeview(queue, columns=('state',), show='tree headings', height=7, selectmode='browse')
        self.documents.heading('#0', text='Document')
        self.documents.heading('state', text='Review')
        self.documents.column('#0', width=144, minwidth=130)
        self.documents.column('state', width=92, minwidth=86)
        self.documents.pack(fill='x')
        self.documents.bind('<<TreeviewSelect>>', self.pick_document)

        review = ttk.Frame(content, padding=(16, 4, 2, 0))
        content.add(review, weight=3)
        toolbar = ttk.Frame(review)
        toolbar.pack(fill='x', pady=(0, 8))
        self.title = ttk.Label(toolbar, text='Document review', style='Section.TLabel')
        self.title.pack(side='left')
        self.next = ttk.Button(toolbar, text='Next', command=lambda: self.run(lambda: self.move(1)))
        self.next.pack(side='right')
        self.previous = ttk.Button(toolbar, text='Previous', command=lambda: self.run(lambda: self.move(-1)))
        self.previous.pack(side='right', padx=(0, 6))
        self.review_tabs = ttk.Notebook(review)
        self.review_tabs.pack(fill='both', expand=True)
        self.scan_tab = ttk.Frame(self.review_tabs)
        self.thumbnail_tab = ttk.Frame(self.review_tabs)
        self.review_tabs.add(self.scan_tab, text='Scan')
        self.review_tabs.add(self.thumbnail_tab, text='Thumbnails')
        self.review_tabs.bind('<<NotebookTabChanged>>', self.show_thumbnails)
        self.thumbnail_drag_hint = ttk.Label(self.thumbnail_tab, text='Drag a page onto another thumbnail to move it.')
        thumbnail_canvas = tk.Canvas(self.thumbnail_tab, height=270, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.thumbnail_tab, orient='vertical', command=thumbnail_canvas.yview)
        scrollbar.pack(side='right', fill='y')
        thumbnail_canvas.pack(side='left', fill='both', expand=True)
        thumbnail_canvas.configure(yscrollcommand=scrollbar.set)
        self.thumbnail_grid = ttk.Frame(thumbnail_canvas, padding=8)
        thumbnail_window = thumbnail_canvas.create_window(0, 0, window=self.thumbnail_grid, anchor='nw')
        thumbnail_canvas.bind('<Configure>', lambda event: thumbnail_canvas.itemconfigure(
            thumbnail_window, width=event.width))
        self.thumbnail_grid.bind('<Configure>', lambda _: thumbnail_canvas.configure(
            scrollregion=thumbnail_canvas.bbox('all')))
        for column in range(3):
            self.thumbnail_grid.columnconfigure(column, weight=1)
        self.thumbnail_hint = ttk.Label(self.thumbnail_grid, text='Open a batch to see its thumbnails.')
        self.thumbnail_hint.grid(row=0, column=0, columnspan=3, sticky='w')
        self.preview = tk.Canvas(self.scan_tab, height=270, background='#e5ebea', highlightthickness=0)
        self.preview.pack(fill='both', expand=True)
        self.preview.bind('<Configure>', lambda _: self.draw_document())
        self.page_controls = ttk.Frame(self.scan_tab)
        self.page_label = ttk.Label(self.page_controls)
        self.page_label.pack(side='left')
        self.split_button = ttk.Button(self.page_controls, text='Split before this page',
                                       command=lambda: self.run(self.split_document))
        if self.legacy:
            self.split_button.pack(side='left', padx=12)
        self.next_scan_page = ttk.Button(self.page_controls, text='Next page', command=lambda: self.move_scan_page(1))
        self.next_scan_page.pack(side='right')
        self.previous_scan_page = ttk.Button(self.page_controls, text='Previous page',
                                             command=lambda: self.move_scan_page(-1))
        self.previous_scan_page.pack(side='right', padx=(0, 6))

        editor = ttk.Frame(review, padding=(0, 14, 0, 0))
        editor.pack(fill='x')
        self.single_editor = ttk.Frame(editor)
        self.single_editor.pack(fill='x')
        self.multi_editor = ttk.Frame(editor)
        ttk.Label(self.single_editor, text='Reference number', style='Section.TLabel').pack(anchor='w')
        self.entry_help = ttk.Label(self.single_editor)
        self.entry_help.pack(anchor='w', pady=(2, 7))
        field = ttk.Frame(self.single_editor)
        field.pack(fill='x')
        self.entry = ttk.Entry(field, width=18, textvariable=self.value, font=('Segoe UI', 12))
        self.entry.pack(side='left', ipady=3)
        self.entry.bind('<Return>', lambda _: self.run(self.confirm))
        self.confirm_button = ttk.Button(field, text='Confirm reference', command=lambda: self.run(self.confirm))
        self.confirm_button.pack(side='left', padx=(8, 0))
        self.approve_missing_button = ttk.Button(field, text='Approve as missing',
                                                  command=lambda: self.run(self.approve_missing))
        self.note = ttk.Label(editor, wraplength=430)
        self.note.pack(anchor='w', pady=(8, 0))
        self.field_message = ttk.Label(editor, wraplength=430)

        ttk.Separator(frame).pack(fill='x', pady=(0, 12))
        footer = ttk.Frame(frame)
        footer.pack(fill='x')
        self.summary = ttk.Label(footer)
        self.summary.pack(side='left')
        self.finish_button = ttk.Button(footer, text='Complete batch', command=lambda: self.run(self.finish))
        self.finish_button.pack(side='right')
        self.pause_button = ttk.Button(footer, text='Pause batch', command=lambda: self.run(self.pause))
        self.pause_button.pack(side='right', padx=(0, 6))
        if self.legacy:
            self.export_button = ttk.Button(footer, text='Export PDFs', command=lambda: self.run(self.export_pdfs))
            self.export_button.pack(side='right', padx=(0, 6))
        self.refresh()

    def refresh_monitor(self, _=None):
        if self.tabs.select() == str(self.monitor):
            self.monitor.refresh()

    def run(self, action):
        try:
            action()
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            self.show_field_message(error.field_message)
        except sqlite3.Error:
            self.note.configure(text='Could not access local storage. Try the action again.', foreground='#94252f')

    def update_open_button(self, _=None):
        selection = self.queue.selection()
        state = self.batch_states.get(selection[0]) if selection else None
        self.open_button.configure(text={'PAUSED': 'Resume batch', 'DONE': 'Review batch',
                                         'EXPORTED': 'Review batch'}.get(state, 'Open batch'),
                                   state='normal' if selection else 'disabled')

    def refresh(self, message=''):
        batches = self.workspace.batches()
        names = {'READY': 'Ready', 'IN_VALIDATION': 'In review', 'PAUSED': 'Paused', 'DONE': 'Done',
                 'EXPORTED': 'Exported'}
        self.batch_states = {str(b['id']): b['state'] for b in batches}
        wanted = self.queue.selection() or tuple(str(b['id']) for b in batches[:1])
        for batch in batches:
            key = str(batch['id'])
            values = (batch.get('sql_state', names[batch['state']]),)
            if self.queue.exists(key):
                self.queue.item(key, values=values)
            else:
                self.queue.insert('', 'end', iid=key, text=f"{key}  {batch['name']}", values=values)
        if wanted:
            self.queue.selection_set(wanted)
        self.update_open_button()
        batch = next((b for b in batches if b['id'] == self.batch_id), None)
        self.lookup_fill = bool(batch and batch.get('lookup_fill'))
        self.entry_hint = ('Enter one to four digits to look up a reference.'
                           if batch and batch.get('picker') else 'Enter the four digits shown on the document.')
        self.records = self.workspace.documents(self.batch_id) if batch else []
        self.active = bool(batch and batch['state'] == 'IN_VALIDATION' and batch.get('editable', True))
        if not self.active:
            self.thumbnail_drag_hint.pack_forget()
        self.position = self.position or (batch['position'] if batch else None)
        self.documents.delete(*self.documents.get_children())
        for document in self.records:
            key = str(document['position'])
            self.documents.insert('', 'end', iid=key, text=f'Document {key}',
                                  values=('Reviewed - reference missing' if self.missing_approved(document) else
                                          'Reference missing' if self.reference_missing(document) else
                                          'Confirmed' if document['status'] == 0 else 'Pending',))
        if self.position:
            self.documents.selection_set(str(self.position))
        self.summary.configure(text=(f"Batch {self.batch_id}  ·  {batch.get('sql_state', names[batch['state']])}  ·  "
                                     f"{batch['confirmed']} of {batch['total']} documents reviewed"
                                     if batch else 'Select a batch to begin.'))
        self.pause_button.configure(state='normal' if self.active else 'disabled')
        self.finish_button.configure(state='normal' if self.active and batch['total'] == batch['confirmed'] else 'disabled')
        if self.legacy:
            can_export = batch and batch['state'] == 'DONE' and not batch['locked']
            self.export_button.configure(state='normal' if can_export else 'disabled')
        self.render_record(message)

    @staticmethod
    def reference_missing(record):
        return bool(record and any(field.get('name') == 'REFERENCE' and field.get('ocr_status') in (2, 3)
                                   for field in record.get('fields', [])))

    @staticmethod
    def missing_approved(record):
        return bool(record and any(field.get('name') == 'REFERENCE' and field.get('ocr_status') == 3
                                   and field.get('status') == 0 for field in record.get('fields', [])))

    def render_record(self, message=''):
        record = next((d for d in self.records if d['position'] == self.position), None)
        self.scan = None
        self.page_count = 0
        preview_error = ''
        paths = self.record_scan_paths(record) if record else ()
        document = (self.batch_id, self.position, paths)
        if document != self.scan_document:
            self.page_index = 0
            self.scan_document = document
        self.scan_pages = self.record_scan_pages(record) if record else []
        self.page_count = len(self.scan_pages)
        if self.scan_pages:
            try:
                self.load_scan_page(min(self.page_index, self.page_count - 1))
            except (OSError, EOFError):
                if record.get('image'):
                    preview_error = 'Cannot display this TIFF. Check that Pillow and the fixture image are available.'
        self.title.configure(text=f'Document {self.position} of {len(self.records)}' if record else 'Document review')
        self.value.set(record['value'] if record else '')
        missing = self.reference_missing(record)
        editable = record and self.active and not preview_error and not missing
        self.entry.configure(state='normal' if editable else 'readonly')
        self.confirm_button.configure(state='normal' if editable else 'disabled')
        approved = self.missing_approved(record)
        if missing:
            self.approve_missing_button.pack(side='left', padx=(8, 0))
        else:
            self.approve_missing_button.pack_forget()
        self.approve_missing_button.configure(state='normal' if missing and self.active and not approved
                                              and not preview_error else 'disabled')
        self.render_field_rows(record.get('fields', []) if record else [], editable)
        self.previous.configure(state='normal' if record and self.position > 1 else 'disabled')
        self.next.configure(state='normal' if record and self.position < len(self.records) else 'disabled')
        missing_message = ('Reviewed with reference missing. The reference is left blank.' if approved else
                           'Reference missing. Approve as missing to review it with a blank reference, or pause for resolution.')
        self.entry_help.configure(text='No reference is available. Do not enter an invented number.' if missing else
                                  self.entry_hint)
        self.note.configure(text=preview_error or (missing_message if missing else message),
                            foreground='#94252f' if preview_error or missing else '#245946')
        self.show_field_message('')
        self.update_scan_page_controls()
        self.update_thumbnail_selection()
        self.draw_document()

    def record_scan_paths(self, record):
        if record.get('images'):
            return tuple(record['images'])
        if record.get('image'):
            return (record['image'],)
        if self.batch_id == 1001 and record['position'] in (1, 2):
            name = 'reference.tif' if record['position'] == 1 else 'reference-2.tif'
            return (FIXTURE_IMAGES / name,)
        return ()

    def scan_frame_count(self, path):
        if Image is not None:
            try:
                with Image.open(path) as image:
                    return max(1, getattr(image, 'n_frames', 1))
            except (OSError, EOFError):
                pass
        return 1

    def record_scan_pages(self, record):
        if record.get('pages'):
            return [(page['image'], page['frame']) for page in record['pages']]
        pages = [(path, index) for path in self.record_scan_paths(record) for index in range(self.scan_frame_count(path))]
        return order_pages(pages, record.get('page_order'))

    def load_scan_page(self, index):
        if Image is None:
            raise OSError('Pillow is unavailable.')
        path, frame = self.scan_pages[index]
        with Image.open(path) as image:
            image.seek(frame)
            self.scan = image.convert('RGB')
        self.page_index = index

    def update_scan_page_controls(self):
        if self.page_count <= 1:
            self.page_controls.pack_forget()
            return
        self.page_controls.pack(after=self.preview, fill='x', pady=(6, 0))
        self.page_label.configure(text=f'Page {self.page_index + 1} of {self.page_count}')
        self.previous_scan_page.configure(state='normal' if self.page_index > 0 else 'disabled')
        self.next_scan_page.configure(state='normal' if self.page_index + 1 < self.page_count else 'disabled')
        self.split_button.configure(state='normal' if self.active and self.page_index > 0 else 'disabled')

    def move_scan_page(self, delta):
        self.show_scan_page(self.page_index + delta)

    def show_scan_page(self, index):
        if not 0 <= index < self.page_count:
            return
        try:
            self.load_scan_page(index)
        except (OSError, EOFError):
            self.page_label.configure(text=f'Cannot display page {index + 1}.')
            return
        self.update_scan_page_controls()
        self.update_thumbnail_selection()
        self.draw_document()

    def update_thumbnail_selection(self):
        self.thumbnail_selection.set(f'{self.position}:{self.page_index}')

    def show_thumbnails(self, _=None):
        if (self.review_tabs.select() != str(self.thumbnail_tab) or not self.records
                or self.thumbnail_buttons):
            return
        self.thumbnail_hint.grid_remove()
        self.thumbnail_grid.master.yview_moveto(0)
        tile = 0
        for record in self.records:
            position = record['position']
            pages = self.record_scan_pages(record)
            frames = [self.thumbnail_frame(path, frame) for path, frame in pages] or ['']
            if self.legacy and self.active and len(frames) > 1:
                self.thumbnail_drag_hint.pack(before=self.thumbnail_grid.master, side='bottom',
                                              anchor='w', padx=8, pady=(4, 6))
            for index, photo in enumerate(frames):
                button = ttk.Radiobutton(self.thumbnail_grid, text=f'Doc {position} · Page {index + 1}',
                                         style='Toolbutton', compound='top', image=photo,
                                         variable=self.thumbnail_selection, value=f'{position}:{index}',
                                         command=lambda doc=position, page=index: self.run(
                                             lambda: self.open_thumbnail(doc, page)))
                button.preview_image = photo
                button.grid(row=tile // 3, column=tile % 3, sticky='nsew', padx=4, pady=4)
                self.thumbnail_buttons[position, index] = button
                if self.legacy and len(frames) > 1:
                    button.bind('<ButtonPress-1>', lambda event, key=(position, index): self.begin_thumbnail_drag(event, key))
                    button.bind('<B1-Motion>', self.move_thumbnail_drag)
                    button.bind('<ButtonRelease-1>', self.end_thumbnail_drag)
                tile += 1

    def begin_thumbnail_drag(self, event, key):
        event.widget.focus_set()
        self.thumbnail_drag = (key, event.x_root, event.y_root)
        return 'break'

    def thumbnail_target(self, event, source):
        x, y = event.x_root, event.y_root
        canvas = self.thumbnail_grid.master
        left, top = canvas.winfo_rootx(), canvas.winfo_rooty()
        if not (left <= x < left + canvas.winfo_width() and top <= y < top + canvas.winfo_height()):
            return None
        for key, button in self.thumbnail_buttons.items():
            left, top = button.winfo_rootx(), button.winfo_rooty()
            if left <= x < left + button.winfo_width() and top <= y < top + button.winfo_height():
                return key
        return None

    def move_thumbnail_drag(self, event):
        if self.thumbnail_drag and self.active:
            source, x, y = self.thumbnail_drag
            moved = abs(event.x_root - x) + abs(event.y_root - y) >= 6
            target = self.thumbnail_target(event, source) if moved else None
            self.highlight_thumbnail_target(target if target != source else None)
        return 'break'

    def highlight_thumbnail_target(self, key):
        if self.thumbnail_drop_target is not None:
            self.thumbnail_buttons[self.thumbnail_drop_target].state(('!pressed',))
        self.thumbnail_drop_target = key
        if key is not None:
            self.thumbnail_buttons[key].state(('pressed',))

    def end_thumbnail_drag(self, event):
        if self.thumbnail_drag:
            source, x, y = self.thumbnail_drag
            target = self.thumbnail_target(event, source)
            moved = abs(event.x_root - x) + abs(event.y_root - y) >= 6
            self.thumbnail_drag = None
            self.highlight_thumbnail_target(None)
            if target == source and not moved:
                event.widget.invoke()
            elif self.active and moved and target is not None and target != source:
                self.run(lambda: self.reorder_thumbnail(source, target))
        return 'break'

    def reorder_thumbnail(self, source, target):
        position, start = source
        destination, end = target
        record = next(document for document in self.records if document['position'] == position)
        displayed = self.scan_pages[self.page_index] if self.scan_pages else None
        if position != destination or record.get('page_group'):
            groups = [self.page_keys(document) for document in self.records]
            previous_groups = self.workspace.snapshot['batch']['grouping']
            source_pages = groups[position - 1]
            if position != destination and len(source_pages) <= 1:
                raise WorkflowError('Each document must keep at least one page.')
            groups[destination - 1].insert(end, source_pages.pop(start))
            self.records = self.workspace.regroup_pages(self.batch_id, groups, previous_groups)
        else:
            previous = record.get('page_order')
            order = list(previous or range(len(self.record_scan_pages(record))))
            order.insert(end, order.pop(start))
            record['page_order'] = self.workspace.reorder_pages(self.batch_id, position, order, previous)
        current = next(document for document in self.records if document['position'] == self.position)
        self.scan_document = (self.batch_id, self.position, self.record_scan_paths(current))
        self.scan_pages = self.record_scan_pages(current)
        self.page_count = len(self.scan_pages)
        index = self.scan_pages.index(displayed) if displayed in self.scan_pages else min(self.page_index, self.page_count - 1)
        self.show_scan_page(index)
        self.update_thumbnail_selection()
        self.clear_thumbnails()
        self.show_thumbnails()
        self.note.configure(text='Page order saved to the working copy. Pause or complete to publish.',
                            foreground='#245946')

    def page_keys(self, record):
        if record.get('page_group'):
            return list(record['page_group'])
        keys = [f'{scan}:{frame}' for scan, path in zip(record['scan_ids'], record['images'], strict=True)
                for frame in range(self.scan_frame_count(path))]
        return order_pages(keys, record.get('page_order'))

    def split_document(self):
        if self.split_button.instate(('disabled',)) or not self.active or self.page_index == 0:
            return
        source = next(record for record in self.records if record['position'] == self.position)
        draft = self.field_draft(source)
        groups = [self.page_keys(record) for record in self.records]
        position = self.workspace.split_document(self.batch_id, self.position, self.page_index, groups,
                                                 self.workspace.snapshot['batch']['grouping'])
        if draft:
            self.document_drafts[source['document']] = draft
        self.position = position
        self.clear_thumbnails()
        self.refresh('Document split. Review and confirm the new document fields.')
        self.apply_field_draft(draft)

    def field_draft(self, record):
        inputs = self.field_inputs or {0: self.value}
        saved = ({field['id']: field['value'] for field in record['fields']}
                 if self.field_inputs else {0: record['value']})
        return {key: value.get() for key, value in inputs.items() if value.get() != saved[key]}

    def apply_field_draft(self, draft):
        inputs = self.field_inputs or {0: self.value}
        for key, value in draft.items():
            if key in inputs:
                inputs[key].set(value)

    def clear_thumbnails(self):
        for button in self.thumbnail_buttons.values():
            button.destroy()
        self.thumbnail_buttons.clear()
        self.thumbnail_hint.grid()
        self.thumbnail_drag_hint.pack_forget()

    def thumbnail_frame(self, path, frame):
        if path and Image is not None:
            try:
                with Image.open(path) as source:
                    source.seek(frame)
                    preview = source.convert('RGB')
                    preview.thumbnail((112, 96))
                tile = Image.new('RGB', (112, 96), '#e5ebea')
                tile.paste(preview, ((112 - preview.width) // 2, (96 - preview.height) // 2))
                return ImageTk.PhotoImage(tile, master=self.root)
            except (OSError, EOFError):
                pass
        return ''

    def open_thumbnail(self, position, index):
        try:
            if position != self.position:
                self.show_document(position)
            if index != self.page_index:
                self.show_scan_page(index)
            self.review_tabs.select(self.scan_tab)
        finally:
            self.update_thumbnail_selection()

    def render_field_rows(self, fields, editable):
        for widget in self.multi_editor.winfo_children():
            widget.destroy()
        self.field_inputs.clear()
        self.field_buttons.clear()
        self.lookup_field_id = next((f['id'] for f in fields if f['name'] == 'REFERENCE'), None) if self.lookup_fill else None
        if len(fields) < 2:
            self.multi_editor.pack_forget()
            self.single_editor.pack(fill='x', before=self.note)
            return
        self.single_editor.pack_forget()
        self.multi_editor.pack(fill='x', before=self.note)
        self.multi_editor.columnconfigure(1, weight=1)
        ttk.Label(self.multi_editor, text='Document fields', style='Section.TLabel').grid(
            row=0, column=0, columnspan=4, sticky='w', pady=(0, 6))
        for row, field in enumerate(fields, start=1):
            field_id = field['id']
            value = tk.StringVar(value=field['value'])
            label = field['label'] or field['name']
            ttk.Label(self.multi_editor, text=label).grid(row=row, column=0, sticky='w', padx=(0, 8), pady=3)
            entry = ttk.Entry(self.multi_editor, textvariable=value, width=12,
                              state='normal' if editable else 'readonly')
            entry.grid(row=row, column=1, sticky='ew', pady=3)
            entry.bind('<Return>', lambda _, key=field_id: self.run(lambda: self.confirm_field(key)))
            status = 'Confirmed' if field['status'] == 0 else 'Pending'
            ttk.Label(self.multi_editor, text=status).grid(row=row, column=2, sticky='w', padx=8)
            action = 'Find and fill' if field_id == self.lookup_field_id else 'Confirm'
            button = ttk.Button(self.multi_editor, text=action,
                                command=lambda key=field_id: self.run(lambda: self.confirm_field(key)))
            button.configure(state='normal' if editable else 'disabled')
            button.grid(row=row, column=3, pady=3)
            self.field_inputs[field_id] = value
            self.field_buttons[field_id] = button

    def confirm_field(self, field_id):
        if self.field_buttons[field_id].instate(('disabled',)):
            return
        fills_row = field_id == self.lookup_field_id
        drafts = {} if fills_row else {key: value.get() for key, value in self.field_inputs.items() if key != field_id}
        saved, field_message = self.confirm_value(self.field_inputs[field_id].get(), field_id=field_id)
        if not saved:
            self.field_buttons[field_id].focus_set()
            return
        self.refresh('Reference and box code saved to the working copy.' if fills_row else
                     'Field saved to the working copy. Pause or complete to publish.')
        self.show_field_message(field_message or '')
        for key, value in drafts.items():
            self.field_inputs[key].set(value)
        self.field_buttons[field_id].focus_set()

    def show_field_message(self, message):
        self.field_message.configure(text=message)
        if message:
            self.field_message.pack(anchor='w', pady=(4, 0))
        else:
            self.field_message.pack_forget()

    def draw_document(self):
        self.preview.delete('all')
        self.scan_preview = None
        w, h = self.preview.winfo_width(), self.preview.winfo_height()
        if not self.records or self.position is None:
            self.preview.create_text(w / 2, h / 2, text='Open a batch to see its documents.', fill='#36504a', font=('Segoe UI', 12))
            return
        if self.scan is not None and w > 32 and h > 24:
            fitted = self.scan.copy()
            fitted.thumbnail((w - 32, h - 24))
            self.scan_preview = ImageTk.PhotoImage(fitted, master=self.root)
            self.preview.create_image(w / 2, h / 2, image=self.scan_preview)
            return
        record = next(d for d in self.records if d['position'] == self.position)
        if record.get('image'):
            self.preview.create_text(w / 2, h / 2, text='TIFF preview unavailable.', fill='#36504a', font=('Segoe UI', 12))
            return
        paper_w, paper_h = min(w - 32, 428), min(h - 24, 410)
        if paper_w < 220 or paper_h < 110:
            return
        x, y = (w - paper_w) / 2, (h - paper_h) / 2
        self.preview.create_rectangle(x, y, x + paper_w, y + paper_h, fill='#fcfbf5', outline='#b8c4bd')
        self.preview.create_text(x + 22, y + 19, anchor='nw', text='Reference sheet', fill='#182f2a', font=('Segoe UI', 16, 'bold'))
        self.preview.create_text(x + 22, y + 52, anchor='nw', text=f'Synthetic document {record["position"]}', fill='#465650', font=('Segoe UI', 10))
        self.preview.create_line(x + 22, y + 79, x + paper_w - 22, y + 79, fill='#bac5bf')
        if paper_h > 165:
            self.preview.create_text(x + 22, y + 103, anchor='nw', text='Reference number', fill='#465650', font=('Segoe UI', 10))
        self.preview.create_text(x + 22, y + (131 if paper_h > 165 else 85), anchor='nw',
                                 text=record['scanned_reference'], fill='#182f2a', font=('Consolas', 24, 'bold'))

    def open_batch(self):
        selection = self.queue.selection()
        if not selection:
            return
        batch_id = int(selection[0])
        if self.batch_states[selection[0]] not in ('DONE', 'EXPORTED'):
            self.workspace.open_batch(batch_id)
        self.document_drafts.clear()
        self.clear_thumbnails()
        self.review_tabs.select(self.scan_tab)
        self.batch_id, self.position = batch_id, None
        self.refresh()
        if self.active and self.field_buttons:
            next(iter(self.field_buttons.values())).focus_set()
        elif self.active:
            self.entry.focus_set()
            self.entry.selection_range(0, 'end')

    def pick_document(self, _):
        selection = self.documents.selection()
        if selection and int(selection[0]) != self.position:
            self.run(lambda: self.show_document(int(selection[0])))

    def show_document(self, position):
        if self.active:
            self.workspace.select_document(self.batch_id, position)
            if self.position is not None and self.position != position:
                record = next(document for document in self.records if document['position'] == self.position)
                self.document_drafts[record.get('document', self.position)] = self.field_draft(record)
        self.position = position
        self.documents.selection_set(str(position))
        self.render_record()
        if self.active:
            record = next(document for document in self.records if document['position'] == position)
            self.apply_field_draft(self.document_drafts.pop(record.get('document', position), {}))

    def move(self, delta):
        self.show_document(self.position + delta)

    def confirm(self):
        if self.confirm_button.instate(('!disabled',)):
            saved, field_message = self.confirm_value(self.value.get())
            if not saved:
                self.entry.focus_set()
                return
            message = ('Reference saved to the working copy. Pause or complete to publish.'
                       if self.legacy else 'Reference confirmed and saved.')
            self.refresh(message)
            self.show_field_message(field_message or '')

    def confirm_value(self, value, **options):
        result = self.workspace.confirm(self.batch_id, self.position, value, **options)
        if isinstance(result, list):
            selected = LookupDialog(self.root, value, result).result
            if selected is None:
                self.note.configure(text='Lookup canceled. No changes saved.', foreground='#36504a')
                return False, ''
            chosen = next(row for row in result if row['code'] == selected)
            result = self.workspace.confirm(self.batch_id, self.position, value, selection=selected,
                                            selection_box=chosen.get('box_code'), **options)
        return True, result

    def pause(self):
        self.workspace.pause(self.batch_id)
        self.document_drafts.clear()
        self.refresh('Batch paused. Confirmed references are saved.')

    def approve_missing(self):
        if self.approve_missing_button.instate(('disabled',)):
            return
        self.workspace.approve_missing(self.batch_id, self.position)
        record = next(document for document in self.records if document['position'] == self.position)
        self.document_drafts.pop(record.get('document', self.position), None)
        self.refresh('Reviewed with reference missing. The reference is left blank.')

    def finish(self):
        self.workspace.finish(self.batch_id)
        self.document_drafts.clear()
        self.refresh('Batch complete. All document reviews are saved.')

    def export_pdfs(self):
        destination = export_batch(self.workspace)
        self.refresh(f'Batch exported. PDFs and export log are in the local legacy-pdf/{destination.name} folder.')
