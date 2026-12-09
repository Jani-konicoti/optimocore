"""Read-only view of the statuses reported by the ZIP watcher."""

from tkinter import ttk

from datavalidation_app.store import WorkflowError


class ZipIntakePanel(ttk.Frame):
    def __init__(self, parent, monitor):
        super().__init__(parent, padding=18)
        self.monitor = monitor
        toolbar = ttk.Frame(self)
        toolbar.pack(fill='x', pady=(0, 10))
        ttk.Label(toolbar, text='ZIP intake', font=('Segoe UI', 18, 'bold')).pack(side='left')
        self.refresh_button = ttk.Button(toolbar, text='Refresh', command=self.refresh)
        self.refresh_button.pack(side='right')
        ttk.Label(self, text='Latest status reported by the isolated ZIP watcher.').pack(anchor='w', pady=(0, 8))

        grid = ttk.Frame(self)
        grid.pack(fill='both', expand=True)
        columns = (('name', 'Archive', 220), ('state', 'Status', 90), ('batch_id', 'Batch ID', 95),
                   ('detail', 'Error', 255), ('updated_utc', 'Updated (UTC)', 175))
        self.table = ttk.Treeview(grid, columns=[key for key, _, _ in columns], show='headings', selectmode='browse')
        vertical = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        horizontal = ttk.Scrollbar(grid, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        for key, heading, width in columns:
            self.table.heading(key, text=heading)
            self.table.column(key, width=width, minwidth=75)
        self.table.bind('<<TreeviewSelect>>', self.show_detail)
        self.detail = ttk.Label(self, wraplength=630)
        self.detail.pack(anchor='w', pady=(8, 0))
        self.feedback = ttk.Label(self)
        self.feedback.pack(anchor='w')

    def refresh(self):
        try:
            archives = self.monitor.zip_intake()
        except WorkflowError as error:
            self.feedback.configure(text=f'Refresh failed. {error}', foreground='#94252f')
            return
        self.table.delete(*self.table.get_children())
        self.detail.configure(text='')
        for archive in archives:
            self.table.insert('', 'end', values=tuple(archive[column] for column in self.table['columns']))
        self.feedback.configure(text='' if archives else 'No ZIP archives have been observed.', foreground='#36504a')

    def show_detail(self, _=None):
        selection = self.table.selection()
        self.detail.configure(text=self.table.set(selection[0], 'detail') if selection else '')
