"""Local DataValidation review preferences."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import simpledialog, ttk


PREFERENCES_PATH = Path(__file__).resolve().parents[1] / '.local' / 'review-preferences.json'
IMAGE_FITS = ('Fit page', 'Fit width', 'Fit height')
FIELD_FONT_SIZES = (10, 12, 14, 16, 18)
FIELD_POSITIONS = ('Left', 'Right')
MIN_FORM_WIDTH = 290
THUMBNAIL_COLUMNS = (1, 2, 3)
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


def load_preferences():
    defaults = ReviewPreferences()
    try:
        values = json.loads(PREFERENCES_PATH.read_text(encoding='utf-8'))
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
    return ReviewPreferences(
        fit if fit in IMAGE_FITS else defaults.image_fit,
        columns if type(columns) is int and columns in THUMBNAIL_COLUMNS else defaults.thumbnail_columns,
        height if type(height) is int and height in RULER_HEIGHTS else defaults.ruler_height,
        color if isinstance(color, str) and color in RULER_COLORS else defaults.ruler_color,
        font_size if type(font_size) is int and font_size in FIELD_FONT_SIZES else defaults.field_font_size,
        position if position in FIELD_POSITIONS else defaults.field_position,
        width if type(width) is int and width >= MIN_FORM_WIDTH else defaults.form_width,
    )


def save_preferences(preferences):
    PREFERENCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    staging = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=PREFERENCES_PATH.parent,
                                prefix='.review-preferences-', suffix='.tmp', delete=False) as stream:
            staging = Path(stream.name)
            json.dump(asdict(preferences), stream)
        staging.replace(PREFERENCES_PATH)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


class ReviewPreferencesDialog(simpledialog.Dialog):
    def __init__(self, parent, preferences, *, show_field_position=False):
        self.preferences = preferences
        self.show_field_position = show_field_position
        super().__init__(parent, title='Review preferences')

    def body(self, master):
        ttk.Label(master, text='Image fit').grid(row=0, column=0, sticky='w', padx=(0, 12), pady=4)
        self.image_fit = ttk.Combobox(master, values=IMAGE_FITS, state='readonly')
        self.image_fit.set(self.preferences.image_fit)
        self.image_fit.grid(row=0, column=1, sticky='ew', pady=4)
        ttk.Label(master, text='Thumbnail columns').grid(row=1, column=0, sticky='w', padx=(0, 12), pady=4)
        self.thumbnail_columns = ttk.Combobox(master, values=THUMBNAIL_COLUMNS, state='readonly')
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
        if self.show_field_position:
            ttk.Label(master, text='Form side').grid(row=5, column=0, sticky='w', padx=(0, 12), pady=4)
            self.field_position = ttk.Combobox(master, values=FIELD_POSITIONS, state='readonly')
            self.field_position.set(self.preferences.field_position)
            self.field_position.grid(row=5, column=1, sticky='ew', pady=4)
        return self.image_fit

    def apply(self):
        self.result = ReviewPreferences(self.image_fit.get(), int(self.thumbnail_columns.get()),
                                        int(self.ruler_height.get()), self.ruler_color.get(), int(self.field_font_size.get()),
                                        self.field_position.get() if self.show_field_position else self.preferences.field_position,
                                        self.preferences.form_width)
