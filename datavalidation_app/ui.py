import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import simpledialog, ttk

from datavalidation_app.pdf_export import export_batch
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
        self.preview = tk.Canvas(review, height=270, background='#e5ebea', highlightthickness=0)
        self.preview.pack(fill='both', expand=True)
        self.preview.bind('<Configure>', lambda _: self.draw_document())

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
        self.entry_help.configure(text='Enter one to four digits to look up a reference.'
                                  if batch and batch.get('picker') else 'Enter the four digits shown on the document.')
        self.records = self.workspace.documents(self.batch_id) if batch else []
        self.active = bool(batch and batch['state'] == 'IN_VALIDATION' and batch.get('editable', True))
        self.position = self.position or (batch['position'] if batch else None)
        self.documents.delete(*self.documents.get_children())
        for document in self.records:
            key = str(document['position'])
            self.documents.insert('', 'end', iid=key, text=f'Document {key}',
                                  values=('Confirmed' if document['status'] == 0 else 'Pending',))
        if self.position:
            self.documents.selection_set(str(self.position))
        self.summary.configure(text=(f"Batch {self.batch_id}  ·  {batch.get('sql_state', names[batch['state']])}  ·  "
                                     f"{batch['confirmed']} of {batch['total']} documents confirmed"
                                     if batch else 'Select a batch to begin.'))
        self.pause_button.configure(state='normal' if self.active else 'disabled')
        self.finish_button.configure(state='normal' if self.active and batch['total'] == batch['confirmed'] else 'disabled')
        if self.legacy:
            can_export = batch and batch['state'] == 'DONE' and not batch['locked']
            self.export_button.configure(state='normal' if can_export else 'disabled')
        self.render_record(message)

    def render_record(self, message=''):
        record = next((d for d in self.records if d['position'] == self.position), None)
        self.scan = None
        preview_error = ''
        if record and record.get('image'):
            try:
                if Image is None:
                    raise OSError
                with Image.open(record['image']) as image:
                    self.scan = image.convert('RGB')
            except OSError:
                preview_error = 'Cannot display this TIFF. Check that Pillow and the fixture image are available.'
        elif record and Image is not None and self.batch_id == 1001 and self.position in (1, 2):
            name = 'reference.tif' if self.position == 1 else 'reference-2.tif'
            try:
                with Image.open(FIXTURE_IMAGES / name) as image:
                    self.scan = image.convert('RGB')
            except OSError:
                pass  # The built-in synthetic sheet also runs on a clean checkout.
        self.title.configure(text=f'Document {self.position} of {len(self.records)}' if record else 'Document review')
        self.value.set(record['value'] if record else '')
        editable = record and self.active and not preview_error
        self.entry.configure(state='normal' if editable else 'readonly')
        self.confirm_button.configure(state='normal' if editable else 'disabled')
        self.render_field_rows(record.get('fields', []) if record else [], editable)
        self.previous.configure(state='normal' if record and self.position > 1 else 'disabled')
        self.next.configure(state='normal' if record and self.position < len(self.records) else 'disabled')
        self.note.configure(text=preview_error or message, foreground='#94252f' if preview_error else '#245946')
        self.show_field_message('')
        self.draw_document()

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
        self.position = position
        self.documents.selection_set(str(position))
        self.render_record()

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
        self.refresh('Batch paused. Confirmed references are saved.')

    def finish(self):
        self.workspace.finish(self.batch_id)
        self.refresh('Batch complete. All references are saved.')

    def export_pdfs(self):
        destination = export_batch(self.workspace)
        self.refresh(f'Batch exported. PDFs and export log are in the local legacy-pdf/{destination.name} folder.')
