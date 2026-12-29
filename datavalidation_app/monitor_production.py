"""Read-only fixture batch detail for Monitor's Produzione tab."""

from tkinter import ttk

from datavalidation_app.store import WorkflowError


class ProductionPanel(ttk.Frame):
    columns = (
        ('id', 'ID batch', 88), ('name', 'Batch', 145), ('client', 'Cliente', 114),
        ('job', 'Lavorazione', 125), ('line', 'Linea', 85), ('box', 'Scatola', 75),
        ('status', 'Stato', 100), ('documents', 'Documenti', 76),
        ('files', 'Files', 55), ('images', 'Immagini', 70),
    )
    filter_fields = (
        ('client', 'Cliente'), ('job', 'Lavorazione'), ('line', 'Linea'), ('status', 'Stato'),
        ('date_from', 'Attività dal (AAAA-MM-GG)'), ('date_to', 'Al (AAAA-MM-GG)'),
    )

    def __init__(self, parent, load_rows):
        super().__init__(parent, padding=6)
        self.load_rows = load_rows
        filters = ttk.Frame(self)
        filters.pack(fill='x', pady=(0, 5))
        self.filters = {}
        for index, (key, label) in enumerate(self.filter_fields):
            row, column = divmod(index, 3)
            column *= 2
            ttk.Label(filters, text=label).grid(row=row, column=column, sticky='w', padx=(0, 4), pady=2)
            entry = ttk.Entry(filters, width=14)
            entry.grid(row=row, column=column + 1, sticky='ew', padx=(0, 8), pady=2)
            filters.columnconfigure(column + 1, weight=1)
            entry.bind('<Return>', lambda _: self.refresh())
            self.filters[key] = entry
        ttk.Button(filters, text='Estrai', command=self.refresh).grid(row=0, column=6, rowspan=2, padx=4)
        ttk.Label(self, text='Dettaglio batch').pack(anchor='w', pady=(0, 3))

        grid = ttk.Frame(self)
        grid.pack(fill='both', expand=True)
        self.table = ttk.Treeview(grid, columns=[key for key, _, _ in self.columns], show='headings')
        for key, label, width in self.columns:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=55, anchor='e' if key in ('documents','files','images') else 'w')
        horizontal = ttk.Scrollbar(grid, orient='horizontal', command=self.table.xview)
        vertical = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        self.table.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<F5>', lambda _: self.refresh())
        self.note = ttk.Label(self)
        self.note.pack(anchor='w', pady=(5, 0))

    def refresh(self):
        self.table.delete(*self.table.get_children())
        try:
            rows = self.load_rows(**{key: control.get().strip() for key, control in self.filters.items()})
        except WorkflowError as error:
            self.note.configure(text=str(error), foreground='#94252f')
            return
        for row in rows:
            self.table.insert('', 'end', iid=str(row['id']), values=[row[key] for key, _, _ in self.columns])
        docs, files, images = (sum(row[key] for row in rows) for key in ('documents', 'files', 'images'))
        self.note.configure(text=f'Batch {len(rows)} · Documenti {docs} · Files {files} · Immagini {images}',
                            foreground='')
