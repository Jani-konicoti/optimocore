"""Draw the classic grid on a Tk table while keeping its native row controls."""

import tkinter as tk


class TableRules:
    def __init__(self, table, columns, context_menu=None):
        self.table = table
        self.columns = columns
        self.context_menu = context_menu
        self.widgets = []
        self.geometry = []
        self.pending = None
        for axis in ('xscrollcommand', 'yscrollcommand'):
            callback = table.cget(axis)
            table.configure(**{axis: lambda *fractions, update=callback: self.on_scroll(update, *fractions)})
        table.bind('<Configure>', self.schedule, add='+')
        table.bind('<Expose>', self.schedule, add='+')
        table.bind('<Destroy>', self.cancel, add='+')

    def on_scroll(self, callback, *fractions):
        if callback:
            self.table.tk.call(callback, *fractions)
        self.schedule()

    def schedule(self, event=None):
        if self.pending is None:
            self.pending = self.table.after_idle(self.draw)

    def cancel(self, event):
        if self.pending is not None:
            self.table.after_cancel(self.pending)
            self.pending = None

    def draw(self):
        self.pending = None
        table = self.table
        width, height = table.winfo_width(), table.winfo_height()
        left, top = table.winfo_x(), table.winfo_y()
        rows = dict.fromkeys(table.identify_row(y) for y in range(height))
        geometry = []
        for item in filter(None, rows):
            for column in self.columns:
                box = table.bbox(item, column)
                if not box:
                    continue
                x, y, cell_width, cell_height = box
                right, bottom = x + cell_width, y + cell_height
                start, end = max(x, 0), min(right, width)
                if start < end and 0 < bottom <= height:
                    geometry.append((left + start, top + bottom - 1, end - start, 1))
                if y < height and 0 < right <= width:
                    geometry.append((left + right - 1, top + y, 1, min(cell_height, height - y)))
        if geometry == self.geometry:
            return
        self.geometry = geometry
        for rule in self.widgets:
            rule.destroy()
        self.widgets.clear()
        for x, y, width, height in geometry:
            rule = tk.Frame(table.master, background='#b7b7b7', takefocus=0, borderwidth=0, highlightthickness=0)
            rule.place(x=x, y=y, width=width, height=height)
            rule.bind('<Button-1>', self.forward_click)
            rule.bind('<ButtonRelease-1>', self.forward_click)
            rule.bind('<MouseWheel>', self.forward_scroll)
            if self.context_menu:
                rule.bind('<Button-3>', self.context_menu)
            self.widgets.append(rule)

    def forward_click(self, event):
        x = event.x_root - self.table.winfo_rootx()
        y = event.y_root - self.table.winfo_rooty()
        sequence = '<ButtonRelease-1>' if event.type == tk.EventType.ButtonRelease else '<Button-1>'
        self.table.event_generate(sequence, x=x, y=y, state=event.state)

    def forward_scroll(self, event):
        self.table.event_generate('<MouseWheel>', delta=event.delta, state=event.state)
