"""A wrapping band of existing review actions, without changing their behavior."""

import tkinter as tk
from tkinter import ttk

from datavalidation_app.classic_review import CHROME, ICON_DIRECTORY

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk
except ImportError:
    Image = ImageDraw = ImageOps = ImageTk = None


# Original Optimo line icons, drawn on a 20 × 20 grid.
TOOL_ICONS = {
    "first-document": (((6, 4), (6, 16)), ((14, 4), (8, 10), (14, 16))),
    "previous-document": (((13, 4), (7, 10), (13, 16)),),
    "next-document": (((7, 4), (13, 10), (7, 16)),),
    "last-document": (((6, 4), (12, 10), (6, 16)), ((14, 4), (14, 16))),
    "first-needing-correction": (
        ((5, 17), (5, 3), (12, 3), (16, 7), (16, 17), (5, 17)),
        ((12, 3), (12, 7), (16, 7)), ((10, 8), (10, 11)), ((10, 13), (10, 14)),
    ),
    "last-edited": (
        ((4, 16), (4, 3), (13, 3), (13, 6)), ((4, 16), (9, 16)),
        ((8, 13), (15, 6), (17, 8), (10, 15), (8, 15), (8, 13)),
    ),
    "previous-scan": (((12, 4), (6, 10), (12, 16), (12, 4)),),
    "next-scan": (((8, 4), (14, 10), (8, 16), (8, 4)),),
    "previous-page": (
        ((5, 17), (5, 3), (12, 3), (16, 7), (16, 17), (5, 17)),
        ((12, 3), (12, 7), (16, 7)), ((8, 12), (10, 10), (13, 12)), ((10, 10), (10, 15)),
    ),
    "next-page": (
        ((5, 17), (5, 3), (12, 3), (16, 7), (16, 17), (5, 17)),
        ((12, 3), (12, 7), (16, 7)), ((8, 13), (10, 15), (13, 13)), ((10, 10), (10, 15)),
    ),
    "first-frame": (
        ((3, 4), (17, 4), (17, 16), (3, 16), (3, 4)),
        ((3, 7), (17, 7)), ((3, 13), (17, 13)), ((8, 7), (8, 13)), ((14, 8), (11, 10), (14, 12)),
    ),
    "last-frame": (
        ((3, 4), (17, 4), (17, 16), (3, 16), (3, 4)),
        ((3, 7), (17, 7)), ((3, 13), (17, 13)), ((12, 7), (12, 13)), ((6, 8), (9, 10), (6, 12)),
    ),
    "fit-width": (
        ((3, 4), (3, 16)), ((17, 4), (17, 16)), ((4, 10), (16, 10)),
        ((7, 7), (4, 10), (7, 13)), ((13, 7), (16, 10), (13, 13)),
    ),
    "fit-height": (
        ((4, 3), (16, 3)), ((4, 17), (16, 17)), ((10, 4), (10, 16)),
        ((7, 7), (10, 4), (13, 7)), ((7, 13), (10, 16), (13, 13)),
    ),
    "zoom-in": (
        ((7, 3), (11, 3), (14, 6), (14, 10), (11, 13), (7, 13), (4, 10), (4, 6), (7, 3)),
        ((12, 12), (17, 17)), ((6, 8), (12, 8)), ((9, 5), (9, 11)),
    ),
    "zoom-out": (
        ((7, 3), (11, 3), (14, 6), (14, 10), (11, 13), (7, 13), (4, 10), (4, 6), (7, 3)),
        ((12, 12), (17, 17)), ((6, 8), (12, 8)),
    ),
    "rotate": (
        ((5, 10), (6, 10)), ((9, 10), (10, 10)), ((13, 10), (14, 10)),
    ),
    "rotate-left": (
        ((4, 8), (6, 5), (10, 4), (14, 5), (16, 8), (16, 12), (13, 15), (9, 16), (6, 15)),
        ((4, 3), (4, 8), (9, 8)),
    ),
    "rotate-right": (
        ((16, 8), (14, 5), (10, 4), (6, 5), (4, 8), (4, 12), (7, 15), (11, 16), (14, 15)),
        ((16, 3), (16, 8), (11, 8)),
    ),
    "rotate-half": (
        ((4, 10), (5, 6), (9, 4), (13, 5), (16, 8)), ((16, 3), (16, 8), (11, 8)),
        ((16, 10), (15, 14), (11, 16), (7, 15), (4, 12)), ((4, 17), (4, 12), (9, 12)),
    ),
    "ruler": (
        ((3, 6), (17, 6), (17, 14), (3, 14), (3, 6)),
        ((6, 6), (6, 10)), ((9, 6), (9, 9)), ((12, 6), (12, 10)), ((15, 6), (15, 9)),
    ),
    "split": (((6, 3), (6, 17)), ((14, 3), (14, 17)), ((4, 10), (16, 10))),
    "merge": (((4, 5), (10, 10), (16, 10)), ((4, 15), (10, 10))),
    "delete": (((4, 4), (16, 16)), ((16, 4), (4, 16))),
    "organize": (((4, 3), (4, 17)), ((4, 4), (15, 4)), ((4, 10), (13, 10)), ((4, 16), (15, 16))),
    "highlight": (((3, 6), (17, 6), (17, 14), (3, 14), (3, 6)),),
    "erase-highlight": (((3, 13), (10, 5), (16, 10), (10, 16), (6, 16), (3, 13)), ((7, 9), (13, 14))),
    "note": (((4, 3), (16, 3), (16, 13), (12, 17), (4, 17), (4, 3)), ((12, 17), (12, 13), (16, 13))),
}


