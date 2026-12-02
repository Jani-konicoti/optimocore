"""Read-only batch monitoring for the marked local SQL fixture."""

import json
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.store import WorkflowError

ALL_STATUSES = 'All statuses'


class LegacyMonitor:
    def __init__(self):
        self.bridge = LegacyWorkspace(None)

    def batches(self, status=None):
        return self.bridge.request('monitor-list', status=status)

    def export_log(self, batch_id):
        # SQL paths and log entries never choose the file to open.
        key = str(batch_id)
        if not key.isascii() or not key.isdecimal() or int(key) <= 0 or len(key) > 19:
            raise WorkflowError('Select a valid batch to open its export log.')
        directory = OUTPUT_ROOT / str(int(key))
        path = directory / 'export-log.json'
        try:
            for item in (OUTPUT_ROOT.parent, OUTPUT_ROOT, directory, path):
                if item.is_symlink() or item.is_junction():
                    raise WorkflowError('The local export log cannot be a linked file or directory.')
            if not path.is_file():
                raise WorkflowError(f'No export log exists for batch {key}. Export its PDFs first.')
            text = path.read_text(encoding='utf-8')
            log = json.loads(text)
            if not isinstance(log, dict) or str(log.get('batch_id')) != key or not isinstance(log.get('documents'), list):
                raise WorkflowError(f'The export log does not match batch {key}.')
            return text
        except (OSError, UnicodeError, ValueError) as error:
            if isinstance(error, WorkflowError):
                raise
            raise WorkflowError(f'Could not read the export log for batch {key}. Check the local export files.') from error


class MonitorPanel(ttk.Frame):
    def __init__(self, parent, monitor=None):
        super().__init__(parent, padding=(24, 18))
        self.monitor = monitor or LegacyMonitor()
        self.log_window = None
        ttk.Label(self, text='Monitor', font=('Segoe UI', 21, 'bold')).pack(anchor='w')
        ttk.Label(self, text='Batches in the isolated SQL fixture · actual SQL statuses').pack(anchor='w', pady=(3, 16))
        controls = ttk.Frame(self)
        controls.pack(fill='x', pady=(0, 12))
        ttk.Label(controls, text='Status').pack(side='left', padx=(0, 8))
        self.status = tk.StringVar(value=ALL_STATUSES)
        self.status_filter = ttk.Combobox(controls, textvariable=self.status, state='readonly', width=30,
                                         values=(ALL_STATUSES, 'EXPORTED'))
        self.status_filter.pack(side='left')
        self.status_filter.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        self.refresh_button = ttk.Button(controls, text='Refresh', command=self.refresh)
        self.refresh_button.pack(side='left', padx=8)
        self.log_button = ttk.Button(controls, text='Open export log', command=self.open_export_log, state='disabled')
        self.log_button.pack(side='right')
        grid = ttk.Frame(self)
        grid.pack(fill='both', expand=True)
        self.table = ttk.Treeview(grid, columns=('id', 'name', 'status'), show='headings', selectmode='browse')
        for column, label, width in (('id', 'Batch ID', 135), ('name', 'Name', 480), ('status', 'SQL status', 220)):
            self.table.heading(column, text=label)
            self.table.column(column, width=width, minwidth=100)
        self.table.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        scrollbar.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.update_selection())
        self.note = ttk.Label(self, wraplength=950)
        self.note.pack(anchor='w', pady=(12, 0))

    def update_selection(self):
        self.log_button.configure(state='normal' if self.table.selection() else 'disabled')

    def refresh(self):
        try:
            selected = self.table.selection()
            wanted = None if self.status.get() == ALL_STATUSES else self.status.get()
            result = self.monitor.batches(wanted)
            states = sorted(set(result['statuses']) | {'EXPORTED'})
            self.status_filter.configure(values=(ALL_STATUSES, *states))
            self.table.delete(*self.table.get_children())
            for batch in result['batches']:
                self.table.insert('', 'end', iid=str(batch['id']),
                                  values=(batch['id'], batch['name'], batch['sql_status']))
            if selected and self.table.exists(selected[0]):
                self.table.selection_set(selected[0])
            self.note.configure(text=f"{len(result['batches'])} batches", foreground='#36504a')
        except WorkflowError as error:
            # Clear stale rows on failure rather than presenting old state as current.
            self.table.delete(*self.table.get_children())
            self.note.configure(text=str(error), foreground='#94252f')
        self.update_selection()

    def open_export_log(self):
        selection = self.table.selection()
        if not selection:
            self.note.configure(text='Select a batch to open its export log.', foreground='#94252f')
            return
        batch_id = selection[0]
        try:
            text = self.monitor.export_log(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        if self.log_window is not None and self.log_window.winfo_exists():
            self.log_window.destroy()
        self.log_window = tk.Toplevel(self)
        self.log_window.title(f'Export log — batch {batch_id}')
        self.log_window.geometry('900x600')
        ttk.Label(self.log_window, text=f'.local/legacy-pdf/{batch_id}/export-log.json', padding=12).pack(anchor='w')
        self.log_text = ScrolledText(self.log_window, wrap='none', font=('Consolas', 10))
        self.log_text.pack(fill='both', expand=True, padx=12, pady=(0, 12))
        self.log_text.insert('1.0', text)
        self.log_text.configure(state='disabled')
        self.note.configure(text=f'Opened export-log.json for batch {batch_id}.', foreground='#245946')
