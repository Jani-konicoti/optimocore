"""Read-only display of the selected isolated batch's job definition."""

from tkinter import ttk


TRANSITIONS = (
    ('Start', 'Start', 'start'),
    ('Alternate start', 'Start0', 'alternate_start'),
    ('Running', 'Exe', 'running'),
    ('Interrupted', 'EndInt', 'interrupted'),
    ('Completed with errors', 'EndErr', 'completed_with_errors'),
    ('Completed successfully', 'EndCor', 'completed'),
    ('Unexpected exit', 'EndFai', 'unexpected_exit'),
    ('Forced exit', 'EndFor', 'forced_exit'),
)


def yes_no(value):
    return 'Yes' if value else 'No'


class JobInspector(ttk.Frame):
    def __init__(self, parent, definition):
        super().__init__(parent, padding=18)
        job = definition['job']
        ttk.Label(self, text=job['name'], font=('Segoe UI', 18, 'bold')).pack(anchor='w')
        ttk.Label(self, text=f"Job {job['id']} · Batch {definition['batch_id']} · Active: {yes_no(job['active'])}").pack(anchor='w')
        if job['description']:
            ttk.Label(self, text=job['description'], wraplength=610).pack(anchor='w', pady=(4, 0))
        ttk.Label(self, text='Configured definitions from SQL. Open Explore batch for saved values.').pack(anchor='w', pady=(6, 12))
        ttk.Button(self, text='Close', command=parent.destroy).pack(side='bottom', anchor='e', pady=(10, 0))
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill='both', expand=True)

        fields = definition['fields']
        field_tab = self.add_tab('Field definitions')
        if not fields:
            ttk.Label(field_tab, text='This job has no configured fields.').pack(anchor='w')
        self.fields = self.table(field_tab, ('Field', 'Type', 'Scope', 'Required'), height=6)
        self.field_details = self.table(field_tab, ('Setting', 'Configured value'), height=10)
        for index, field in enumerate(fields):
            scope = ', '.join(label for key, label in (('document_field', 'Document'), ('batch_field', 'Batch'))
                              if field[key])
            self.fields.insert('', 'end', iid=str(index),
                               values=(field['label'] or field['name'], field['field_type'],
                                       scope or 'Unspecified', yes_no(field['required'])))
        self.bind_details(self.fields, fields, self.show_field)

        processes = definition['processes']
        process_tab = self.add_tab('Processes and transitions')
        if not processes:
            ttk.Label(process_tab, text='This job has no configured processes.').pack(anchor='w')
        self.processes = self.table(process_tab, ('Process', 'Type', 'ID'), height=4)
        self.transitions = self.table(process_tab, ('Transition', 'SQL column', 'Configured status'), height=8)
        self.process_context = ttk.Label(process_tab, wraplength=610)
        self.process_context.pack(anchor='w', pady=(4, 0))
        for index, process in enumerate(processes):
            self.processes.insert('', 'end', iid=str(index),
                                  values=(process['name'], process['process_type'], process['id']))
        self.bind_details(self.processes, processes, self.show_process)

        statuses = definition['statuses']
        status_tab = self.add_tab('Status definitions')
        if not statuses:
            ttk.Label(status_tab, text='This job has no rows in the Status table.').pack(anchor='w')
        self.statuses = self.table(status_tab, ('Status', 'MinPower', 'Color code'), height=8)
        for status in statuses:
            self.statuses.insert('', 'end', values=(status['name'], status['min_power'], status['color']))

    def add_tab(self, label):
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text=label)
        return tab

    @staticmethod
    def table(parent, headings, *, height):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True, pady=(0, 6))
        columns = tuple(range(len(headings)))
        table = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse', height=height)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        for index, heading in enumerate(headings):
            table.heading(index, text=heading)
            width = 285 if heading in ('Field', 'Process', 'Configured value', 'Configured status') else 125
            table.column(index, width=width, minwidth=80)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=table.xview)
        table.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        scroll.pack(side='right', fill='y')
        table.pack(fill='both', expand=True)
        return table

    @staticmethod
    def bind_details(table, rows, display):
        def selected(_=None):
            selection = table.selection()
            if selection:
                display(rows[int(selection[0])])

        table.bind('<<TreeviewSelect>>', selected)
        if rows:
            table.selection_set('0')
            selected()

    def show_field(self, field):
        self.field_details.delete(*self.field_details.get_children())
        settings = [
            ('Name', field['name']), ('Field ID', field['id']), ('Document type ID', field['document_type']),
            ('Serial', field['serial']), ('Description', field['description']), ('Enabled', yes_no(field['enabled'])),
            ('Visible', yes_no(field['visible'])), ('Format or pattern', field['picture']),
            ('Maximum length', field['max_length']), ('List definition', field['list']),
            ('Default value', field['default_value']), ('Default status', field['default_status']),
            ('Configured rule or source', yes_no(field['has_rule'])),
        ]
        if field['field_type'] == 'N':
            settings.extend([('Fixed length', field.get('fixed_length')),
                             ('Decimal places', field.get('decimals')),
                             ('Decimal separator', field.get('decimal_separator')),
                             ('Manual source (M)', yes_no(field.get('manual_number'))),
                             ('Preprocessing configured', yes_no(field.get('has_numeric_preprocessor')))])
        for label, value in settings:
            self.field_details.insert('', 'end', values=(label, value))

    def show_process(self, process):
        self.transitions.delete(*self.transitions.get_children())
        for label, column, key in TRANSITIONS:
            self.transitions.insert('', 'end', values=(label, column, process[key] or 'Unconfigured'))
        description = f"{process['description']} · " if process['description'] else ''
        self.process_context.configure(text=f"{description}Parameters configured: {yes_no(process['has_parameters'])}")