class ReviewToolbar(ttk.Frame):
    def __init__(self, parent, *, classic=False):
        super().__init__(parent, style='ClassicToolbar.TFrame' if classic else 'TFrame')
        self.classic = classic
        self.groups = []
        self.group_order = {}
        self.layout_key = None
        self.icons = {}
        self.tooltip_timer = None
        self.tooltip = None
        self.tooltip_target = None
        style = ttk.Style(self)
        style.configure('ReviewIcon.TButton', padding=(4, 0))
        style.configure('ReviewIcon.TMenubutton', padding=(3, 0))
        style.configure('ReviewIcon.TCheckbutton', padding=(2, 0))
        if classic:
            style.configure('ClassicToolbar.TFrame', background=CHROME)
            style.configure('ClassicIcon.Toolbutton', padding=(2, 1), background=CHROME,
                            font=('Tahoma', 9))
            style.configure('ClassicIcon.TMenubutton', padding=(2, 0))
            style.configure('ClassicIcon.TCheckbutton', padding=(1, 0), background=CHROME)
        self.bind('<Configure>', self.arrange)
        self.bind('<Unmap>', lambda _: self.hide_tooltip())

    def label_tool(self, control, name, *, icon=None, caption=False):
        if icon and Image is not None:
            if icon not in self.icons:
                self.icons[icon] = self.load_icon(icon)
            enabled, disabled = self.icons[icon]
            style = f'ReviewIcon.{control.winfo_class()}'
            if self.classic:
                style = ('ClassicIcon.Toolbutton' if isinstance(control, ttk.Button)
                         else f'ClassicIcon.{control.winfo_class()}')
            control.configure(image=(enabled, 'disabled', disabled),
                              compound='left' if caption else 'image', style=style)
            if isinstance(control, ttk.Button):
                control.configure(width=0)
        for sequence in ('<Enter>', '<FocusIn>'):
            control.bind(sequence, lambda _, widget=control: self.schedule_tooltip(widget, name), add='+')
        for sequence in ('<Leave>', '<FocusOut>', '<ButtonPress>', '<Escape>', '<Unmap>'):
            control.bind(sequence, lambda _, widget=control: self.hide_tooltip(widget), add='+')

    def load_icon(self, icon):
        if self.classic and icon not in ("zoom-in", "zoom-out", "delete"):
            try:
                with Image.open(ICON_DIRECTORY / f'{icon}.png') as source:
                    color = source.convert('RGBA').resize((24, 24), Image.Resampling.LANCZOS)
                gray = ImageOps.colorize(ImageOps.grayscale(color), '#9d9d9d', '#dddddd').convert('RGBA')
                gray.putalpha(color.getchannel('A'))
                return [ImageTk.PhotoImage(picture, master=self) for picture in (color, gray)]
            except OSError:
                pass
        colors = ('#ce3d37' if icon == "delete" else '#3273aa', '#a0a0a0') if self.classic else ('#24566d', '#8796a2')
        size = 24 if self.classic else 16
        images = []
        for color in colors:
            picture = Image.new('RGBA', (20, 20))
            draw = ImageDraw.Draw(picture)
            for stroke in TOOL_ICONS[icon]:
                draw.line(stroke, fill=color, width=2, joint='curve')
            images.append(ImageTk.PhotoImage(picture.resize((size, size), Image.Resampling.LANCZOS), master=self))
        return images

    def schedule_tooltip(self, control, name):
        self.hide_tooltip()
        self.tooltip_target = control
        self.tooltip_timer = self.after(350, self.show_tooltip, control, name)

    def show_tooltip(self, control, name):
        self.tooltip_timer = None
        if not control.winfo_viewable():
            self.tooltip_target = None
            return
        window = tk.Toplevel(self, takefocus=False)
        self.tooltip = window
        window.withdraw()
        window.wm_overrideredirect(True)
        parent = self.winfo_toplevel()
        window.transient(parent)
        label = tk.Label(window, text=name, bg='#f3f8fb', fg='#183c44',
                         padx=8, pady=4, relief='solid', borderwidth=1)
        label.pack()
        width = label.winfo_reqwidth()
        height = label.winfo_reqheight()
        left = parent.winfo_rootx()
        right = left + parent.winfo_width()
        x = max(left, min(control.winfo_rootx(), right - width))
        y = control.winfo_rooty() + control.winfo_height() + 5
        if y + height > parent.winfo_rooty() + parent.winfo_height():
            y = control.winfo_rooty() - height - 5
        window.geometry(f'{x:+d}{y:+d}')
        window.deiconify()

    def hide_tooltip(self, control=None):
        if control is not None and self.tooltip_target != control:
            return
        if self.tooltip_timer is not None:
            self.after_cancel(self.tooltip_timer)
            self.tooltip_timer = None
        if self.tooltip is not None:
            self.tooltip.destroy()
            self.tooltip = None
        self.tooltip_target = None

    def group(self, *, row=0, order=0):
        style = 'ClassicToolbar.TFrame' if self.classic else 'TFrame'
        group = ttk.Frame(self, padding=(0, 0, 6, 0), style=style)
        self.groups.append(group)
        self.group_order[group] = (row, order)
        self.layout_key = None
        return group

    def arrange(self, _event=None):
        groups = sorted(self.groups, key=self.group_order.get) if self.classic else self.groups
        sizes = tuple((group.winfo_reqwidth(), group.winfo_reqheight()) for group in groups)
        key = self.winfo_width(), sizes
        if key == self.layout_key:
            return
        self.layout_key = key
        y, used, row_height = 0, 0, 0
        current_row = 0
        for group, (width, height) in zip(groups, sizes):
            row, _ = self.group_order[group]
            if used and (row != current_row or used + width > self.winfo_width()):
                y, used, row_height = y + row_height + 2, 0, 0
            current_row = row
            group.place(x=used, y=y, width=width, height=height)
            used += width
            row_height = max(row_height, height)
        self.configure(height=y + row_height + 2)
