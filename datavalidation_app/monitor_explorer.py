"""Published batch snapshot viewer. Navigation never calls review or mutation APIs."""

from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from datavalidation_app.scan_pages import document_scan_pages, highlight_image, rotate_image, rotated_box, rotation_key
from datavalidation_app.store import WorkflowError

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


def stored_status(value):
    return {0: 'Confirmed (0)', 1: 'Pending (1)', 99: 'Deleted (99)', None: 'NULL'}.get(value, f'Stored ({value})')


def stored_value(value):
    return 'NULL' if value is None else '(empty)' if value == '' else str(value)


class BatchExplorer(ttk.Frame):
    def __init__(self, parent, monitor, snapshot):
        super().__init__(parent, padding=14)
        self.monitor = monitor
        self.batch_id = snapshot['batch']['id']
        self.current_document = None
        self.scan = self.preview_image = self.highlight = None
        self.current_page = None
        self.sticky_note = ''
        self.zoom_step = self.preview_turns = 0
        self.preview_message = 'Select a page to preview its scan.'
        toolbar = ttk.Frame(self)
        toolbar.pack(fill='x', pady=(0, 8))
        self.heading = ttk.Label(toolbar, font=('Segoe UI', 15, 'bold'))
        self.heading.pack(side='left')
        self.refresh_button = ttk.Button(toolbar, text='Refresh published snapshot', command=self.refresh)
        self.refresh_button.pack(side='right')
        edits = ttk.Frame(self)
        edits.pack(fill='x', pady=(0, 8))
        self.edit_button = ttk.Button(edits, text='Edit document note', command=self.edit_note, state='disabled')
        self.edit_button.pack(side='left', padx=(0, 8))
        self.edit_batch_button = ttk.Button(edits, text='Edit shared note',
                                            command=lambda: self.edit_note(shared=True), state='disabled')
        self.edit_batch_button.pack(side='left', padx=(0, 8))
        self.edit_type_button = ttk.Button(edits, text='Edit Document type', command=self.edit_document_type,
                                           state='disabled')
        self.edit_type_button.pack(side='left', padx=(0, 8))
        self.edit_subtype_button = ttk.Button(edits, text='Edit Document subtype',
                                              command=lambda: self.edit_field('editable_document_subtype',
                                                                              'Document subtype'),
                                              state='disabled')
        self.edit_subtype_button.pack(side='left')
        self.snapshot_note = ttk.Label(self, wraplength=1000)
        self.snapshot_note.pack(fill='x', pady=(0, 10))
        panes = ttk.Panedwindow(self, orient='horizontal')
        panes.pack(fill='both', expand=True)
        navigation = ttk.Frame(panes, width=260)
        self.tree = ttk.Treeview(navigation, columns=('source',), selectmode='browse')
        self.tree.heading('#0', text='Documents / pages')
        self.tree.heading('source', text='Source')
        self.tree.column('#0', width=150, minwidth=110)
        self.tree.column('source', width=180, minwidth=100)
        scroll = ttk.Scrollbar(navigation, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.tree.bind('<<TreeviewSelect>>', self.show_selection)
        panes.add(navigation, weight=1)
        details = ttk.Panedwindow(panes, orient='vertical')
        panes.add(details, weight=3)
        self.field_tabs = ttk.Notebook(details)
        self.fields = self.field_table('Selected document fields')
        self.batch_fields = self.field_table('Shared batch fields')
        details.add(self.field_tabs, weight=1)
        preview = ttk.Frame(details)
        details.add(preview, weight=3)
        controls = ttk.Frame(preview)
        controls.pack(fill='x', pady=(8, 4))
        self.page_note = ttk.Label(controls, text='No page selected')
        self.page_note.pack(side='left')
        self.previous = ttk.Button(controls, text='Previous page', command=lambda: self.move_page(-1))
        self.previous.pack(side='right')
        self.next = ttk.Button(controls, text='Next page', command=lambda: self.move_page(1))
        self.next.pack(side='right', padx=6)
        view = ttk.Frame(preview)
        view.pack(fill='x', pady=(0, 4))
        self.zoom_out = ttk.Button(view, text='Zoom out', command=lambda: self.change_zoom(-1))
        self.zoom_in = ttk.Button(view, text='Zoom in', command=lambda: self.change_zoom(1))
        self.fit = ttk.Button(view, text='Fit page', command=lambda: self.change_zoom(-self.zoom_step))
        self.rotate = ttk.Button(view, text='Rotate preview', command=self.rotate_preview)
        for button in (self.zoom_out, self.zoom_in, self.fit, self.rotate):
            button.pack(side='left', padx=(0, 4))
        self.note_button = ttk.Button(view, text='View sticky note', command=self.show_sticky_note)
        self.note_button.pack(side='right')
        candidates = ttk.Frame(preview)
        candidates.pack(fill='x', pady=(0, 6))
        ttk.Label(candidates, text='Saved OCR locations').pack(side='left', padx=(0, 8))
        self.ocr_candidates = ttk.Combobox(candidates, state='disabled', width=55)
        self.ocr_candidates.pack(side='left', fill='x', expand=True)
        self.ocr_candidates.bind('<<ComboboxSelected>>', self.pick_ocr_location)
        scan_view = ttk.Frame(preview)
        scan_view.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(scan_view, background='#e5ebea', highlightthickness=0)
        horizontal = ttk.Scrollbar(scan_view, orient='horizontal', command=self.canvas.xview)
        vertical = ttk.Scrollbar(scan_view, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda _: self.draw_preview())
        self.feedback = ttk.Label(self, wraplength=1000)
        self.feedback.pack(fill='x', pady=(8, 0))
        self.load_snapshot(snapshot)

    def field_table(self, label):
        frame = ttk.Frame(self.field_tabs)
        self.field_tabs.add(frame, text=label)
        columns = ('field', 'type', 'value', 'status', 'ocr')
        table = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse', height=5)
        for column, title, width in zip(columns, ('Field', 'Type / format', 'Saved value', 'Saved status', 'OCR status'),
                                         (160, 130, 250, 120, 80), strict=True):
            table.heading(column, text=title)
            table.column(column, width=width, minwidth=70)
        vertical = ttk.Scrollbar(frame, orient='vertical', command=table.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=table.xview)
        table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.pack(side='right', fill='y')
        horizontal.pack(side='bottom', fill='x')
        table.pack(fill='both', expand=True)
        return table

    @staticmethod
    def fill_fields(table, fields):
        table.delete(*table.get_children())
        for index, field in enumerate(fields):
            kind = field.get('field_type') or 'Unspecified'
            if field.get('picture') and kind == 'D':
                kind += f" · {field['picture']}"
            table.insert('', 'end', iid=str(index), values=(
                field.get('label') or field['name'], kind, stored_value(field['value']),
                stored_status(field['status']), stored_value(field.get('ocr_status'))))

    def load_snapshot(self, snapshot):
        self.snapshot = snapshot
        batch = snapshot['batch']
        self.heading.configure(text=f"Batch {batch['id']} · {batch['name']} · {batch['sql_state']}")
        self.snapshot_note.configure(text='Published snapshot. ' + (
            'Batch is actively locked; unpublished working edits are not shown.' if batch['locked']
            else 'Browsing does not acquire the batch or change its saved state.'))
        self.tree.delete(*self.tree.get_children())
        self.nodes = {}
        self.pages = {}
        self.mapping_errors = {}
        self.current_document = None
        self.records = {document['document']: document for document in snapshot['documents']}
        self.edit_button.configure(state='disabled')
        self.edit_type_button.configure(state='disabled')
        self.edit_subtype_button.configure(state='disabled')
        self.edit_batch_button.configure(state='normal' if self.selected_field('editable_batch_note', shared=True)
                                         else 'disabled')
        self.highlight = self.scan = self.preview_image = self.current_page = None
        self.sticky_note = ''
        self.zoom_step = self.preview_turns = 0
        self.fill_fields(self.fields, [])
        self.fill_fields(self.batch_fields, snapshot.get('batch_fields', []))
        for document in snapshot['documents']:
            identifier = document['document']
            try:
                pages = document_scan_pages(document)
            except WorkflowError as error:
                pages = []
                self.mapping_errors[identifier] = str(error)
            self.pages[identifier] = pages
            node = f'd-{identifier}'
            self.nodes[node] = (identifier, None)
            self.tree.insert('', 'end', iid=node, text=self.document_title(document), open=True,
                             values=(f'{len(pages)} pages',))
            for index, (path, frame) in enumerate(pages):
                page_node = f'p-{identifier}-{index}'
                self.nodes[page_node] = (identifier, index)
                self.tree.insert(node, 'end', iid=page_node, text=f'Page {index+1}',
                                 values=(f'{Path(path).name} · frame {frame+1}',))
        self.feedback.configure(text='No documents in the published batch.' if not self.records else '')
        if self.records:
            self.tree.selection_set(self.tree.get_children()[0])
            self.show_selection()
        else:
            self.preview_message = 'No scan pages in this published batch.'
            self.page_note.configure(text='No page selected')
            self.ocr_candidates.configure(state='disabled', values=())
            self.ocr_candidates.set('')
            self.previous.configure(state='disabled')
            self.next.configure(state='disabled')
            self.draw_preview()

    def refresh(self):
        try:
            snapshot = self.monitor.batch_snapshot(self.batch_id)
        except WorkflowError as error:
            self.feedback.configure(text=f'Refresh failed; the displayed snapshot is unchanged. {error}')
            return
        self.load_snapshot(snapshot)

    def edit_rule(self, rule_key):
        if rule_key == 'editable_document_subtype':
            return self.records.get(self.current_document, {}).get(rule_key)
        return self.snapshot['batch'].get(rule_key)

    def selected_field(self, rule_key, *, shared=False):
        rule = self.edit_rule(rule_key)
        document = self.records.get(self.current_document)
        if not rule or (not shared and (not document or document.get('deleted'))):
            return None
        fields = self.snapshot.get('batch_fields', []) if shared else document['fields']
        return next((field for field in fields if field['id'] == rule['id']), None)

    @staticmethod
    def document_title(document):
        suffix = ' · Deleted' if document.get('deleted') else ''
        return f"Document {document['document']}{suffix}"

    def edit_note(self, *, shared=False):
        rule_key = 'editable_batch_note' if shared else 'editable_note'
        label = 'Shared batch note' if shared else 'Document note'
        self.edit_field(rule_key, label, shared=shared)

    def edit_document_type(self):
        self.edit_field('editable_document_type', 'Document type')

    def edit_field(self, rule_key, label, *, shared=False):
        from datavalidation_app.monitor import EditFieldDialog

        field = self.selected_field(rule_key, shared=shared)
        if field is None:
            return
        batch = self.snapshot['batch']
        selected_document = self.current_document
        document = 0 if shared else selected_document
        rule = self.edit_rule(rule_key)
        dialog = EditFieldDialog(self, {**batch, 'document': document, 'value': field['value'],
                                        'max_length': rule.get('max_length'), 'options': rule.get('options'),
                                        'field_label': label})
        if dialog.result is None:
            return
        value, username, password = dialog.result
        dialog.result = None
        try:
            result = self.monitor.edit_field(self.batch_id, document, field['id'], value, batch['row_version'],
                                             username, password)
        except WorkflowError as error:
            self.feedback.configure(text=str(error))
            return
        if not result['changed']:
            self.feedback.configure(text=f'{label} already has that value.')
            return
        try:
            snapshot = self.monitor.batch_snapshot(self.batch_id)
        except WorkflowError as error:
            self.edit_button.configure(state='disabled')
            self.edit_batch_button.configure(state='disabled')
            self.edit_type_button.configure(state='disabled')
            self.edit_subtype_button.configure(state='disabled')
            self.feedback.configure(text=f'{label} was published. Refresh the snapshot. {error}')
            return
        self.load_snapshot(snapshot)
        if self.tree.exists(f'd-{selected_document}'):
            self.tree.selection_set(f'd-{selected_document}')
            self.show_selection()
        self.field_tabs.select(1 if shared else 0)
        message = f'{label} published and marked pending review.'
        if result.get('subtype_reset'):
            message += ' Document subtype was cleared and needs confirmation.'
        self.feedback.configure(text=message)

    def show_selection(self, _event=None):
        selection = self.tree.selection()
        if not selection or selection[0] not in self.nodes:
            return
        identifier, index = self.nodes[selection[0]]
        document = self.records[identifier]
        if self.current_document != identifier:
            self.current_document = identifier
            self.edit_button.configure(state='normal' if self.selected_field('editable_note') else 'disabled')
            self.edit_type_button.configure(state='normal' if self.selected_field('editable_document_type')
                                            else 'disabled')
            self.edit_subtype_button.configure(state='normal' if self.selected_field('editable_document_subtype')
                                               else 'disabled')
            self.highlight = None
            self.fill_fields(self.fields, document['fields'])
            pages = self.pages[identifier]
            self.located_candidates = []
            labels = []
            for hit in document.get('ocr_locations') or ():
                source = hit.get('image') or document.get('ocr_image')
                page = next((i for i, (path, frame) in enumerate(pages)
                             if str(path) == str(source) and frame == hit.get('frame')), None)
                if page is not None:
                    self.located_candidates.append((page, hit))
                    labels.append(f"{hit['value']} · Page {page+1}")
            self.ocr_candidates.configure(values=labels, state='readonly' if labels else 'disabled')
            self.ocr_candidates.set('')
        pages = self.pages[identifier]
        self.page_index = 0 if index is None else index
        self.previous.configure(state='normal' if self.page_index > 0 else 'disabled')
        self.next.configure(state='normal' if self.page_index+1 < len(pages) else 'disabled')
        previous_page = self.current_page
        self.scan = self.preview_image = self.current_page = None
        self.sticky_note = ''
        self.feedback.configure(text=self.mapping_errors.get(identifier, ''))
        self.preview_message = 'No scan pages are stored for this document.'
        title = self.document_title(document)
        self.page_note.configure(text=f'{title} · no page')
        if pages:
            path, frame = pages[self.page_index]
            self.current_page = (path, frame)
            self.sticky_note = (document.get('scan_notes') or {}).get(rotation_key(path, frame), '')
            if self.highlight and self.highlight[0] != self.current_page:
                self.highlight = None
            self.page_note.configure(text=f'{title} · Page {self.page_index+1} of {len(pages)}')
            try:
                if Image is None:
                    raise OSError('Pillow unavailable')
                with Image.open(path) as image:
                    image.seek(frame)
                    self.scan = image.convert('RGB')
                self.preview_message = ''
            except (OSError, EOFError, ValueError):
                self.preview_message = f'Cannot preview {Path(path).name}, frame {frame+1}. The scan is missing or unreadable.'
        if self.current_page != previous_page:
            self.zoom_step = self.preview_turns = 0
            self.canvas.xview_moveto(0)
            self.canvas.yview_moveto(0)
        self.draw_preview()

    def select_page(self, identifier, index):
        node = f'p-{identifier}-{index}'
        if self.tree.exists(node):
            self.tree.selection_set(node)
            self.tree.see(node)
            self.show_selection()

    def move_page(self, delta):
        if self.current_document is not None:
            self.select_page(self.current_document, self.page_index+delta)

    def pick_ocr_location(self, _event=None):
        index = self.ocr_candidates.current()
        if 0 <= index < len(self.located_candidates):
            page, hit = self.located_candidates[index]
            self.highlight = (self.pages[self.current_document][page], hit)
            self.select_page(self.current_document, page)

    def show_sticky_note(self):
        if self.sticky_note:
            messagebox.showinfo('Published sticky note', self.sticky_note, parent=self)

    def change_zoom(self, delta):
        self.zoom_step = max(0, min(4, self.zoom_step + delta))
        self.draw_preview()

    def rotate_preview(self):
        self.preview_turns = (self.preview_turns + 1) % 4
        self.draw_preview()

    def draw_preview(self):
        self.canvas.delete('all')
        width, height = max(100, self.canvas.winfo_width()), max(100, self.canvas.winfo_height())
        self.note_button.configure(state='normal' if self.sticky_note else 'disabled')
        self.zoom_in.configure(state='normal' if self.scan is not None and self.zoom_step < 4 else 'disabled')
        for button in (self.zoom_out, self.fit):
            button.configure(state='normal' if self.scan is not None and self.zoom_step else 'disabled')
        self.rotate.configure(state='normal' if self.scan is not None else 'disabled')
        if self.scan is None:
            self.canvas.configure(scrollregion=(0, 0, width, height))
            self.canvas.create_text(width/2, height/2, text=self.preview_message, width=width-30, fill='#455b56')
            return
        document = self.records[self.current_document]
        key = rotation_key(*self.current_page)
        turns = ((document.get('page_rotations') or {}).get(key, 0) + self.preview_turns) % 4
        box = (document.get('scan_highlights') or {}).get(key)
        if box and not (0 <= box[0] < box[2] <= self.scan.width and 0 <= box[1] < box[3] <= self.scan.height):
            box = None
        source = highlight_image(self.scan, box) if box else self.scan.copy()
        preview = rotate_image(source, turns)
        if self.zoom_step:
            fit = min(1, (width-20)/preview.width, (height-20)/preview.height)
            scale = fit * 1.25 ** self.zoom_step
            preview = preview.resize((max(1, round(preview.width * scale)), max(1, round(preview.height * scale))),
                                     Image.Resampling.LANCZOS)
        else:
            preview.thumbnail((width-20, height-20))
        self.preview_image = ImageTk.PhotoImage(preview, master=self)
        content_width, content_height = max(width, preview.width + 20), max(height, preview.height + 20)
        self.canvas.configure(scrollregion=(0, 0, content_width, content_height))
        left, top = (content_width-preview.width)/2, (content_height-preview.height)/2
        self.canvas.create_image(left, top, image=self.preview_image, anchor='nw')
        if self.highlight:
            hit = self.highlight[1]
            box = hit.get('box')
            if box and len(box) == 4 and hit.get('width') and hit.get('height'):
                image_width, image_height = hit['width'], hit['height']
                x1, y1, x2, y2 = rotated_box(box, (image_width, image_height), turns)
                if turns % 2:
                    image_width, image_height = image_height, image_width
                self.canvas.create_rectangle(left+x1*preview.width/image_width, top+y1*preview.height/image_height,
                                             left+x2*preview.width/image_width, top+y2*preview.height/image_height,
                                             outline='#d35e21', width=2)
