"""Local DataValidation review preferences."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import simpledialog, ttk


PREFERENCES_PATH = Path(__file__).resolve().parents[1] / '.local' / 'review-preferences.json'
IMAGE_FITS = ('Fit page', 'Fit width', 'Fit height')
THUMBNAIL_COLUMNS = (1, 2, 3)
RULER_HEIGHTS = (4, 8, 12, 16)
RULER_COLORS = {'Yellow': '#ffff00', 'Cyan': '#12d9e5', 'Green': '#36d55c', 'Magenta': '#f263d2'}


@dataclass(frozen=True)
class ReviewPreferences:
    image_fit: str = IMAGE_FITS[0]
    thumbnail_columns: int = 3
    ruler_height: int = RULER_HEIGHTS[0]
    ruler_color: str = 'Yellow'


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
    return ReviewPreferences(
        fit if fit in IMAGE_FITS else defaults.image_fit,
        columns if type(columns) is int and columns in THUMBNAIL_COLUMNS else defaults.thumbnail_columns,
        height if type(height) is int and height in RULER_HEIGHTS else defaults.ruler_height,
        color if isinstance(color, str) and color in RULER_COLORS else defaults.ruler_color,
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
    def __init__(self, parent, preferences):
        self.preferences = preferences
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
        return self.image_fit

    def apply(self):
        self.result = ReviewPreferences(self.image_fit.get(), int(self.thumbnail_columns.get()),
                                        int(self.ruler_height.get()), self.ruler_color.get())
