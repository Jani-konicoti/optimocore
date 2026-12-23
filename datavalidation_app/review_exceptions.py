"""Read-only triage of the fields that still require operator review."""

import tkinter as tk
from tkinter import font, ttk


def review_issues(record):
    """Use saved review state; never guess validity from scan text or a draft."""
    if record.get('deleted') or record['status'] == 99:
        return ()
    fields = record.get('fields')
    if not fields:
        return ('Reference needs confirmation',) if record['status'] == 1 else ()
    issues = []
    for field in fields:
        if field['status'] != 1 or (not field.get('required', True) and field['value'] == ''):
            continue
        label = field.get('label') or field['name']
        if field['name'] == 'REFERENCE' and field.get('ocr_status') == 2:
            issue = 'Reference missing'
        elif field.get('barcode_target') and '|' in field.get('ocr_value', ''):
            issue = 'Conflicting barcodes'
        elif field.get('barcode_target') and not field['value'] and not record.get('barcode_locations'):
            issue = 'Barcode missing'
        elif field['name'] == 'REFERENCE' and record.get('ocr_outcome') == 'Ambiguous':
            issue = 'Ambiguous reference'
        else:
            issue = f'{label} needs confirmation'
        if issue not in issues:
            issues.append(issue)
    return tuple(issues)


class ExceptionsWindow(tk.Toplevel):
    """Nonmodal queue; opening a row reuses the existing document navigation."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title('Unresolved documents')
        self.geometry('620x340')
        self.minsize(440, 260)
        self.transient(app.root)
        self.positions = {}
        panel = ttk.Frame(self, padding=12)
        panel.pack(fill='both', expand=True)
        self.summary = ttk.Label(panel)
        self.summary.pack(anchor='w')
        ttk.Label(panel, text='Select a document and press Enter to review. Confirmation is still required.',
                  wraplength=400).pack(
            anchor='w', pady=(2, 8))
        content = ttk.Frame(panel)
        self.table = ttk.Treeview(content, columns=('issues',), show='tree headings', selectmode='browse')
        tree_font = ttk.Style(self).lookup('Treeview', 'font') or 'TkDefaultFont'
        self.issue_font = font.Font(root=self, font=tree_font)
        self.table.heading('#0', text='Document')
        self.table.heading('issues', text='Needs attention')
        self.table.column('#0', width=100, minwidth=90, stretch=False)
        self.table.column('issues', width=450, minwidth=250)
        vertical = ttk.Scrollbar(content, orient='vertical', command=self.table.yview)
        horizontal = ttk.Scrollbar(content, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        self.table.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        actions = ttk.Frame(panel)
        actions.pack(side='bottom', fill='x', pady=(8, 0))
        content.pack(fill='both', expand=True)
        self.previous = ttk.Button(actions, text='Previous unresolved', command=lambda: app.run(lambda: app.move_exception(-1)))
        self.previous.pack(side='left')
        self.next = ttk.Button(actions, text='Next unresolved', command=lambda: app.run(lambda: app.move_exception(1)))
        self.next.pack(side='left', padx=6)
        self.open_button = ttk.Button(actions, text='Open document', command=self.open_selected)
        self.open_button.pack(side='right')
        self.table.bind('<Double-1>', self.open_selected)
        self.table.bind('<Return>', self.open_selected)
        self.table.bind('<<TreeviewSelect>>', self.selection_changed)
        self.bind('<Escape>', lambda _: self.destroy())

    def selection_changed(self, _=None):
        self.open_button.configure(state='normal' if self.table.selection() else 'disabled')

    def refresh(self):
        self.title(f'Unresolved documents — batch {self.app.batch_id}')
        selected = self.table.selection()
        self.table.delete(*self.table.get_children())
        self.positions.clear()
        issue_width = 450
        for record in self.app.records:
            issues = review_issues(record)
            if not issues:
                continue
            key = str(record.get('document', record['position']))
            self.positions[key] = record['position']
            reason = '; '.join(issues)
            issue_width = max(issue_width, self.issue_font.measure(reason) + 16)
            self.table.insert('', 'end', iid=key, text=f"Document {record['position']}", values=(reason,))
        self.table.column('issues', width=issue_width)
        self.summary.configure(text=f'{len(self.positions)} of {len(self.app.records)} documents need review'
                               if self.positions else 'No unresolved documents.')
        current = next((key for key, position in self.positions.items() if position == self.app.position), None)
        wanted = current or next((key for key in selected if key in self.positions), None)
        wanted = wanted or next(iter(self.positions), None)
        if wanted:
            self.table.selection_set(wanted)
            self.table.focus(wanted)
            self.table.see(wanted)
        self.selection_changed()
        self.previous.configure(state=str(self.app.previous_exception_button.cget('state')))
        self.next.configure(state=str(self.app.next_exception_button.cget('state')))

    def open_selected(self, _=None):
        selected = self.table.selection()
        if selected and selected[0] in self.positions:
            self.app.run(lambda: self.app.open_exception(self.positions[selected[0]]))
        return 'break'
