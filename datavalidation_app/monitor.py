"""Batch monitoring and operator actions for the marked local SQL fixture."""

import json
import os
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.pdf_export import OUTPUT_ROOT
from datavalidation_app.store import WorkflowError
from datavalidation_app.table_rules import TableRules

ALL_STATUSES = 'Tutti gli stati'
ALL_CLIENTS = 'Tutti i clienti'
ALL_JOBS = 'Tutti i lavori'
ALL_SITE_LINES = 'Tutte le sedi'
PAGE_SIZE = 25
PAGE_SIZES = (2, 10, PAGE_SIZE, 50, 100, 1000)
UNASSIGNED = '— Non assegnato —'
TOOLBAR_ICON_ROOT = Path(__file__).with_name('assets') / 'monitor_toolbar'
PDF_FILENAME = re.compile(r'document-[0-9]{4,}\.pdf')
FIXTURE_BATCH_ID = re.compile(r'1001|[1-9][0-9]{7}')
BATCH_EXPORT_COLUMNS = (
    ('client', 'Customer'), ('job', 'Job'), ('name', 'Name'), ('sql_status', 'Status'),
    ('box', 'Box'), ('support', 'Supporto'), ('dimension', 'Dimensione'),
    ('batch_date', 'InsDate'), ('note_value', 'Note'), ('message', 'Message'),
    ('priority', 'Priority'), ('documents', 'NDoc'), ('pages', 'NPag'), ('images', 'NImg'),
    ('data_received', 'DataRicevimento'), ('source', 'Fonte'), ('lock_user', 'LockUser'),
    ('lock_station', 'LockStation'), ('documents_exported', 'NDocExp'),
    ('pages_exported', 'NPagExp'), ('images_exported', 'NImgExp'), ('ins_user', 'InsUser'),
    ('ins_station', 'InsStation'), ('mod_date', 'ModDate'), ('mod_user', 'ModUser'),
    ('mod_station', 'ModStation'), ('export_date', 'ExportDate'), ('export_user', 'ExportUser'),
    ('export_station', 'ExportStation'), ('id', 'IDBatch'), ('path', 'Path'),
    ('sent', 'Inviato'), ('converted', 'Convertito'), ('groupon', 'Groupon_NumeroCoupon'),
    ('h3g', 'H3G_Barcode2D'), ('snam', 'Snam_Giustificativi'),
    ('fastweb_nomatch', 'FastWeb_NOMatch_DocID_Preatt'),
)

BATCH_GRID_COLUMNS = (
    ('client', 'Customer', 84), ('job', 'Job', 82), ('name', 'Name', 174), ('status', 'Status', 112),
    ('box', 'Box', 62), ('support', 'Supporto', 72), ('dimension', 'Dimensione', 82),
    ('date', 'InsDate', 112), ('note', 'Note', 60), ('message', 'Message', 120),
    ('priority', 'Priority', 72), ('documents', 'NDoc', 58), ('pages', 'NPag', 58), ('images', 'NImg', 58),
    ('data_received', 'DataRicevimento', 132), ('source', 'Fonte', 90), ('lock_user', 'LockUser', 110),
    ('lock_station', 'LockStation', 110), ('documents_exported', 'NDocExp', 72),
    ('pages_exported', 'NPagExp', 72), ('images_exported', 'NImgExp', 72), ('ins_user', 'InsUser', 110),
    ('ins_station', 'InsStation', 110), ('mod_date', 'ModDate', 112), ('mod_user', 'ModUser', 110),
    ('mod_station', 'ModStation', 110), ('export_date', 'ExportDate', 112), ('export_user', 'ExportUser', 110),
    ('export_station', 'ExportStation', 110), ('id', 'IDBatch', 96), ('path', 'Path', 220),
    ('sent', 'Inviato', 72), ('converted', 'Convertito', 82), ('groupon', 'Groupon_NumeroCoupon', 180),
    ('h3g', 'H3G_Barcode2D', 150), ('snam', 'Snam_Giustificativi', 160),
    ('fastweb_nomatch', 'FastWeb_NOMatch_DocID_Preatt', 210),
)


