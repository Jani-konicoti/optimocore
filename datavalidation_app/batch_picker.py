"""Manual DataValidation job and batch selection for the local SQL/Jet fixture."""

from collections import defaultdict
from tkinter import ttk

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.monitor import ReviewLoginDialog
from datavalidation_app.store import WorkflowError


QUEUE_COLUMNS = (
    ('id', 'Batch ID', 82), ('name', 'Batch', 145), ('sql_status', 'Status', 145), ('priority', 'Priority', 58),
    ('documents', 'Docs', 52), ('records', 'Records', 62), ('images', 'Images', 60),
    ('reviewer', 'Last reviewer', 110), ('assignee', 'Assigned to', 105), ('inserted', 'Added (SQL time)', 126),
)


class BatchPicker(ttk.Frame):
    def __init__(self, window, on_open):
        super().__init__(window, padding=(22, 18))
        self.on_open = on_open
        self.jobs_by_row = {}
        self.batches_by_row = {}
        self.displayed_job = ()
        self.profile_ids = {}
        self.review_login = None
        window.title('Optimo · Choose a review batch')
        window.geometry('1160x560')
        window.minsize(880, 410)
        window.bind('<F5>', lambda _: self.refresh())
        window.bind('<Escape>', lambda _: window.destroy())
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky='ew', pady=(0, 14))
        ttk.Label(header, text='Choose a review batch', font=('Segoe UI', 20, 'bold')).pack(side='left')
        self.sign_in_button = ttk.Button(header, text='Switch reviewer…', command=self.sign_in)
        self.sign_in_button.pack(side='right', padx=(8, 0))
        self.profile = ttk.Combobox(header, state='readonly', width=26)
        self.profile.pack(side='right')
        ttk.Label(header, text='Review profile').pack(side='right', padx=(0, 8))
        self.profile.bind('<<ComboboxSelected>>', lambda _: self.refresh())

        panes = ttk.Panedwindow(self, orient='horizontal')
        panes.grid(row=1, column=0, sticky='nsew')
        job_pane = ttk.Frame(panes, width=240, padding=(0, 0, 12, 0))
        batch_pane = ttk.Frame(panes, padding=(12, 0, 0, 0))
        panes.add(job_pane, weight=0)
        panes.add(batch_pane, weight=1)
        self.jobs = self._table(job_pane, 'Jobs', show='tree')
        self.jobs.column('#0', width=235, minwidth=165)
        self.jobs.bind('<<TreeviewSelect>>', self.show_job)
        self.jobs.bind('<Return>', lambda _: self.batches.focus_set())

        self.batches = self._table(batch_pane, 'Eligible batches', columns=[key for key, _, _ in QUEUE_COLUMNS],
                                   show='headings')
        for key, label, width in QUEUE_COLUMNS:
            self.batches.heading(key, text=label)
            self.batches.column(key, width=width, minwidth=width, stretch=key == 'name',
                                anchor='e' if key in ('priority', 'documents', 'records', 'images') else 'w')
        horizontal = ttk.Scrollbar(batch_pane, orient='horizontal', command=self.batches.xview)
        horizontal.grid(row=2, column=0, sticky='ew')
        self.batches.configure(xscrollcommand=horizontal.set)
        self.batches.bind('<<TreeviewSelect>>', lambda _: self.update_action())
        self.batches.bind('<Double-1>', self.open_clicked_row)
        self.batches.bind('<Return>', lambda _: self.open_selection())

        footer = ttk.Frame(self)
        footer.grid(row=2, column=0, sticky='ew', pady=(14, 0))
        ttk.Button(footer, text='Refresh', command=self.refresh).pack(side='left')
        self.note = ttk.Label(footer, wraplength=440)
        self.note.pack(side='left', padx=12)
        self.open_button = ttk.Button(footer, text='Open batch', command=self.open_selection, state='disabled')
        self.open_button.pack(side='right')
        self.next_button = ttk.Button(footer, text='Choose next batch', command=self.open_next, state='disabled')
        self.next_button.pack(side='right', padx=(0, 8))
        ttk.Button(footer, text='Close', command=window.destroy).pack(side='right', padx=(0, 8))
        self.refresh()
        self.jobs.focus_set()

    @staticmethod
    def _table(parent, label, **options):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        ttk.Label(parent, text=label, font=('Segoe UI', 12, 'bold')).grid(row=0, column=0, sticky='w', pady=(0, 6))
        table = ttk.Treeview(parent, selectmode='browse', **options)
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
            self.batches.insert('', 'end', iid=batch_id, values=[row[key] for key, _, _ in QUEUE_COLUMNS])
        if job:
            status = '1 eligible batch' if len(rows) == 1 else f'{len(rows)} eligible batches'
        else:
            status = 'Select a job to see its batches.' if self.jobs_by_row else 'No batches are available for review.'
        self.note.configure(text=status, foreground='#36504a')
        self.update_action()

    def update_action(self):
        selected = self.batches.selection()
        row = self.batches_by_row.get(selected[0]) if selected else None
        self.open_button.configure(text='Resume batch' if row and row['interrupted'] else 'Open batch',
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
