"""Manual DataValidation job and batch selection for the local SQL/Jet fixture."""

from collections import defaultdict
from datetime import datetime
from tkinter import ttk

from datavalidation_app.classic_review import CHROME
from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import ReviewLoginDialog
from datavalidation_app.store import WorkflowError
from datavalidation_app.table_rules import TableRules


QUEUE_COLUMNS = (
    ('name', 'Nome', 110), ('sql_status', 'Stato', 108), ('priority', 'Priorità', 48),
    ('documents', 'Documenti', 65), ('records', 'Records', 53), ('images', 'Immagini', 61),
    ('reviewer', 'Utente', 67), ('assignee', 'Assegnato', 68), ('inserted', 'Data', 104),
    ('id', 'ID batch', 79),
)


class BatchPicker(ttk.Frame):
    def __init__(self, window, on_open):
        style = ttk.Style(window)
        style.configure('Picker.TFrame', background=CHROME)
        style.configure('Picker.TLabel', background=CHROME, font=('Tahoma', 9))
        style.configure('Picker.TButton', font=('Tahoma', 9), padding=(4, 2))
        style.configure('Picker.Treeview', font=('Tahoma', 9), rowheight=19,
                        background='white', fieldbackground='white')
        style.configure('Picker.Treeview.Heading', font=('Tahoma', 8), padding=(2, 1))
        style.map('Picker.Treeview', background=[('selected', '#0965bd')], foreground=[('selected', 'white')])
        style.layout('Jobs.Picker.Treeview.Item', [
            ('Treeitem.padding', {'sticky': 'nswe', 'children': [('Treeitem.text', {'sticky': 'w'})]}),
        ])
        super().__init__(window, padding=8, style='Picker.TFrame')
        self.on_open = on_open
        self.jobs_by_row = {}
        self.batches_by_row = {}
        self.displayed_job = ()
        self.profile_ids = {}
        self.review_login = None
        window.title('Apri Batch')
        window.geometry('900x620')
        window.minsize(680, 370)
        window.bind('<F5>', lambda _: self.refresh())
        window.bind('<Escape>', lambda _: window.destroy())
        self.columnconfigure(0, minsize=180)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        header = ttk.Frame(self, style='Picker.TFrame')
        header.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 4))
        self.sign_in_button = ttk.Button(header, text='Cambia operatore…', command=self.sign_in,
                                         style='Picker.TButton')
        self.sign_in_button.pack(side='right', padx=(6, 0))
        self.profile = ttk.Combobox(header, state='readonly', width=28, font=('Tahoma', 9))
        self.profile.pack(side='right')
        ttk.Label(header, text='Profilo', style='Picker.TLabel').pack(side='right', padx=(0, 5))
        self.profile.bind('<<ComboboxSelected>>', lambda _: self.refresh())

        panes = ttk.Panedwindow(self, orient='horizontal')
        panes.grid(row=1, column=0, columnspan=2, sticky='nsew')
        job_pane = ttk.Frame(panes, style='Picker.TFrame', padding=(0, 0, 3, 0))
        batch_pane = ttk.Frame(panes, style='Picker.TFrame', padding=(3, 0, 0, 0))
        panes.add(job_pane, weight=0)
        panes.add(batch_pane, weight=1)
        self.jobs = self._table(job_pane, 'Lavorazioni', show='tree', style='Jobs.Picker.Treeview')
        self.jobs.column('#0', width=156, minwidth=0)
        self.jobs.bind('<<TreeviewSelect>>', self.show_job)
        self.jobs.bind('<Return>', lambda _: self.batches.focus_set())

        queue_fields = tuple(key for key, _, _ in QUEUE_COLUMNS)
        self.batches = self._table(batch_pane, 'Batches', columns=queue_fields,
                                   show='headings')
        for key, label, width in QUEUE_COLUMNS:
            self.batches.heading(key, text=label, anchor='w')
            self.batches.column(key, width=width, minwidth=width, stretch=key == 'name',
                                anchor='e' if key in ('priority', 'documents', 'records', 'images') else 'w')
        horizontal = ttk.Scrollbar(batch_pane, orient='horizontal', command=self.batches.xview)
        horizontal.grid(row=2, column=0, sticky='ew')
        self.batches.configure(xscrollcommand=horizontal.set)
        self.grid_rules = TableRules(self.batches, queue_fields)
        self.batches.bind('<<TreeviewSelect>>', lambda _: self.update_action())
        self.batches.bind('<Double-1>', self.open_clicked_row)
        self.batches.bind('<Return>', lambda _: self.open_selection())

        self.refresh_button = ttk.Button(self, text='Aggiorna (F5)', command=self.refresh, style='Picker.TButton')
        self.refresh_button.grid(row=2, column=0, sticky='ew', padx=(0, 7), pady=(5, 0))
        footer = ttk.Frame(self, style='Picker.TFrame')
        footer.grid(row=2, column=1, sticky='ew', pady=(5, 0))
        self.note = ttk.Label(self, style='Picker.TLabel', wraplength=650)
        self.note.grid(row=3, column=0, columnspan=2, sticky='ew', pady=(4, 0))
        self.next_button = ttk.Button(footer, text='Scelta automatica', command=self.open_next,
                                      state='disabled', style='Picker.TButton')
        self.next_button.pack(side='left', expand=True, anchor='e')
        self.open_button = ttk.Button(footer, text='Apri (INVIO)', command=self.open_selection,
                                      state='disabled', style='Picker.TButton', width=17)
        self.open_button.pack(side='left', padx=5)
        self.close_button = ttk.Button(footer, text='Annulla (ESC)', command=window.destroy, style='Picker.TButton')
        self.close_button.pack(side='left')
        self.refresh()
        self.jobs.focus_set()

    @staticmethod
    def _table(parent, label, *, style='Picker.Treeview', **options):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        ttk.Label(parent, text=label, style='Picker.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 2))
        table = ttk.Treeview(parent, selectmode='browse', style=style, **options)
        table.grid(row=1, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(parent, orient='vertical', command=table.yview)
        scroll.grid(row=1, column=1, sticky='ns')
        table.configure(yscrollcommand=scroll.set)
        return table

    def refresh(self):
        old_job = self.jobs.selection()
        old_profile = self.profile.get()
        self.jobs.delete(*self.jobs.get_children())
        self.jobs_by_row.clear()
        groups = defaultdict(list)
        try:
            profiles = LegacyWorkspace.review_profiles(self.review_login)
            self.profile_ids = {f"{profile['name']} ({profile['id']})": profile['id'] for profile in profiles}
            self.profile.configure(values=tuple(self.profile_ids))
            self.profile.set(old_profile if old_profile in self.profile_ids else next(iter(self.profile_ids), ''))
            if self.profile.get():
                for row in LegacyWorkspace.review_queue(self.profile_ids[self.profile.get()], self.review_login):
                    groups[(row['job'], row['process_name'])].append(row)
        except WorkflowError as error:
            self.show_job()
            self.note.configure(text=str(error), foreground='#94252f')
            return
        for job, process in groups:
            key = str((job, process))
            label = job if process == 'REA Validation' else f'{job} · {process}'
            self.jobs.insert('', 'end', iid=key, text=label)
            self.jobs_by_row[key] = groups[job, process]
        if old_job and old_job[0] in self.jobs_by_row:
            self.jobs.selection_set(old_job)
            self.jobs.focus(old_job[0])
        self.show_job()

    def sign_in(self):
        dialog = ReviewLoginDialog(self.winfo_toplevel(), {'id': 'picker'})
        if dialog.result is None:
            return
        username, password = dialog.result
        dialog.result = None
        login = {'username': username, 'password': password}
        try:
            if not LegacyWorkspace.review_profiles(login):
                raise WorkflowError('Sign-in failed or no active review profiles are available.')
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.review_login = login
        self.refresh()

    def show_job(self, event=None):
        job = self.jobs.selection()
        if event is not None and job == self.displayed_job:
            return
        self.displayed_job = job
        rows = self.jobs_by_row.get(job[0], []) if job else []
        self.batches.delete(*self.batches.get_children())
        self.batches_by_row = {row['id']: row for row in rows}
        for batch_id, row in self.batches_by_row.items():
            display = dict(row)
            display['inserted'] = (datetime.fromisoformat(row['inserted']).strftime('%d/%m/%Y %H:%M')
                                   if row['inserted'] else '')
            self.batches.insert('', 'end', iid=batch_id, values=[display[key] for key, _, _ in QUEUE_COLUMNS])
        self.grid_rules.schedule()
        if job:
            status = '1 batch disponibile' if len(rows) == 1 else f'{len(rows)} batch disponibili'
        else:
            status = 'Seleziona una lavorazione.' if self.jobs_by_row else 'Nessun batch disponibile.'
        self.note.configure(text=status, foreground='#36504a')
        self.update_action()

    def update_action(self):
        selected = self.batches.selection()
        row = self.batches_by_row.get(selected[0]) if selected else None
        self.open_button.configure(text='Riprendi (INVIO)' if row and row['interrupted'] else 'Apri (INVIO)',
                                   state='normal' if row else 'disabled')
        self.next_button.configure(state='normal' if self.batches_by_row else 'disabled')

    def open_clicked_row(self, event):
        if self.batches.identify_row(event.y) in self.batches.selection():
            self.open_selection()

    def open_selection(self):
        selected = self.batches.selection()
        if not selected:
            return
        self.open_row(self.batches_by_row[selected[0]])

    def open_next(self):
        if not self.jobs.selection():
            return
        self.refresh()
        if not self.batches_by_row:
            return
        # The original automatic path orders both eligible statuses by Priority and IDBatch ascending.
        row = min(self.batches_by_row.values(), key=lambda batch: (batch['priority'], batch['id']))
        self.open_row(row)

    def open_row(self, row):
        try:
            self.on_open(LegacyWorkspace.acquire_from_queue(row, self.profile_ids[self.profile.get()], self.review_login))
        except WorkflowError as error:
            self.refresh()
            self.note.configure(text=str(error), foreground='#94252f')
            return
        self.refresh()