class LegacyMonitor:
    def __init__(self):
        self.bridge = LegacyWorkspace(None)

    def batches(self, status=None, *, client=None, job=None, site_line=None, batch_search=None, batch_name=None,
                date_from=None, date_to=None,
                page=1, page_size=PAGE_SIZE, descending=False):
        return self.bridge.request('monitor-list', status=status, client=client, job=job, batch_search=batch_search,
                                   site_line=site_line, batch_name=batch_name,
                                   date_from=date_from, date_to=date_to, page=page, page_size=page_size,
                                   descending=descending)

    def batch_snapshot(self, batch_id):
        return self._inspect(batch_id, 'monitor-batch')

    def statistics(self, selections, *, review_login=None):
        from datavalidation_app.monitor_statistics import complete_statistics

        entries = self.bridge.request('monitor-statistics', selections=selections,
                                      review_login=review_login)['entries']
        return complete_statistics(entries)

    def open_batch_folder(self, batch_id, *, review_login=None):
        folder = Path(self._inspect(batch_id, 'monitor-batch-folder', review_login=review_login)['directory'])
        try:
            os.startfile(folder, 'open')
        except OSError as error:
            raise WorkflowError('Could not open the local batch folder.') from error

    def export_batches(self, *, descending=False, **filters):
        return self.bridge.request('monitor-export-batches', descending=descending, **filters)['batches']

    def edit_field(self, batch_id, document, field_id, value, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to edit a field.')
        return LegacyWorkspace(int(key)).request('monitor-edit-field', document=document, field_id=field_id,
                                                value=value, row_version=row_version,
                                                username=username, password=password)

    def job_definition(self, batch_id):
        return self._inspect(batch_id, 'monitor-job')

    def status_history(self, batch_id):
        return self._inspect(batch_id, 'monitor-status-history')['entries']

    def batch_history(self, batch_id):
        return self._inspect(batch_id, 'monitor-batch-history')

    def sessions(self, date_from, date_to, *, username='', line=''):
        return self.bridge.request('monitor-sessions', date_from=date_from, date_to=date_to,
                                   username=username, line=line)['entries']

    def stations(self):
        return self.bridge.request('monitor-stations')['entries']

    def users(self):
        return self.bridge.request('monitor-users')['entries']

    def production(self, *, client='', job='', line='', status='', date_from='', date_to='', review_login=None):
        return self.bridge.request('monitor-production', client=client, job=job, line=line, status=status,
                                   date_from=date_from, date_to=date_to, review_login=review_login)['entries']

    def storici(self, date_from='', date_to='', *, username=''):
        return self.bridge.request('monitor-storici', date_from=date_from, date_to=date_to,
                                   username=username)['entries']

    def zip_intake(self):
        return self.bridge.request('monitor-zip-intake')['archives']

    def set_priority(self, batch_id, priority, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to change priority.')
        return LegacyWorkspace(int(key)).request('monitor-set-priority', priority=priority,
                                                 row_version=row_version, username=username, password=password)

    def set_status(self, batch_id, status, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to change status.')
        return LegacyWorkspace(int(key)).request('monitor-set-status', status=status,
                                                 row_version=row_version, username=username, password=password)

    def status_options(self, batch_id, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to change status.')
        return LegacyWorkspace(int(key)).request('monitor-status-options', row_version=row_version,
                                                 username=username, password=password)['statuses']

    def unlock_batch(self, batch_id, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to unlock.')
        return LegacyWorkspace(int(key)).request('monitor-unlock', row_version=row_version,
                                                 username=username, password=password)

    def reviewers(self, batch_id):
        return self._inspect(batch_id, 'monitor-reviewers')['reviewers']

    def assign_batch(self, batch_id, assignee, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to reassign.')
        return LegacyWorkspace(int(key)).request('monitor-assign', assignee=assignee, row_version=row_version,
                                                 username=username, password=password)

    def routing_options(self, batch_id):
        return self._inspect(batch_id, 'monitor-routing-options')

    def route_batch(self, batch_id, site_line, assignee, row_version, username, password):
        key = str(batch_id)
        if key == '1001' or not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Choose a disposable fixture batch to reassign.')
        return LegacyWorkspace(int(key)).request('monitor-route', site_line=site_line, assignee=assignee,
                                                 row_version=row_version, username=username, password=password)

    def processing_log(self, batch_id, filename=None, *, review_login=None):
        return self._inspect(batch_id, 'monitor-processing-log', filename=filename, review_login=review_login)

    def _inspect(self, batch_id, action, **arguments):
        key = str(batch_id)
        if not FIXTURE_BATCH_ID.fullmatch(key):
            raise WorkflowError('Select a supported isolated fixture batch.')
        return LegacyWorkspace(int(key)).request(action, **arguments)

    def _export_directory(self, batch_id):
        key = str(batch_id)
        if len(key) > 19 or not key.isascii() or not key.isdecimal() or int(key) <= 0:
            raise WorkflowError('Select a valid batch to open its export files.')
        return OUTPUT_ROOT / str(int(key))

    def _check_export_path(self, path):
        for item in (OUTPUT_ROOT.parent, OUTPUT_ROOT, path.parent, path):
            if item.is_symlink() or item.is_junction():
                raise WorkflowError('Local export files and folders cannot be links.')

    def export_log(self, batch_id):
        key = str(batch_id)
        directory = self._export_directory(key)
        path = directory / 'export-log.json'
        try:
            self._check_export_path(path)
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

    def open_export_pdf(self, batch_id, filename):
        if not PDF_FILENAME.fullmatch(filename):
            raise WorkflowError('Select a valid exported PDF.')
        path = self._export_directory(batch_id) / filename
        try:
            self._check_export_path(path)
            if not path.is_file():
                raise WorkflowError(f'{filename} is missing from the local batch export.')
            os.startfile(path, 'open')
        except OSError as error:
            if getattr(error, 'winerror', None) == 1155:
                import winreg

                for browser in ('chrome.exe', 'msedge.exe'):
                    try:
                        key = rf'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{browser}'
                        executable = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE, key)
                        if os.path.isabs(executable):
                            os.startfile(executable, 'open', path.as_uri())
                            return
                    except OSError:
                        continue
            raise WorkflowError(f'Could not open {filename}. Check the file and your PDF app.') from error


class MonitorActionDialog(simpledialog.Dialog):
    action = 'Change priority'

    def __init__(self, parent, batch):
        self.batch = batch
        super().__init__(parent, title=f'{self.action} for batch {batch["id"]}')

    def body(self, master):
        fields = []
        if self.action == 'Change priority':
            self.priority = ttk.Combobox(master, values=list(range(10)), state='readonly', width=8)
            self.priority.set(str(self.batch['priority']))
            fields.append(('Priority', self.priority))
        elif self.action == 'Change status':
            self.status = ttk.Combobox(master, state='disabled', width=24)
            fields.append(('Status', self.status))
        elif self.action in ('Publish note', 'Publish document type', 'Publish document subtype'):
            shared = self.batch['document'] == 0
            scope = 'Shared batch note' if shared else f'Document {self.batch["document"]}'
            options = self.batch.get('options')
            label = self.batch['field_label']
            message = ('An incompatible subtype will be cleared. Review the document again.'
                       if self.action == 'Publish document type' else f'The {label.lower()} will be pending review.')
            ttk.Label(master, text=f'{scope}. {message}',
                      wraplength=320).grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 8))
            if options:
                self.value = ttk.Combobox(master, values=options, state='readonly', width=32)
                if self.batch['value'] in options:
                    self.value.set(self.batch['value'])
            else:
                self.value = ttk.Entry(master, width=32)
                self.value.insert(0, self.batch['value'] or '')
            fields.append((label, self.value))
        elif self.action == 'Assign reviewer':
            self.assignee = ttk.Combobox(master, values=(UNASSIGNED, *self.batch['reviewers']),
                                        state='readonly', width=24)
            self.assignee.set(self.batch['assignee'] or UNASSIGNED)
            fields.append(('Assigned reviewer', self.assignee))
        elif self.action == 'Assign site/line':
            self.site_line = ttk.Combobox(master, values=(UNASSIGNED, *self.batch['lines']), state='readonly', width=24)
            self.site_line.set(self.batch.get('site_line') or UNASSIGNED)
            self.assignee = ttk.Combobox(master, state='readonly', width=24)
            self.assignee.set(self.batch.get('assignee') or UNASSIGNED)
            self.site_line.bind('<<ComboboxSelected>>', self.update_reviewers)
            self.update_reviewers()
            fields.extend((('Site / line', self.site_line), ('Assigned reviewer', self.assignee)))
        elif self.action == 'Unlock':
            ttk.Label(master, text='Release the review lock so the batch can resume from its working copy.',
                      wraplength=300).grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 8))
        self.username = ttk.Entry(master, width=24)
        self.password = ttk.Entry(master, width=24, show='*')
        if self.action == 'Sign in':
            self.username.insert(0, self.batch['assignee'])
            if self.batch['assignee']:
                self.username.configure(state='readonly')
        fields.extend((('Fixture username', self.username), ('Fixture password', self.password)))
        for row, (label, control) in enumerate(fields, start=1):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=4)
            control.grid(row=row, column=1, sticky='ew', pady=4)
        self.feedback = ttk.Label(master, foreground='#94252f')
        self.feedback.grid(row=len(fields)+1, column=0, columnspan=2, sticky='w')
        return self.password if self.action == 'Sign in' else fields[0][1]

    def buttonbox(self):
        box = ttk.Frame(self, padding=(10, 0, 10, 10))
        self.submit_button = ttk.Button(box, text=self.action, command=self.ok)
        self.submit_button.pack(side='left', padx=(0, 8))
        ttk.Button(box, text='Cancel', command=self.cancel).pack(side='left')
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)
        box.pack()

    def validate(self):
        if self.action == 'Change priority' and self.priority.get() not in map(str, range(10)):
            self.feedback.configure(text='Choose a priority from 0 through 9.')
            return False
        if self.action == 'Publish note' and (
            not self.value.get().strip() or len(self.value.get()) > self.batch['max_length']
        ):
            self.feedback.configure(text=f'Enter a note of up to {self.batch["max_length"]} characters.')
            return False
        if self.action in ('Publish document type', 'Publish document subtype') and self.value.get() not in self.batch['options']:
            self.feedback.configure(text=f'Choose an available {self.batch["field_label"]}.')
            return False
        if not self.username.get() or not self.password.get():
            self.feedback.configure(text='Enter your fixture username and password.')
            return False
        return True

    def apply(self):
        self.result = self.username.get(), self.password.get()
        if self.action == 'Change priority':
            self.result = (int(self.priority.get()), *self.result)
        elif self.action in ('Publish note', 'Publish document type', 'Publish document subtype'):
            self.result = (self.value.get(), *self.result)
        elif self.action == 'Change status':
            self.result = (self.status.get(), *self.result)
        elif self.action in ('Assign reviewer', 'Assign site/line'):
            assignee = self.assignee.get()
            self.result = ('' if assignee == UNASSIGNED else assignee, *self.result)
            if self.action == 'Assign site/line':
                line = self.site_line.get()
                self.result = ('' if line == UNASSIGNED else line, *self.result)
        self.password.delete(0, 'end')


