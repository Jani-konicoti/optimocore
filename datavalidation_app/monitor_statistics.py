"""Read-only published statistics, with explicit scan-file/frame terminology."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from datavalidation_app.monitor_sessions import save_csv
from datavalidation_app.scan_pages import Image
from datavalidation_app.store import WorkflowError


STATISTICS_COLUMNS = (
    ('id', 'Batch ID', 95), ('name', 'Batch', 150), ('documents', 'Documents', 85),
    ('files', 'Scan files', 85), ('frames', 'TIFF frames', 90),
    ('fields_ok', 'Fields OK', 85), ('fields_pending', 'Fields pending', 105),
    ('fields_deleted', 'Fields deleted', 100),
    ('customer', 'Customer', 160), ('job', 'Job', 170),
    ('documents_pending', 'Pending documents', 135), ('documents_deleted', 'Deleted documents', 135),
    ('signature_files', '.tiff files', 90), ('users', 'Correction users', 160),
    ('field_types', 'Field types', 95), ('fields', 'Field values', 100),
    ('fields_forced', 'Fields forced', 105),
)
LOCAL_ROOT = Path(__file__).resolve().parents[1] / '.local'
STATISTICS_PROTECTED_FOLDERS = tuple(
    LOCAL_ROOT / name for name in ('documents', 'legacy-validation', 'legacy-pdf')
)


def complete_statistics(entries):
    if Image is None:
        raise WorkflowError('Statistics require Pillow to count TIFF frames.')
    result = []
    for entry in entries:
        counts = {}
        pages = set()
        for document in entry['snapshot']['documents']:
            for path in document['images']:
                if path in counts:
                    continue
                try:
                    candidate = Path(path)
                    if candidate.is_symlink() or candidate.is_junction():
                        raise ValueError('Linked scan')
                    with Image.open(candidate) as scan:
                        if scan.format != 'TIFF':
                            raise ValueError('Not TIFF')
                        counts[path] = scan.n_frames
                except (OSError, ValueError, EOFError) as error:
                    raise WorkflowError(f'Cannot count a published TIFF in batch {entry["id"]}. Check its scans.') from error
            if document.get('pages'):
                for page in document['pages']:
                    path, frame = page['image'], page['frame']
                    if type(frame) is not int or frame < 0 or frame >= counts.get(path, 0):
                        raise WorkflowError('The published page grouping references an unavailable TIFF frame.')
                    pages.add((path, frame))
            else:
                pages.update((path, frame) for path in document['images'] for frame in range(counts[path]))
        row = {key: value for key, value in entry.items() if key != 'snapshot'}
        row.update(files=len({path for path, _ in pages}), frames=len(pages))
        result.append(row)
    return result


class StatisticsWindow(tk.Toplevel):
    def __init__(self, parent, entries):
        super().__init__(parent)
        self.title('Statistiche — sola lettura')
        self.geometry('860x400')
        self.minsize(540, 260)
        self.transient(parent.winfo_toplevel())
        body = ttk.Frame(self, padding=12)
        body.pack(fill='both', expand=True)
        noun = 'batch' if len(entries) == 1 else 'batches'
        ttk.Label(body, text=f'{len(entries)} {noun} selected · Published data · Read-only',
                  font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.caption = ttk.Label(body, wraplength=800, text=(
            'Includes deleted documents and saved field values, including shared fields. '
            'Unpublished edits are excluded. SQL counts and cache files are unchanged.'))
        self.caption.pack(fill='x', pady=(4, 10))
        area = ttk.Frame(body)
        area.pack(fill='both', expand=True)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(area, columns=[key for key, _, _ in STATISTICS_COLUMNS], show='headings')
        for key, label, width in STATISTICS_COLUMNS:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=65, stretch=False)
        vertical = ttk.Scrollbar(area, orient='vertical', command=self.table.yview)
        horizontal = ttk.Scrollbar(area, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.table.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        self.snapshot_rows = tuple(tuple(row[key] for key, _, _ in STATISTICS_COLUMNS) for row in entries)
        for row in self.snapshot_rows:
            self.table.insert('', 'end', iid=str(row[0]), values=row)
        actions = ttk.Frame(body)
        actions.pack(fill='x', pady=(10, 0))
        self.close_button = ttk.Button(actions, text='Close', command=self.destroy)
        self.close_button.pack(side='right')
        self.export_button = ttk.Button(
            actions, text='Esporta CSV…', command=self.export_csv,
            state='normal' if self.snapshot_rows else 'disabled',
        )
        self.export_button.pack(side='right', padx=(0, 6))
        self.export_feedback = ttk.Label(actions, wraplength=320)
        self.export_feedback.pack(side='left', fill='x', expand=True)
        self.bind('<Escape>', lambda _: self.destroy())
        self.bind('<Configure>', lambda event: self.caption.configure(wraplength=max(300, event.width - 32))
                  if event.widget == self else None)
        self.update_idletasks()
        owner = parent.winfo_toplevel()
        x = owner.winfo_rootx() + (owner.winfo_width() - self.winfo_width()) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - self.winfo_height()) // 2
        x = max(0, min(x, self.winfo_screenwidth() - self.winfo_width()))
        y = max(0, min(y, self.winfo_screenheight() - self.winfo_height() - 40))
        self.geometry(f'+{x}+{y}')
        self.table.focus_set()

    def export_csv(self):
        if not self.snapshot_rows:
            return
        try:
            written = save_csv(
                self, 'monitor-published-statistics.csv',
                [label for _, label, _ in STATISTICS_COLUMNS], self.snapshot_rows,
                protected_folders=STATISTICS_PROTECTED_FOLDERS,
            )
        except WorkflowError as error:
            self.export_feedback.configure(text=str(error), foreground='#94252f')
        else:
            if written:
                self.export_feedback.configure(text=f'Batches exported: {len(self.snapshot_rows)}',
                                               foreground='#36504a')
