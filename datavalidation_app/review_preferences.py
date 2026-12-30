"""Local DataValidation review preferences."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import font, simpledialog, ttk


PREFERENCES_PATH = Path(__file__).resolve().parents[1] / '.local' / 'review-preferences.json'
CLASSIC_PREFERENCES_PATH = PREFERENCES_PATH.with_name('classic-review-preferences.json')
IMAGE_FITS = ('Fit page', 'Fit width', 'Fit height')
FIELD_FONT_SIZES = (10, 12, 14, 16, 18)
FIELD_POSITIONS = ('Left', 'Right')
MIN_FORM_WIDTH = 290
THUMBNAIL_COLUMNS = (1, 2, 3)
CLASSIC_THUMBNAIL_COLUMNS = (1, 2, 3, 4, 5, 6)
CLASSIC_THUMBNAIL_ROWS = (1, 2, 3, 4)
RULER_HEIGHTS = (4, 8, 12, 16)
RULER_COLORS = {'Yellow': '#ffff00', 'Cyan': '#12d9e5', 'Green': '#36d55c', 'Magenta': '#f263d2'}


@dataclass(frozen=True)
class ReviewPreferences:
    image_fit: str = IMAGE_FITS[0]
    thumbnail_columns: int = 3
    ruler_height: int = RULER_HEIGHTS[0]
    ruler_color: str = 'Yellow'
    field_font_size: int = 12
    field_position: str = FIELD_POSITIONS[0]
    form_width: int | None = None
    thumbnail_rows: int = 2
    field_font_family: str = ''


def field_font_families(widget):
    return tuple(sorted({name for name in font.families(widget) if not name.startswith('@')}, key=str.casefold))


def load_preferences(*, classic=False):
    path = CLASSIC_PREFERENCES_PATH if classic else PREFERENCES_PATH
    column_choices = CLASSIC_THUMBNAIL_COLUMNS if classic else THUMBNAIL_COLUMNS
    defaults = ReviewPreferences(thumbnail_columns=5 if classic else 3)
    try:
        values = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defaults
    if not isinstance(values, dict):
        return defaults
    fit = values.get('image_fit')
    columns = values.get('thumbnail_columns')
    height = values.get('ruler_height')
    color = values.get('ruler_color')
    font_size = values.get('field_font_size')
    position = values.get('field_position')
    width = values.get('form_width')
    rows = values.get('thumbnail_rows')
    family = values.get('field_font_family')
    return ReviewPreferences(
        fit if fit in IMAGE_FITS else defaults.image_fit,
        columns if type(columns) is int and columns in column_choices else defaults.thumbnail_columns,
        height if type(height) is int and height in RULER_HEIGHTS else defaults.ruler_height,
        color if isinstance(color, str) and color in RULER_COLORS else defaults.ruler_color,
        font_size if type(font_size) is int and font_size in FIELD_FONT_SIZES else defaults.field_font_size,
        position if position in FIELD_POSITIONS else defaults.field_position,
        width if type(width) is int and width >= MIN_FORM_WIDTH else defaults.form_width,
        rows if classic and type(rows) is int and rows in CLASSIC_THUMBNAIL_ROWS else defaults.thumbnail_rows,
        family if isinstance(family, str) and len(family) <= 128 and family.isprintable() else '',
    )


def save_preferences(preferences, *, classic=False):
    path = CLASSIC_PREFERENCES_PATH if classic else PREFERENCES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                prefix='.review-preferences-', suffix='.tmp', delete=False) as stream:
            staging = Path(stream.name)
            json.dump(asdict(preferences), stream)
        staging.replace(path)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


class ReviewPreferencesDialog(simpledialog.Dialog):
    def __init__(self, parent, preferences, *, show_field_position=False, classic=False):
        self.preferences = preferences
        self.show_field_position = show_field_position
        self.classic = classic
        self.column_choices = CLASSIC_THUMBNAIL_COLUMNS if classic else THUMBNAIL_COLUMNS
        super().__init__(parent, title='Opzioni' if classic else 'Review preferences')

    def body(self, master):
        if self.classic:
            return self.classic_body(master)
        ttk.Label(master, text='Image fit').grid(row=0, column=0, sticky='w', padx=(0, 12), pady=4)
        self.image_fit = ttk.Combobox(master, values=IMAGE_FITS, state='readonly')
        self.image_fit.set(self.preferences.image_fit)
        self.image_fit.grid(row=0, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Thumbnail columns').grid(row=1, column=0, sticky='w', padx=(0, 12), pady=4)
        self.thumbnail_columns = ttk.Combobox(master, values=self.column_choices, state='readonly')
        self.thumbnail_columns.set(str(self.preferences.thumbnail_columns))
        self.thumbnail_columns.grid(row=1, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Ruler height (pixels)').grid(row=2, column=0, sticky='w', padx=(0, 12), pady=4)
        self.ruler_height = ttk.Combobox(master, values=RULER_HEIGHTS, state='readonly')
        self.ruler_height.set(str(self.preferences.ruler_height))
        self.ruler_height.grid(row=2, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Ruler color').grid(row=3, column=0, sticky='w', padx=(0, 12), pady=4)
        self.ruler_color = ttk.Combobox(master, values=tuple(RULER_COLORS), state='readonly')
        self.ruler_color.set(self.preferences.ruler_color)
        self.ruler_color.grid(row=3, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Field font size (points)').grid(row=4, column=0, sticky='w', padx=(0, 12), pady=4)
        self.field_font_size = ttk.Combobox(master, values=FIELD_FONT_SIZES, state='readonly')
        self.field_font_size.set(str(self.preferences.field_font_size))
        self.field_font_size.grid(row=4, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Field font').grid(row=5, column=0, sticky='w', padx=(0, 12), pady=4)
        self.field_font_family = self.font_choice(master, 'Default')
        self.field_font_family.grid(row=5, column=1, sticky='ew', pady=4)
        if self.show_field_position:
            ttk.Label(master, text='Form side').grid(row=6, column=0, sticky='w', padx=(0, 12), pady=4)
            self.field_position = ttk.Combobox(master, values=FIELD_POSITIONS, state='readonly')
            self.field_position.set(self.preferences.field_position)
            self.field_position.grid(row=6, column=1, sticky='ew', pady=4)
        return self.image_fit

    def classic_body(self, master):
        master.columnconfigure(0, weight=1, minsize=258)
        master.columnconfigure(1, weight=1, minsize=196)
        image = ttk.LabelFrame(master, text='Visualizzazione immagine', padding=8)
        thumbs = ttk.LabelFrame(master, text='Miniature', padding=8)
        font = ttk.LabelFrame(master, text='Font in Data Entry', padding=8)
        ruler = ttk.LabelFrame(master, text='Righello', padding=8)
        for box, row, column in ((image, 0, 0), (thumbs, 0, 1), (font, 1, 0), (ruler, 1, 1)):
            box.grid(row=row, column=column, sticky='nsew', padx=4, pady=4)

        def choice(panel, label, values, current, row=0, column=0, width=12):
            ttk.Label(panel, text=label).grid(row=row, column=column, sticky='w', padx=(0, 8))
            control = ttk.Combobox(panel, values=values, state='readonly', width=width)
            control.set(current)
            control.grid(row=row + 1, column=column, sticky='ew', padx=(0, 8), pady=(0, 6))
            return control

        self.fit_names = ('Pagina intera', 'Larghezza immagine', 'Altezza immagine')
        self.side_names = ('Sinistra', 'Destra')
        self.color_names = ('Giallo', 'Ciano', 'Verde', 'Magenta')
        self.image_fit = choice(image, 'Zoom', self.fit_names,
                                self.fit_names[IMAGE_FITS.index(self.preferences.image_fit)], width=24)
        self.field_position = choice(image, 'Posizione campi', self.side_names,
                                      self.side_names[FIELD_POSITIONS.index(self.preferences.field_position)], row=2)
        self.thumbnail_rows = choice(thumbs, 'Righe', CLASSIC_THUMBNAIL_ROWS, self.preferences.thumbnail_rows, width=5)
        self.thumbnail_columns = choice(thumbs, 'Colonne', self.column_choices,
                                        self.preferences.thumbnail_columns, column=1, width=5)
        ttk.Label(font, text='Carattere').grid(row=0, column=0, sticky='w')
        self.field_font_family = self.font_choice(font, 'Predefinito')
        self.field_font_family.grid(row=1, column=0, sticky='ew', pady=(0, 6))
        self.field_font_size = choice(font, 'Dimensione', FIELD_FONT_SIZES, self.preferences.field_font_size, row=2)
        self.ruler_height = choice(ruler, 'Altezza in punti', RULER_HEIGHTS, self.preferences.ruler_height)
        color = self.color_names[tuple(RULER_COLORS).index(self.preferences.ruler_color)]
        self.ruler_color = choice(ruler, 'Colore', self.color_names, color, row=2)
        return self.image_fit

    def font_choice(self, parent, default_label):
        families = field_font_families(parent)
        control = ttk.Combobox(parent, values=(default_label, *families), state='readonly', width=24)
        saved = self.preferences.field_font_family
        control.current(families.index(saved) + 1 if saved in families else 0)
        return control

    def buttonbox(self):
        if not self.classic:
            super().buttonbox()
            return
        buttons = ttk.Frame(self, padding=(8, 2, 8, 8))
        buttons.pack(fill='x')
        ttk.Button(buttons, text='Annulla', command=self.cancel).pack(side='right')
        ttk.Button(buttons, text='OK', command=self.ok).pack(side='right', padx=(0, 6))
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)

    def apply(self):
        fit, color = self.image_fit.get(), self.ruler_color.get()
        position = self.field_position.get() if self.show_field_position else self.preferences.field_position
        rows = self.preferences.thumbnail_rows
        if self.classic:
            fit = IMAGE_FITS[self.image_fit.current()]
            color = tuple(RULER_COLORS)[self.ruler_color.current()]
            position = FIELD_POSITIONS[self.field_position.current()]
            rows = int(self.thumbnail_rows.get())
        family = self.field_font_family.get() if self.field_font_family.current() > 0 else ''
        self.result = ReviewPreferences(fit, int(self.thumbnail_columns.get()), int(self.ruler_height.get()),
                                        color, int(self.field_font_size.get()), position,
                                        self.preferences.form_width, rows, family)