class PriorityDialog(MonitorActionDialog):
    pass


class EditFieldDialog(MonitorActionDialog):
    action = 'Publish note'

    def __init__(self, parent, batch):
        if batch.get('options'):
            self.action = f'Publish {batch["field_label"].lower()}'
        super().__init__(parent, batch)


class StatusDialog(MonitorActionDialog):
    action = 'Change status'

    def __init__(self, parent, batch, load_statuses):
        self.load_statuses = load_statuses
        self.destinations = ()
        super().__init__(parent, batch)

    def body(self, master):
        super().body(master)
        return self.username

    def buttonbox(self):
        super().buttonbox()
        self.submit_button.configure(text='Load allowed statuses')

    def validate(self):
        if not super().validate():
            return False
        if self.destinations:
            if self.status.get() in self.destinations:
                return True
            self.feedback.configure(text='Choose an available status.')
            return False

        try:
            self.destinations = tuple(self.load_statuses(self.username.get(), self.password.get()))
        except WorkflowError as error:
            self.feedback.configure(text=str(error))
            return False
        if not self.destinations:
            self.feedback.configure(text='No statuses are available to this fixture account.')
            return False
        self.username.configure(state='readonly')
        self.password.configure(state='readonly')
        self.status.configure(values=self.destinations, state='readonly')
        if self.batch['sql_status'] in self.destinations:
            self.status.set(self.batch['sql_status'])
        self.status.focus_set()
        self.submit_button.configure(text=self.action)
        self.feedback.configure(text='')
        return False

    def apply(self):
        self.password.configure(state='normal')
        super().apply()


class UnlockDialog(MonitorActionDialog):
    action = 'Unlock'


class AssigneeDialog(MonitorActionDialog):
    action = 'Assign reviewer'


class RoutingDialog(MonitorActionDialog):
    action = 'Assign site/line'

    def update_reviewers(self, _event=None):
        line = self.site_line.get()
        choices = self.batch['routing_reviewers'].get('' if line == UNASSIGNED else line, [])
        self.assignee.configure(values=(UNASSIGNED, *choices))
        if self.assignee.get() not in (UNASSIGNED, *choices):
            self.assignee.set(UNASSIGNED)


class ReviewLoginDialog(MonitorActionDialog):
    action = 'Sign in'


class BatchSearchDialog(simpledialog.Dialog):
    def __init__(self, parent, filters, initial_field):
        self.filters = filters
        self.initial_field = initial_field
        super().__init__(parent, title='Cerca batch')

    def body(self, parent):
        self.entries = []
        for row, (label, value) in enumerate(zip(('IDBatch', 'Dal (YYYY-MM-DD)', 'Al (YYYY-MM-DD)', 'Nome batch'),
                                                  self.filters, strict=True)):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', padx=(4, 8), pady=3)
            entry = ttk.Entry(parent, width=22)
            entry.insert(0, value)
            entry.grid(row=row, column=1, sticky='ew', padx=4, pady=3)
            self.entries.append(entry)
        return self.entries[self.initial_field]

    def buttonbox(self):
        actions = ttk.Frame(self, padding=(8, 2, 8, 8))
        actions.pack(fill='x')
        ttk.Button(actions, text='Annulla', command=self.cancel).pack(side='right')
        ttk.Button(actions, text='Cerca', command=self.ok).pack(side='right', padx=5)
        ttk.Button(actions, text='Pulisci', command=self.clear).pack(side='left')
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)

    def clear(self):
        for entry in self.entries:
            entry.delete(0, 'end')
        self.entries[self.initial_field].focus_set()

    def apply(self):
        self.result = tuple(entry.get().strip() for entry in self.entries)


