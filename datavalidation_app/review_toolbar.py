"""A wrapping band of existing review actions, without changing their behavior."""

from tkinter import ttk


class ReviewToolbar(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.groups = []
        self.layout_key = None
        self.bind('<Configure>', self.arrange)

    def group(self):
        group = ttk.Frame(self, padding=(0, 0, 8, 0))
        self.groups.append(group)
        self.layout_key = None
        return group

    def arrange(self, _event=None):
        sizes = tuple((group.winfo_reqwidth(), group.winfo_reqheight()) for group in self.groups)
        key = self.winfo_width(), sizes
        if key == self.layout_key:
            return
        self.layout_key = key
        y, used, row_height = 0, 0, 0
        for group, (width, height) in zip(self.groups, sizes):
            if used and used + width > self.winfo_width():
                y, used, row_height = y + row_height + 2, 0, 0
            group.place(x=used, y=y, width=width, height=height)
            used += width
            row_height = max(row_height, height)
        self.configure(height=y + row_height + 2)
