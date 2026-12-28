"""Read-only Monitor searches with CSV export."""

import csv
from contextlib import suppress
from datetime import date
from pathlib import Path
from tkinter import filedialog, ttk

from datavalidation_app.store import WorkflowError


SESSION_COLUMNS = (
    ('process', 'Process', 160), ('actor', 'User', 125),
    ('started', 'Start (SQL time)', 165), ('ended', 'End (SQL time)', 165),
    ('line', 'Site / line', 115), ('seconds', 'Seconds', 70),
)
STORICI_COLUMNS = (
    ('batch_id', 'Batch ID', 140), ('activity', 'Activity', 160), ('actor', 'User', 145),
    ('timestamp', 'Recorded at (SQL time)', 180), ('status', 'Status', 115),
)
DATE_FIELDS = (('date_from', 'From (YYYY-MM-DD)'), ('date_to', 'Through (YYYY-MM-DD)'))


def csv_cell(value):
    value = '' if value is None else str(value)
    # Quoting CSV syntax alone does not stop spreadsheet formula interpretation.
    return "'" + value if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(
        ('=', '+', '-', '@')) else value


def save_csv(parent, initialfile, headers, rows, *, protected_folders=()):
    filename = filedialog.asksaveasfilename(parent=parent, title='Save CSV', defaultextension='.csv',
                                            initialfile=initialfile, filetypes=[('CSV files', '*.csv')])
    if not filename:
        return False
    destination = Path(filename)
    if destination.suffix.lower() != '.csv':
        raise WorkflowError('Choose a filename ending in .csv.')
    created = False
    try:
        local = Path(__file__).resolve().parents[1] / '.local'
        resolved = destination.resolve()
        if any(resolved.is_relative_to(folder.resolve())
               for folder in (local / 'input', local / 'documents/1001', *protected_folders)):
            raise WorkflowError('Choose an export folder outside the protected fixture inputs.')
        with destination.open('x', encoding='utf-8-sig', newline='') as stream:
            created = True
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows([csv_cell(value) for value in row] for row in rows)
    except FileExistsError as error:
        raise WorkflowError('That CSV already exists. Choose a new filename.') from error
    except (OSError, UnicodeError) as error:
        if created:
            with suppress(OSError):
                destination.unlink()
        raise WorkflowError('Could not write the CSV. Choose a writable folder and retry.') from error
    return True


class AuditSearchPanel(ttk.Frame):
    def __init__(self, parent, search_rows, columns, fields, name, *, initial_date='', source=None):
        super().__init__(parent, padding=16)
        self.search_rows = search_rows
        self.columns = columns
        self.name = name
        self.rows = []
        if source:
            ttk.Label(self, text=source).pack(anchor='w', pady=(0, 8))
        filters = ttk.Frame(self)
        filters.pack(fill='x', pady=(0, 12))
        self.filters = {}
        for index, (key, label) in enumerate(fields):
            row, column = divmod(index, 2)
            column *= 2
            ttk.Label(filters, text=label).grid(row=row, column=column, sticky='w', padx=(0, 8), pady=3)
            entry = ttk.Entry(filters, width=17)
            entry.grid(row=row, column=column + 1, sticky='ew', padx=(0, 14), pady=3)
            filters.columnconfigure(column + 1, weight=1)
            entry.bind('<Return>', lambda _: self.search())
            self.filters[key] = entry
        self.filters['date_from'].insert(0, initial_date)
        self.filters['date_to'].insert(0, initial_date)
        self.search_button = ttk.Button(filters, text='Search', command=self.search)
        self.search_button.grid(row=0, column=4, sticky='ew')
        self.export_button = ttk.Button(filters, text='Export results as CSV', command=self.export_csv, state='disabled')
        self.export_button.grid(row=1, column=4, sticky='ew')

        grid = ttk.Frame(self)
        grid.pack(fill='both', expand=True)
        self.table = ttk.Treeview(grid, columns=[key for key, _, _ in columns], show='headings', selectmode='extended')
        for key, label, width in columns:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=width)
        horizontal = ttk.Scrollbar(grid, orient='horizontal', command=self.table.xview)
        vertical = ttk.Scrollbar(grid, orient='vertical', command=self.table.yview)
        self.table.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        horizontal.pack(side='bottom', fill='x')
        vertical.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', lambda _: self.update_export())
        self.note = ttk.Label(self, text=('Search all dates or enter a date range.' if source else
                                         'Choose a date range and search the session log.'))
        self.note.pack(anchor='w', pady=(8, 0))

    def update_export(self):
        label = 'Export selected as CSV' if self.table.selection() else 'Export results as CSV'
        self.export_button.configure(text=label, state='normal' if self.rows else 'disabled')

    def search(self):
        self.table.delete(*self.table.get_children())
        self.rows = []
        self.update_export()
        try:
            self.rows = self.search_rows(**{key: field.get().strip() for key, field in self.filters.items()})
        except WorkflowError as error:
            self.note.configure(text=str(error))
            return
        for index, row in enumerate(self.rows):
            self.table.insert('', 'end', iid=str(index), values=[row[key] for key, _, _ in self.columns])
        count = len(self.rows)
        self.note.configure(text=f'{self.name.capitalize()} found: {count}' if count else
                            f'No {self.name} match these filters.')
        self.update_export()

    def export_csv(self):
        if not self.rows:
            return
        selected = self.table.selection()
        rows = [self.rows[int(item)] for item in selected] if selected else self.rows
        try:
            headers = [label for _, label, _ in self.columns]
            records = ([row[key] for key, _, _ in self.columns] for row in rows)
            if save_csv(self, f'monitor-{self.name.replace(" ", "-")}.csv', headers, records):
                self.note.configure(text=f'{self.name.capitalize()} exported: {len(rows)}')
        except WorkflowError as error:
            self.note.configure(text=str(error))


class SessionsPanel(AuditSearchPanel):
    def __init__(self, parent, monitor):
        super().__init__(parent, monitor.sessions, SESSION_COLUMNS,
                         (*DATE_FIELDS, ('username', 'User (optional)'), ('line', 'Site / line (optional)')),
                         'sessions', initial_date=date.today().isoformat())


class StoriciPanel(AuditSearchPanel):
    def __init__(self, parent, monitor):
        super().__init__(parent, monitor.storici, STORICI_COLUMNS, (*DATE_FIELDS, ('username', 'User (optional)')),
                         'archive entries', source='Source: REA Batch Priority Audit')