class BatchLocksPanel(ttk.Frame):
    columns_by_station = (
        ('station', 'Postazione', 150), ('reviewer', 'Utente', 126), ('id', 'ID batch', 86),
        ('name', 'Nome', 150), ('status', 'Stato', 104), ('client', 'Cliente', 112), ('job', 'Lavoro', 118),
    )

    def __init__(self, parent, load_rows, *, by_user=False):
        super().__init__(parent, padding=5)
        self.load_rows = load_rows
        station, user, *batch_columns = self.columns_by_station
        self.columns = (user, station, *batch_columns) if by_user else self.columns_by_station
        self.refresh_button = ttk.Button(self, text='Aggiorna', command=self.refresh)
        self.refresh_button.pack(anchor='w', pady=(0, 4))
        grid = ttk.Frame(self)
        grid.pack(fill='both', expand=True)
        self.table = ttk.Treeview(grid, columns=[key for key, _, _ in self.columns], show='headings')
        for key, label, width in self.columns:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=60)
        vertical = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        horizontal = ttk.Scrollbar(grid, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.note = ttk.Label(self)
        self.note.pack(anchor='w', pady=(4, 0))

    def refresh(self):
        self.table.delete(*self.table.get_children())
        try:
            entries = self.load_rows()
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        for row in entries:
            self.table.insert('', 'end', iid=str(row['id']), values=[row[key] for key, _, _ in self.columns])
        self.note.configure(text=f'Batch in uso: {len(entries)}', foreground='')


class MonitorPanel(ttk.Frame):
    def __init__(self, parent, monitor=None):
        super().__init__(parent, padding=(2, 2))
        self.monitor = monitor or LegacyMonitor()
        self.log_window = None
        self.processing_log_window = None
        self.explorer_window = None
        self.job_window = None
        self.status_history_window = None
        self.batch_history_window = None
        self.zip_intake_window = None
        self.page = 1
        self.descending = False
        self.applied_filters = None
        self.visible_batches = {}
        self.total_batches = 0
        from datavalidation_app.monitor_sessions import SessionsPanel, StoriciPanel
        from datavalidation_app.monitor_production import ProductionPanel

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both', expand=True)
        self.batches_tab = ttk.Frame(self.tabs, padding=(3, 3))
        self.tabs.add(self.batches_tab, text='Batches')
        self.postazioni_tab = BatchLocksPanel(self.tabs, self.monitor.stations)
        self.tabs.add(self.postazioni_tab, text='Postazioni')
        self.utenti_tab = BatchLocksPanel(self.tabs, self.monitor.users, by_user=True)
        self.tabs.add(self.utenti_tab, text='Utenti')
        self.lock_tabs = {str(tab): tab for tab in (self.postazioni_tab, self.utenti_tab)}
        self.storici_view = StoriciPanel(self.tabs, self.monitor)
        self.tabs.add(self.storici_view, text='Storici')
        self.produzione_tab = ProductionPanel(self.tabs, self.monitor.production)
        self.tabs.add(self.produzione_tab, text='Produzione')
        self.sessions_view = SessionsPanel(self.tabs, self.monitor)
        self.tabs.add(self.sessions_view, text='Sessioni')

        root = parent.winfo_toplevel()
        menubar = tk.Menu(root)
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label='Esci', command=root.destroy)
        menubar.add_cascade(label='File', menu=file_menu)
        view_menu = tk.Menu(menubar, tearoff=False)
        view_menu.add_command(label='Aggiorna', accelerator='F5', command=self.refresh_current_tab)
        root.bind('<F5>', lambda _: self.refresh_current_tab(), add='+')
        view_menu.add_command(label='Azzera filtri', command=self.clear_filters)
        menubar.add_cascade(label='Visualizza', menu=view_menu)
        self.batch_menu = tk.Menu(menubar, tearoff=False)
        for label, command in (
            ('Modifica campi', self.explore_batch),
            ('Storico stato', self.show_status_history),
            ('Storico batch', self.show_batch_history),
            ('Apri log export', self.open_export_log),
            ('Log di elaborazione', self.open_processing_log),
            ('Statistiche', self.show_statistics),
            ('Cambia priorità', self.change_priority),
            ('Cambia stato', self.change_status),
            ('Sblocca batch', self.unlock_batch),
            ('Assegna operatore', self.assign_batch),
            ('Assegna sede/linea', self.route_batch),
        ):
            self.batch_menu.add_command(label=label, command=command, state='disabled')
        menubar.add_cascade(label='Batch', menu=self.batch_menu)
        tools_menu = tk.Menu(menubar, tearoff=False)
        tools_menu.add_command(label='Opzioni', state='disabled')
        tools_menu.add_command(label='Esporta in excel', state='disabled')
        tools_menu.add_command(label='Esporta in CSV', command=self.export_batch_list)
        tools_menu.add_command(label='Apri cartella di output', command=self.open_output_folder)
        tools_menu.add_command(label='Produttività', state='disabled')
        tools_menu.add_separator()
        tools_menu.add_command(label='Importa flussi aggiornamento', state='disabled')
        tools_menu.add_command(label='Esegui processo', state='disabled')
        menubar.add_cascade(label='Strumenti', menu=tools_menu)
        menubar.add_cascade(label='?', menu=tk.Menu(menubar, tearoff=False))
        root.configure(menu=menubar)
        self.menubar = menubar
        self.view_menu = view_menu
        self.tools_menu = tools_menu
        self.tabs.bind('<<NotebookTabChanged>>', self.on_tab_changed)

        toolbar = ttk.Frame(self.batches_tab)
        toolbar.grid(row=0, column=0, sticky='ew', pady=(0, 3))
        actions = ttk.Frame(toolbar)
        actions.pack(side='left')
        self.toolbar_images = {}
        toolbar_actions = (
            ('edit', 'Modifica campi', self.explore_batch, 'disabled'),
            ('delete', 'Elimina batch', None, 'disabled'),
            ('new', 'Nuovo batch', None, 'disabled'),
            ('status', 'Cambia stato', self.change_status, 'disabled'),
            ('priority', 'Cambia priorità', self.change_priority, 'disabled'),
            ('export', 'Esporta in CSV', self.export_batch_list, 'disabled'),
            ('merge', 'Unisci batch', None, 'disabled'),
            ('statistics', 'Statistiche', self.show_statistics, 'disabled'),
            ('assign', 'Assegna operatore', self.assign_batch, 'disabled'),
        )
        self.explore_button = None
        self.batch_export_button = None
        self.status_button = None
        self.priority_button = None
        self.assign_button = None
        self.statistics_button = None
        self.statistics_window = None
        for icon_name, tooltip, command, state in toolbar_actions:
            image = self._toolbar_image(icon_name)
            button = ttk.Button(actions, image=image, command=command, state=state, width=0)
            button.pack(side='left', padx=(0, 1))
            if icon_name == 'edit': self.explore_button = button
            elif icon_name == 'export': self.batch_export_button = button
            elif icon_name == 'status': self.status_button = button
            elif icon_name == 'priority': self.priority_button = button
            elif icon_name == 'assign': self.assign_button = button
            elif icon_name == 'statistics': self.statistics_button = button
        filters = ttk.Frame(toolbar)
        filters.pack(side='left', fill='x', expand=True)

        self.client_filter = ttk.Combobox(filters, state='readonly', width=11, values=(ALL_CLIENTS,))
        self.job_filter = ttk.Combobox(filters, state='readonly', width=11, values=(ALL_JOBS,))
        self.status = tk.StringVar(master=self, value=ALL_STATUSES)
        self.status_filter = ttk.Combobox(filters, textvariable=self.status, state='readonly', width=12,
                                         values=(ALL_STATUSES,))
        self.site_lines = (None, '')
        self.site_line_filter = ttk.Combobox(filters, state='readonly', width=12,
                                            values=(ALL_SITE_LINES, UNASSIGNED))
        for column, (caption, control) in enumerate((
            ('Cliente', self.client_filter), ('Lavoro', self.job_filter),
            ('Stato', self.status_filter), ('Sede', self.site_line_filter),
        )):
            ttk.Label(filters, text=caption).grid(row=0, column=column * 2, padx=(2, 2), sticky='w')
            control.grid(row=0, column=column * 2 + 1, padx=(0, 5), sticky='ew')
            filters.columnconfigure(column * 2 + 1, weight=1)
            control.bind('<Return>', lambda _: self.refresh())
            control.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        self.client_filter.current(0)
        self.job_filter.current(0)
        self.status_filter.current(0)
        self.site_line_filter.current(0)

        self.batch_search = ttk.Entry(toolbar, width=16)
        self.batch_name = ttk.Entry(toolbar, width=22)
        self.date_from = ttk.Entry(toolbar, width=12)
        self.date_to = ttk.Entry(toolbar, width=12)
        self.search_button = ttk.Button(toolbar, image=self._toolbar_image('search'), command=self.search_batches,
                                        width=0)
        self.search_button.pack(side='right', before=filters, padx=(1, 0))
        self.filter_button = ttk.Button(toolbar, image=self._toolbar_image('filter'),
                                        command=lambda: self.search_batches(1),
                                        width=0)
        self.filter_button.pack(side='right', before=filters, padx=(1, 0))

        grid = ttk.Frame(self.batches_tab)
        grid.grid(row=1, column=0, sticky='nsew')
        columns = tuple(key for key, _, _ in BATCH_GRID_COLUMNS) + ('assignee', 'site_line')
        display_columns = tuple(key for key, _, _ in BATCH_GRID_COLUMNS)
        self.table = ttk.Treeview(grid, columns=columns, displaycolumns=display_columns,
                                  show='headings', selectmode='extended')
        for column, label, width in BATCH_GRID_COLUMNS:
            self.table.heading(column, text=label)
            self.table.column(column, width=width, minwidth=width, stretch=False)
        for column in columns:
            if column not in display_columns:
                self.table.column(column, width=0, minwidth=0, stretch=False)
        self.table.heading('id', text='IDBatch', command=self.toggle_batch_sort)
        horizontal = ttk.Scrollbar(grid, orient='horizontal', command=self.table.xview)
        self.table.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        self.table.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        scrollbar.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=scrollbar.set)
        self.grid_rules = TableRules(self.table, display_columns, self.post_batch_context)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.update_selection())
        self.table.bind('<Double-1>', lambda _: self.explore_batch())
        self.table.bind('<Return>', lambda _: self.explore_batch())
        self.build_batch_context_menu()
        self.table.bind('<Button-3>', self.post_batch_context)
        self.table.bind('<Shift-F10>', self.post_batch_context)
        context_key = '<App>' if self.tk.call('tk', 'windowingsystem') == 'win32' else '<Menu>'
        self.table.bind(context_key, self.post_batch_context)

        footer = ttk.Frame(self.batches_tab, relief='sunken', padding=(5, 2))
        footer.grid(row=2, column=0, sticky='ew', pady=(2, 0))
        self.note = ttk.Label(footer, text='')
        self.note.pack(side='left')
        self.found_label = ttk.Label(footer, text='Trovati 0')
        self.found_label.pack(side='left', padx=(12, 28))
        self.selection_totals = ttk.Label(footer, text='Selezionate 0 / 0 (0 KB)')
        self.selection_totals.pack(side='left')
        self.next_page = ttk.Button(footer, text='>', width=3, state='disabled',
                                    command=lambda: self.refresh(self.page + 1))
        self.previous_page = ttk.Button(footer, text='<', width=3, state='disabled',
                                        command=lambda: self.refresh(self.page - 1))
        self.page_label = ttk.Label(footer, text='')
        self.page_size_selector = ttk.Combobox(footer, state='readonly', width=5, values=PAGE_SIZES)
        self.page_size_selector.set('1000')
        self.page_size_selector.bind('<<ComboboxSelected>>', lambda _: self.refresh())
        self.batches_tab.grid_columnconfigure(0, weight=1)
        self.batches_tab.grid_rowconfigure(1, weight=1)
        self.refresh()

    def _toolbar_image(self, name):
        if name not in self.toolbar_images:
            image = tk.PhotoImage(master=self, file=str(TOOLBAR_ICON_ROOT / f'{name}.png'))
            self.toolbar_images[name] = image.subsample(2, 2) if image.width() > 20 else image
        return self.toolbar_images[name]

    def search_batches(self, initial_field=0):
        entries = (self.batch_search, self.date_from, self.date_to, self.batch_name)
        dialog = BatchSearchDialog(self, tuple(entry.get() for entry in entries), initial_field)
        if dialog.result is not None:
            for entry, value in zip(entries, dialog.result, strict=True):
                entry.delete(0, 'end')
                entry.insert(0, value)
            self.refresh()

    def open_output_folder(self):
        try:
            self.monitor._check_export_path(OUTPUT_ROOT)
            OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
            os.startfile(OUTPUT_ROOT, 'open')
        except (OSError, WorkflowError) as error:
            self.note.configure(text=f'Could not open output folder: {error}', foreground='#94252f')

    def _selected_batch_id(self):
        selection = self.table.selection()
        return selection[0] if len(selection) == 1 else None

    def build_batch_context_menu(self):
        self.batch_context = tk.Menu(self.table, tearoff=False)
        self.batch_views = tk.Menu(self.batch_context, tearoff=False, postcommand=self.populate_batch_views)
        self.context_actions = {}
        for label, command, requirement in (
            ('Modifica batch', self.explore_batch, 'inspect'),
            ('Layout', None, None),
            ('Modifica campi batch', self.explore_batch, 'inspect'),
            ('Visualizza', self.batch_views, 'inspect'),
            ('Rinomina', None, None),
            ('Cancella', None, None),
            ('Cancella da Alfresco', None, None),
            ('Dividi', None, None),
            ('Unisci', None, None),
            ('Duplica', None, None),
            ('Copia negli appunti', None, None),
            ('Cambia stato', self.change_status, 'edit'),
            ('Cambia priorità', self.change_priority, 'edit'),
            ('Assegna Supporto', None, None),
            ('Stampa Etichette', None, None),
            ('Assegna a sede / utente', self.route_batch, 'edit'),
            ('Assegna operatore', self.assign_batch, 'edit'),
            ('Sposta in altra applicazione', None, None),
            ('Importa', None, None),
            ('Esporta', None, None),
            ('Invia a', None, None),
            ('Statistiche', self.show_statistics, 'statistics'),
            ('Statistiche personalizzate', None, None),
            ('Verifica pubblicazione', None, None),
            ('Apri cartella', self.open_selected_batch_folder, 'inspect'),
            ('Sblocca', self.unlock_batch, 'unlock'),
            ('Aggiorna', self.refresh, None),
            ('Invia email', None, None),
        ):
            if label in ('Visualizza', 'Cambia stato', 'Assegna Supporto', 'Importa', 'Statistiche', 'Apri cartella'):
                self.batch_context.add_separator()
            state = 'normal' if command is not None and requirement is None else 'disabled'
            if isinstance(command, tk.Menu):
                self.batch_context.add_cascade(label=label, menu=command, state=state)
            else:
                self.batch_context.add_command(label=label, command=command, state=state)
            if requirement:
                self.context_actions[label] = requirement

    def post_batch_context(self, event):
        if event.type == tk.EventType.ButtonPress:
            row = self.table.identify_row(event.y_root - self.table.winfo_rooty())
            if not row:
                return 'break'
            if row not in self.table.selection():
                self.table.selection_set(row)
            self.table.focus(row)
            self.table.focus_set()
            x, y = event.x_root, event.y_root
        else:
            selection = self.table.selection()
            if not selection:
                return 'break'
            row = self.table.focus()
            if row not in selection:
                row = selection[0]
            self.table.see(row)
            self.table.update_idletasks()
            box = self.table.bbox(row)
            if not box:
                return 'break'
            x, y = self.table.winfo_rootx() + 12, self.table.winfo_rooty() + box[1] + box[3]
        self.update_selection()
        try:
            self.batch_context.tk_popup(x, y)
        finally:
            self.batch_context.grab_release()
        return 'break'

    def populate_batch_views(self):
        menu = self.batch_views
        menu.delete(0, 'end')
        batch_id = self._selected_batch_id()
        if not batch_id:
            return
        menu.add_command(label='Documenti e scansioni', command=self.explore_batch)
        menu.add_command(label='Storico stato', command=self.show_status_history)
        menu.add_command(label='Storico batch', command=self.show_batch_history)
        menu.add_command(label='Log di elaborazione', command=self.open_processing_log)
        try:
            log = json.loads(self.monitor.export_log(batch_id))
        except WorkflowError:
            menu.add_command(label='Log di esportazione', state='disabled')
            return
        menu.add_command(label='Log di esportazione', command=self.open_export_log)
        for entry in log['documents']:
            filename = entry.get('pdf') if isinstance(entry, dict) else None
            if isinstance(filename, str) and PDF_FILENAME.fullmatch(filename):
                menu.add_command(label=filename, command=lambda name=filename: self.open_selected_pdf(batch_id, name))

    def open_selected_pdf(self, batch_id, filename):
        if self._selected_batch_id() != batch_id:
            return
        try:
            self.monitor.open_export_pdf(batch_id, filename)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')

    def open_selected_batch_folder(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            return
        try:
            self.monitor.open_batch_folder(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')

    def update_selection(self):
        selection = self.table.selection()
        size_kb = 0
        for batch_id in selection:
            value = str(self.visible_batches.get(batch_id, {}).get('dimension', '')).replace('KB', '').strip()
            try:
                size_kb += int(round(float(value.replace(',', '.'))))
            except (ValueError, OverflowError):
                continue
        self.selection_totals.configure(
            text=f'Selezionate {len(selection)} / {self.total_batches} ({size_kb:,} KB)')

        batch_id = self._selected_batch_id()
        batch = self.visible_batches.get(batch_id, {})
        states = {
            'inspect': 'normal' if batch.get('inspection_available') else 'disabled',
            'edit': 'normal' if batch.get('priority_available') else 'disabled',
            'unlock': 'normal' if batch.get('unlock_available') else 'disabled',
            'statistics': 'normal' if selection and all(
                self.visible_batches.get(key, {}).get('inspection_available')
                and not (self.visible_batches[key].get('lock_user') or self.visible_batches[key].get('lock_station'))
                for key in selection) else 'disabled',
        }
        self.explore_button.configure(state=states['inspect'])
        self.batch_export_button.configure(state='normal' if self.visible_batches else 'disabled')
        for button in (self.status_button, self.priority_button, self.assign_button):
            button.configure(state=states['edit'])
        for label in ('Modifica campi', 'Storico stato', 'Storico batch', 'Apri log export', 'Log di elaborazione'):
            self.batch_menu.entryconfigure(label, state=states['inspect'])
        for label in ('Cambia priorità', 'Cambia stato', 'Assegna operatore', 'Assegna sede/linea'):
            self.batch_menu.entryconfigure(label, state=states['edit'])
        self.batch_menu.entryconfigure('Sblocca batch', state=states['unlock'])
        self.batch_menu.entryconfigure('Statistiche', state=states['statistics'])
        self.statistics_button.configure(state=states['statistics'])
        for label, requirement in self.context_actions.items():
            self.batch_context.entryconfigure(label, state=states[requirement])

    def show_statistics(self):
        from datavalidation_app.monitor_statistics import StatisticsWindow

        selection = self.table.selection()
        if not selection:
            return
        try:
            entries = self.monitor.statistics([
                {'id': key, 'row_version': self.visible_batches[key]['row_version']} for key in selection
            ])
        except (WorkflowError, KeyError) as error:
            self.note.configure(text=str(error) or 'Refresh the selected batches.', foreground='#94252f')
            return
        if self.statistics_window is not None and self.statistics_window.winfo_exists():
            self.statistics_window.destroy()
        self.statistics_window = StatisticsWindow(self, entries)
        noun = 'batch' if len(entries) == 1 else 'batches'
        self.note.configure(text=f'Statistics loaded for {len(entries)} selected {noun} (published, read-only).',
                            foreground='#36504a')

    def change_priority(self):
        batch = self.visible_batches.get(self._selected_batch_id(), {})
        if not batch.get('priority_available'):
            return
        dialog = PriorityDialog(self, batch)
        if dialog.result is None:
            return
        priority, username, password = dialog.result
        dialog.result = None
        try:
            result = self.monitor.set_priority(batch['id'], priority, batch['row_version'], username, password)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh(self.page)
        if self.table.exists(str(batch['id'])):
            message = f'Batch {batch["id"]} priority is {priority}.'
            if not result['changed']:
                message = f'Batch {batch["id"]} already has priority {priority}.'
            self.note.configure(text=message, foreground='#36504a')

    def change_status(self):
        batch = self.visible_batches.get(self._selected_batch_id(), {})
        if not batch.get('priority_available'):
            return
        try:
            dialog = StatusDialog(self, batch, lambda username, password: self.monitor.status_options(
                batch['id'], batch['row_version'], username, password))
            if dialog.result is None:
                return
            status, username, password = dialog.result
            dialog.result = None
            result = self.monitor.set_status(batch['id'], status, batch['row_version'], username, password)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh(self.page)
        if self.table.exists(str(batch['id'])):
            message = f'Batch {batch["id"]} status is {result["status"]}.'
            if not result['changed']:
                message = f'Batch {batch["id"]} already has status {result["status"]}.'
            self.note.configure(text=message, foreground='#36504a')

    def unlock_batch(self):
        batch = self.visible_batches.get(self._selected_batch_id(), {})
        if not batch.get('unlock_available'):
            return
        dialog = UnlockDialog(self, batch)
        if dialog.result is None:
            return
        username, password = dialog.result
        dialog.result = None
        try:
            self.monitor.unlock_batch(batch['id'], batch['row_version'], username, password)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh(self.page)
        if self.table.exists(str(batch['id'])):
            self.note.configure(text=f'Batch {batch["id"]} unlocked. Resume it in DataValidation.',
                                foreground='#36504a')

    def assign_batch(self):
        batch = self.visible_batches.get(self._selected_batch_id(), {})
        if not batch.get('priority_available'):
            return
        try:
            reviewers = self.monitor.reviewers(batch['id'])
            dialog = AssigneeDialog(self, {**batch, 'reviewers': reviewers})
            if dialog.result is None:
                return
            assignee, username, password = dialog.result
            dialog.result = None
            result = self.monitor.assign_batch(batch['id'], assignee, batch['row_version'], username, password)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh(self.page)
        if self.table.exists(str(batch['id'])):
            name = result['assignee']
            self.note.configure(text=f'Batch {batch["id"]} assigned to {name}.' if name
                                else f'Batch {batch["id"]} is unassigned.', foreground='#36504a')

    def route_batch(self):
        batch = self.visible_batches.get(self._selected_batch_id(), {})
        if not batch.get('priority_available'):
            return
        try:
            options = self.monitor.routing_options(batch['id'])
            dialog = RoutingDialog(self, {**batch, 'lines': options['lines'],
                                          'routing_reviewers': options['reviewers']})
            if dialog.result is None:
                return
            line, assignee, username, password = dialog.result
            dialog.result = None
            self.monitor.route_batch(batch['id'], line, assignee, batch['row_version'], username, password)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh(self.page)
        self.note.configure(text=f'Batch {batch["id"]} site/line assignment saved.', foreground='#36504a')

    def explore_batch(self):
        from datavalidation_app.monitor_explorer import BatchExplorer

        batch_id = self._selected_batch_id()
        if not self.visible_batches.get(batch_id, {}).get('inspection_available'):
            return
        try:
            snapshot = self.monitor.batch_snapshot(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        if self.explorer_window is not None and self.explorer_window.winfo_exists():
            self.explorer_window.destroy()
        self.explorer_window = tk.Toplevel(self)
        self.explorer_window.title(f'Published batch explorer · {batch_id}')
        self.explorer_window.geometry('1180x780')
        self.explorer_window.minsize(850, 580)
        self.table_explorer = BatchExplorer(self.explorer_window, self.monitor, snapshot)
        self.table_explorer.pack(fill='both', expand=True)

    def inspect_job(self):
        from datavalidation_app.monitor_job import JobInspector

        batch_id = self._selected_batch_id()
        if not batch_id:
            return
        try:
            definition = self.monitor.job_definition(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        if self.job_window is not None and self.job_window.winfo_exists():
            self.job_window.destroy()
        self.job_window = tk.Toplevel(self)
        self.job_window.title(f'Read-only job inspector · Batch {batch_id}')
        self.job_window.geometry('860x640')
        self.job_window.minsize(680, 510)
        JobInspector(self.job_window, definition).pack(fill='both', expand=True)

    def show_status_history(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            return
        try:
            entries = self.monitor.status_history(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.status_history_window = self._history_window(
            self.status_history_window, f'Status history · Batch {batch_id}', entries,
            (('timestamp', 'Recorded at (SQL time)', 210), ('actor', 'Actor', 150),
             ('old_status', 'Old status', 145), ('new_status', 'New status', 145)),
            'No manual status changes recorded for this batch.',
        )

    def show_batch_history(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            return
        try:
            history = self.monitor.batch_history(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        empty = ('No history entries have been published for this batch.' if history['available']
                 else 'The published database has no local History table.')
        self.batch_history_window = self._history_window(
            self.batch_history_window, f'Batch history · Batch {batch_id}', history['entries'],
            (('operation', 'Operation', 315), ('timestamp', 'Recorded at (Jet time)', 175),
             ('station', 'Station', 125), ('actor', 'User', 125)),
            empty, caption='Published Jet history from Data.mdb',
        )

    def _history_window(self, previous, title, entries, columns, empty, *, caption=None):
        if previous is not None and previous.winfo_exists():
            previous.destroy()
        window = tk.Toplevel(self)
        window.title(title)
        window.geometry('800x340')
        window.minsize(580, 240)
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill='both', expand=True)
        if caption:
            ttk.Label(frame, text=caption).pack(anchor='w', pady=(0, 8))
        if not entries:
            ttk.Label(frame, text=empty).pack(anchor='w')
            return window
        keys = [key for key, _, _ in columns]
        table = ttk.Treeview(frame, columns=keys, show='headings', selectmode='browse')
        for key, label, width in columns:
            table.heading(key, text=label)
            table.column(key, width=width, minwidth=110)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=table.xview)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=table.yview)
        table.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        scroll.pack(side='right', fill='y')
        table.pack(side='left', fill='both', expand=True)
        for entry in entries:
            table.insert('', 'end', values=[entry[key] for key in keys])
        table.focus_set()
        return window

    def open_sessions(self):
        self.tabs.select(self.sessions_view)

    def open_storici(self):
        self.tabs.select(self.storici_view)

    def open_zip_intake(self):
        from datavalidation_app.monitor_zip_intake import ZipIntakePanel

        if self.zip_intake_window is not None and self.zip_intake_window.winfo_exists():
            self.zip_intake_window.lift()
            self.zip_intake_view.refresh()
            return
        self.zip_intake_window = tk.Toplevel(self)
        self.zip_intake_window.title('ZIP intake')
        self.zip_intake_window.geometry('950x460')
        self.zip_intake_window.minsize(700, 360)
        self.zip_intake_view = ZipIntakePanel(self.zip_intake_window, self.monitor)
        self.zip_intake_view.pack(fill='both', expand=True)
        self.zip_intake_view.refresh()

    def clear_filters(self):
        for selector in (self.status_filter, self.client_filter, self.job_filter, self.site_line_filter):
            selector.current(0)
        for entry in (self.batch_search, self.date_from, self.date_to, self.batch_name):
            entry.delete(0, 'end')
        self.refresh()

    def toggle_batch_sort(self):
        self.descending = not self.descending
        self.table.heading('id', text='Batch ID ↓' if self.descending else 'Batch ID ↑')
        self.refresh()

    def set_site_line_choices(self, catalog, chosen):
        lines = list(catalog)
        if chosen and chosen not in lines:
            lines.append(chosen)
        labels = []
        for label in (ALL_SITE_LINES, UNASSIGNED):
            while label in lines:
                label += ' (filter)'
            labels.append(label)
        self.site_lines = (None, '', *lines)
        self.site_line_filter.configure(values=(*labels, *lines))
        self.site_line_filter.current(self.site_lines.index(chosen))

    def on_tab_changed(self, _event=None):
        locks = self.lock_tabs.get(self.tabs.select())
        production_selected = self.tabs.select() == str(self.produzione_tab)
        state = 'disabled' if locks is not None or production_selected else 'normal'
        self.menubar.entryconfigure('Batch', state=state)
        self.view_menu.entryconfigure('Azzera filtri', state=state)
        self.tools_menu.entryconfigure('Esporta in CSV', state=state)
        if locks is not None:
            locks.refresh()

    def refresh_current_tab(self):
        selected = self.tabs.select()
        locks = self.lock_tabs.get(selected)
        if locks is not None:
            locks.refresh()
        elif selected == str(self.produzione_tab):
            self.produzione_tab.refresh()
        elif selected == str(self.storici_view):
            self.storici_view.search()
        elif selected == str(self.sessions_view):
            self.sessions_view.search()
        else:
            self.refresh()

    def refresh(self, page=1):
        has_next = False
        try:
            selected = self.table.selection()
            wanted = None if self.status.get() == ALL_STATUSES else self.status.get()
            client = self.client_filter.get()
            job = self.job_filter.get()
            site_line = self.site_lines[max(0, self.site_line_filter.current())]
            filters = dict(status=wanted, client=client if client.strip() and client != ALL_CLIENTS else None,
                           job=job if job.strip() and job != ALL_JOBS else None,
                           site_line=site_line,
                           batch_search=self.batch_search.get().strip() or None,
                           batch_name=self.batch_name.get().strip() or None,
                           date_from=self.date_from.get().strip() or None,
                           date_to=self.date_to.get().strip() or None)
            if filters != self.applied_filters:
                page = 1
            result = self.monitor.batches(**filters, page=page, page_size=int(self.page_size_selector.get()),
                                          descending=self.descending)
            if not result['batches'] and page > 1:
                self.refresh()
                return
            has_next = result['has_next']
            self.applied_filters = filters
            self.status_filter.configure(values=(ALL_STATUSES, *result['statuses']))
            self.client_filter.configure(values=(ALL_CLIENTS, *result['clients']))
            self.job_filter.configure(values=(ALL_JOBS, *result['jobs']))
            self.set_site_line_choices(result['site_lines'], site_line)
            self.total_batches = result.get('total_count', len(result['batches']))
            self.found_label.configure(text=f'Trovati {self.total_batches}')
            self.table.delete(*self.table.get_children())
            self.visible_batches = {str(batch['id']): batch for batch in result['batches']}
            for batch in result['batches']:
                row = dict(batch)
                row['date'] = batch.get('batch_date', '')
                row['status'] = batch.get('sql_status', '')
                self.table.insert('', 'end', iid=str(batch['id']),
                                  values=tuple(row.get(column, '') for column, _, _ in BATCH_GRID_COLUMNS)
                                  + (batch.get('assignee', ''), batch.get('site_line', '')))
            retained_selection = [batch_id for batch_id in selected if batch_id in self.visible_batches]
            if retained_selection:
                self.table.selection_set(retained_selection)
            self.grid_rules.schedule()
            self.note.configure(text='', foreground='#36504a')
        except WorkflowError as error:
            # Clear stale rows on failure rather than presenting old state as current.
            self.table.delete(*self.table.get_children())
            self.visible_batches = {}
            self.total_batches = 0
            self.found_label.configure(text='Trovati 0')
            self.note.configure(text=str(error), foreground='#94252f')
            page = 1
        self.page = page
        self.previous_page.pack_forget()
        self.page_label.pack_forget()
        self.next_page.pack_forget()
        if self.total_batches > int(self.page_size_selector.get()):
            self.previous_page.configure(state='normal' if page > 1 else 'disabled')
            self.next_page.configure(state='normal' if has_next else 'disabled')
            self.previous_page.pack(side='right', padx=(2, 0))
            self.page_label.configure(text=str(page))
            self.page_label.pack(side='right', padx=3)
            self.next_page.pack(side='right')
        self.update_selection()

    def export_batch_list(self):
        from datavalidation_app.monitor_sessions import save_csv

        if not self.visible_batches or self.applied_filters is None:
            return
        try:
            rows = self.monitor.export_batches(**self.applied_filters, descending=self.descending)
            if not rows:
                self.note.configure(text='No batches match the applied filters. Refresh the list.', foreground='#36504a')
                return
            columns = BATCH_EXPORT_COLUMNS
            headers = [label for _, label in columns]
            records = ([row[key] for key, _ in columns] for row in rows)
            if save_csv(self, 'monitor-batches.csv', headers, records):
                self.note.configure(text=f'Batches exported: {len(rows)}', foreground='#36504a')
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')

    def open_processing_log(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            self.note.configure(text='Select one batch to open its processing log.', foreground='#94252f')
            return
        try:
            log = self.monitor.processing_log(batch_id)
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        if self.processing_log_window is not None and self.processing_log_window.winfo_exists():
            self.processing_log_window.destroy()
        window = self.processing_log_window = tk.Toplevel(self)
        window.title(f'Log di elaborazione — batch {batch_id}')
        window.geometry('900x600')
        window.bind('<Escape>', lambda _: window.destroy())
        header = ttk.Frame(window, padding=12)
        header.pack(fill='x')
        ttk.Label(header, text='File').pack(side='left')
        self.processing_log_picker = ttk.Combobox(header, values=log['files'], width=50, state='readonly')
        self.processing_log_picker.pack(side='left', padx=8)
        ttk.Button(header, text='Chiudi', command=window.destroy).pack(side='right')
        note = ttk.Label(header, foreground='#94252f')
        note.pack(side='left')
        text = self.processing_log_text = ScrolledText(window, wrap='none', font=('Consolas', 10))
        across = ttk.Scrollbar(window, orient='horizontal', command=text.xview)
        text.configure(xscrollcommand=across.set)
        across.pack(side='bottom', fill='x', padx=12, pady=(0, 12))
        text.pack(fill='both', expand=True, padx=12)

        def show(content):
            text.configure(state='normal')
            text.delete('1.0', 'end')
            text.insert('1.0', content)
            text.configure(state='disabled')

        def select(_event=None):
            try:
                show(self.monitor.processing_log(batch_id, self.processing_log_picker.get())['text'])
                note.configure(text='')
            except WorkflowError as error:
                show('')
                note.configure(text=str(error))

        self.processing_log_picker.bind('<<ComboboxSelected>>', select)
        self.processing_log_picker.set(log['filename'])
        show(log['text'])
        self.note.configure(text=f"Opened {log['filename']} for batch {batch_id}.", foreground='#245946')

    def open_export_log(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            self.note.configure(text='Select one batch to open its export log.', foreground='#94252f')
            return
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

        pdfs = ttk.Frame(self.log_window, padding=(12, 0, 12, 12))
        pdfs.pack(fill='x')
        ttk.Label(pdfs, text='Exported PDFs').pack(anchor='w', pady=(0, 4))
        picker = ttk.Frame(pdfs)
        picker.pack(fill='x')
        selection = tk.StringVar(master=self.log_window, value='')
        filenames = [entry['pdf'] for entry in json.loads(text)['documents']
                     if isinstance(entry, dict) and isinstance(entry.get('pdf'), str)
                     and PDF_FILENAME.fullmatch(entry['pdf'])]
        selected_pdf = ttk.Combobox(picker, textvariable=selection, values=filenames, width=30,
                                    state='readonly' if filenames else 'disabled')
        selected_pdf.pack(side='left')
        if filenames:
            selected_pdf.current(0)
        note = ttk.Label(pdfs, text='' if filenames else 'This log has no PDF filenames to open.')

        def open_pdf():
            filename = selection.get()
            try:
                self.monitor.open_export_pdf(batch_id, filename)
            except WorkflowError as error:
                note.configure(text=str(error), foreground='#94252f')
            else:
                note.configure(text=f'Sent {filename} to your PDF viewer.', foreground='#245946')

        ttk.Button(picker, text='Open PDF', command=open_pdf,
                   state='normal' if filenames else 'disabled').pack(side='left', padx=(8, 0))
        note.pack(anchor='w', pady=(4, 0))
        self.log_text = ScrolledText(self.log_window, wrap='none', font=('Consolas', 10))
        self.log_text.pack(fill='both', expand=True, padx=12, pady=(0, 12))
        self.log_text.insert('1.0', text)
        self.log_text.configure(state='disabled')
        self.note.configure(text=f'Opened export-log.json for batch {batch_id}.', foreground='#245946')
