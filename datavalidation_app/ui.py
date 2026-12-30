import sqlite3
from dataclasses import replace
from math import ceil
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from datavalidation_app import classic_review as classic
from datavalidation_app.legacy import AssignedReviewerRequired, CorrectionReasonRequired, LegacyWorkspace
from datavalidation_app.ocr_import import (
    document_ocr_text,
    reference_candidates,
    reference_differs_from_ocr,
)
from datavalidation_app.page_organization import PageOrganization
from datavalidation_app.pdf_export import export_batch, order_pages
from datavalidation_app.review_toolbar import ReviewToolbar
from datavalidation_app.review_exceptions import ExceptionsWindow, review_issues
from datavalidation_app.review_preferences import (
    IMAGE_FITS, MIN_FORM_WIDTH, RULER_COLORS, ReviewPreferencesDialog, field_font_families, load_preferences,
    save_preferences,
)
from datavalidation_app.scan_pages import document_scan_pages, highlight_image, rotate_image, rotated_box, rotation_key
from datavalidation_app.monitor import ReviewLoginDialog
from datavalidation_app.store import WorkflowError

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    Image = ImageDraw = ImageTk = None

FIXTURE_IMAGES = Path(__file__).resolve().parents[1] / ".local" / "documents" / "1001"


class StickyNoteDialog(simpledialog.Dialog):
    def __init__(self, parent, text, save, delete=None):
        self.text = text
        self.save_note = save
        self.delete_note = delete
        super().__init__(parent, title="Sticky note")

    def body(self, parent):
        ttk.Label(parent, text="Note for this TIFF page").pack(anchor="w", pady=(0, 4))
        self.entry = tk.Text(parent, width=46, height=5, wrap="word")
        self.entry.pack(fill="both", expand=True)
        self.entry.insert("1.0", self.text)
        self.feedback = ttk.Label(parent, foreground="#94252f")
        self.feedback.pack(anchor="w", pady=(4, 0))
        return self.entry

    def buttonbox(self):
        actions = ttk.Frame(self, padding=(8, 0, 8, 8))
        actions.pack(fill="x")
        if self.text and self.delete_note:
            self.delete_button = ttk.Button(actions, text="Delete note", command=self.delete)
            self.delete_button.pack(side="left")
        ttk.Button(actions, text="Cancel", command=self.cancel).pack(side="right")
        ttk.Button(actions, text="Save note", command=self.ok).pack(side="right", padx=(0, 6))
        self.bind("<Escape>", self.cancel)

    def delete(self):
        if not messagebox.askokcancel("Delete note", "Delete the saved note for this TIFF page?",
                                      parent=self):
            return
        try:
            self.delete_note()
        except WorkflowError as error:
            self.feedback.configure(text=str(error))
            return
        self.cancel()

    def validate(self):
        try:
            self.save_note(self.entry.get("1.0", "end-1c").strip())
        except WorkflowError as error:
            self.feedback.configure(text=str(error))
            return False
        return True


class LookupDialog(simpledialog.Dialog):
    def __init__(self, parent, prefix, choices, *, classic=False):
        self.prefix = prefix
        self.choices = choices
        self.fills_row = "box_code" in choices[0]
        self.customer = "version" in choices[0]
        self.classic = classic
        title = f"Trovati {len(choices)} record" if classic else "Choose a customer" if self.customer else "Choose a reference"
        super().__init__(parent, title=title)

    def body(self, parent):
        if self.classic:
            return self.classic_body(parent)
        content = ttk.Frame(parent, padding=(12, 8))
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=f"{len(self.choices)} matches for {self.prefix}").pack(
            anchor="w"
        )
        if self.fills_row:
            ttk.Label(
                content, text="The selected row saves both the reference and box code."
            ).pack(anchor="w", pady=(2, 0))
        results = ttk.Frame(content)
        results.pack(fill="both", expand=True, pady=(8, 0))
        columns = (
            ("code", "box_code", "description")
            if self.fills_row
            else ("code", "description")
        )
        self.table = ttk.Treeview(
            results,
            columns=columns,
            show="headings",
            selectmode="browse",
            height=min(8, len(self.choices)),
        )
        self.table.heading("code", text="Customer code" if self.customer else "Reference")
        self.table.heading("description", text="Description")
        self.table.column("code", width=95, stretch=False)
        if self.fills_row:
            self.table.heading("box_code", text="Box code")
            self.table.column("box_code", width=80, stretch=False)
        self.table.column("description", width=260)
        self.table.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(results, orient="vertical", command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        for choice in self.choices:
            self.table.insert(
                "",
                "end",
                iid=choice["code"],
                values=tuple(choice[key] for key in columns),
            )
        first = self.choices[0]["code"]
        self.table.selection_set(first)
        self.table.focus(first)
        self.table.bind("<Double-1>", self.accept_row)
        return self.table

    def classic_body(self, parent):
        details = (
            ("CustomerName", "COGNOME_RAGSOC", 108), ("ContactName", "NOME_FORMATO", 105),
            ("TaxId", "CODICE_FISCALE", 100), ("StreetAddress", "INDIRIZZO", 125),
            ("City", "CITTA", 78), ("PostalCode", "CAP", 49),
            ("Province", "PROV", 46), ("CustomerCode", "CODICE_CLIENTE", 106),
        )
        columns = details if self.customer else (
            ("code", "RIFERIMENTO", 110), ("description", "DESCRIZIONE", 310),
        )
        style = ttk.Style(parent)
        style.configure("ClassicLookup.Treeview", fieldbackground="#a5a5a5",
                        rowheight=19, font=("Tahoma", 9))
        style.configure("ClassicLookup.Treeview.Heading", font=("Tahoma", 8))
        self.table = ttk.Treeview(parent, columns=[key for key, _, _ in columns],
                                  style="ClassicLookup.Treeview", selectmode="browse", show="headings", height=9)
        self.table.grid(row=0, column=0, sticky="nsew", pady=(0, 2))
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        scroll = ttk.Scrollbar(parent, orient="horizontal", command=self.table.xview)
        scroll.grid(row=1, column=0, sticky="ew")
        self.table.configure(xscrollcommand=scroll.set)
        for key, label, width in columns:
            self.table.heading(key, text=label, anchor="w")
            self.table.column(key, width=width, stretch=False)
        for choice in self.choices:
            source = choice.get("details", {}) if self.customer else choice
            self.table.insert("", "end", iid=choice["code"], values=[source.get(key, "") for key, _, _ in columns])
        self.table.selection_set(self.choices[0]["code"])
        self.table.focus(self.choices[0]["code"])
        self.table.bind("<Double-1>", self.accept_row)
        return self.table

    def buttonbox(self):
        if self.classic:
            ttk.Label(self, text="INVIO o doppio clic per selezionare la riga desiderata, ESC per annullare",
                      padding=(6, 5)).pack(fill="x", anchor="center")
            self.bind("<Return>", self.ok)
            self.bind("<Escape>", self.cancel)
            return
        controls = ttk.Frame(self, padding=(16, 0, 16, 12))
        controls.pack(fill="x")
        ttk.Button(controls, text="Cancel", command=self.cancel).pack(side="right")
        label = "Save selected values" if self.fills_row or self.customer else "Use selected"
        ttk.Button(controls, text=label, command=self.ok).pack(
            side="right", padx=(0, 8)
        )
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def accept_row(self, event):
        row = self.table.identify_row(event.y)
        if row:
            self.table.selection_set(row)
            self.ok()

    def validate(self):
        return bool(self.table.selection())

    def apply(self):
        self.result = self.table.selection()[0]


REVIEW_CHROME = "#e8eef3"
REVIEW_PAPER = "#fafcfe"
REVIEW_SCAN_BED = "#b4b4b4"
REVIEW_PENDING = "#fff0bf"
ZOOM_STEP = 1.25
MAX_PREVIEW_PIXELS = 16_000_000


class ReviewFormViewport(ttk.Frame):
    def __init__(self, parent, *, classic_mode=False):
        paper_style = "ClassicPaper.TFrame" if classic_mode else "ReviewPaper.TFrame"
        super().__init__(parent, style=paper_style)
        self.canvas = tk.Canvas(self, width=380, background=classic.PAPER if classic_mode else REVIEW_PAPER,
                                highlightthickness=0, yscrollincrement=20)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.editor = ttk.Frame(self.canvas, style=paper_style, padding=(8, 56, 5, 4) if classic_mode else (8, 4))
        content = self.canvas.create_window(0, 0, anchor="nw", window=self.editor)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(content, width=event.width))
        self.editor.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<MouseWheel>", self.scroll)
        self.editor.bind("<MouseWheel>", self.scroll)

    def scroll(self, event):
        if event.delta:
            steps = max(1, abs(event.delta) // 120)
            self.canvas.yview_scroll(-steps if event.delta > 0 else steps, "units")
        return "break"

    def reveal_focused_field(self, event):
        widget = event.widget
        y = widget.master.winfo_y() + widget.winfo_y()
        offset = self.canvas.canvasy(0)
        bottom = y + widget.winfo_height()
        height = self.canvas.winfo_height()
        if y < offset:
            self.canvas.yview_moveto(y / max(1, self.editor.winfo_height()))
        elif bottom > offset + height:
            self.canvas.yview_moveto((bottom - height + 20) / max(1, self.editor.winfo_height()))


class ValidationApp:
    def __init__(self, root, workspace, *, legacy=False, classic_review=False):
        self.root = root
        self.workspace = workspace
        self.legacy = legacy
        initial_batches = workspace.batches() if legacy else None
        self.customer_review = bool(initial_batches and initial_batches[0].get("customer_review"))
        self.classic_review = classic_review
        self.stacked_review = self.customer_review or self.classic_review
        self.last_classic_tile_size = None
        self.form_document = None
        self.review_preferences = load_preferences(classic=self.classic_review)
        self.ruler_visible = tk.BooleanVar(master=root)
        self.ruler_position = 0.1
        self.batch_id = None
        self.resumable_batches = set()
        self.position = None
        self.records = []
        self.scan = None
        self.scan_preview = None
        self.manual_zoom = None
        self.rendered_zoom = None
        self.preview_rotations = {}
        self.saved_rotations = {}
        self.scan_document = None
        self.ocr_highlight = None
        self.highlight_drawing = False
        self.highlight_start = None
        self.highlight_focus = None
        self.ocr_choices = []
        self.ocr_rerun_pending = None
        self.scan_pages = []
        self.page_index = self.page_count = 0
        self.current_image_pages = 0
        self.document_drafts = {}
        self.last_edited_document = None
        self.thumbnail_buttons = {}
        self.thumbnail_images = {}
        self.thumbnail_drag = None
        self.thumbnail_drop_target = None
        self.thumbnail_selection = tk.StringVar(master=root)
        self.field_inputs = {}
        self.field_buttons = {}
        self.field_entries = {}
        self.confirmable_fields = set()
        self.refresh_dependent_choices = None
        self.barcode_candidates = None
        self.barcode_choices = []
        self.barcode_status = None
        self.exceptions_window = None
        self.value = tk.StringVar(master=root)
        root.title("Optimo Data Validation")
        root.geometry("1400x780" if self.classic_review else "1120x720")
        root.minsize(900, 620)

        style = ttk.Style(root)
        style.configure("Title.TLabel", font=("Segoe UI", 21, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 13, "bold"))
        style.configure("ReviewChrome.TFrame", background=REVIEW_CHROME)
        style.configure("ReviewTitle.TLabel", background=REVIEW_CHROME,
                        foreground="#183c44", font=("Segoe UI", 10, "bold"))
        style.configure("ReviewStrip.TLabel", background=REVIEW_CHROME, foreground="#243a4e")
        style.configure("ReviewPaper.TFrame", background=REVIEW_PAPER)
        style.configure("ReviewField.TLabel", background=REVIEW_PAPER, foreground="#1e3043")
        style.configure("ReviewState.TLabel", background=REVIEW_PAPER,
                        foreground="#495d70", font=("Segoe UI", 9))
        style.configure("ReviewField.TCombobox", padding=0)
        if self.classic_review:
            style.configure("ClassicChrome.TFrame", background=classic.CHROME)
            style.configure("ClassicPaper.TFrame", background=classic.PAPER)
            style.configure("ClassicField.TLabel", background=classic.PAPER, foreground="#171717")
            style.configure("ClassicStrip.TLabel", background=classic.CHROME, foreground="#202020",
                            font=("Tahoma", 9))
            style.configure("ClassicThumbnail.Toolbutton", background=classic.PAPER, padding=0,
                            font=("Tahoma", 8), anchor="w")
            style.configure("ClassicField.TCombobox", padding=0)
            style.configure("ClassicPending.TCombobox", padding=0)
            style.map("ClassicPending.TCombobox", fieldbackground=[("readonly", classic.PENDING)],
                      selectbackground=[("readonly", classic.PENDING)],
                      selectforeground=[("readonly", "#171717")])
        frame_style = ("ClassicChrome.TFrame" if self.classic_review
                       else "ReviewChrome.TFrame" if self.stacked_review else "TFrame")
        margin = (2, 1) if self.classic_review else (8, 5) if self.stacked_review else (24, 18)
        frame = ttk.Frame(root, padding=margin, style=frame_style)
        frame.pack(fill="both", expand=True)
        if self.stacked_review:
            header = ttk.Frame(frame, style=frame_style)
            if not self.classic_review:
                header.pack(fill="x")
        elif not legacy:
            ttk.Label(frame, text="Data Validation", style="Title.TLabel").pack(anchor="w")
        self.review_description = (
            "Isolated SQL Server and Jet fixture"
            if legacy
            else "Local workspace · Synthetic documents"
        )
        if not self.stacked_review:
            self.batch_header = ttk.Label(frame, width=1)
            self.batch_header.pack(fill="x", pady=(3, 8 if legacy else 16))
        if not self.classic_review:
            ttk.Separator(frame).pack(fill="x")

        content = ttk.Panedwindow(frame, orient="horizontal")
        self.review_content = content
        content_padding = 8 if legacy else 14
        content.pack(fill="both", expand=True, pady=0 if self.classic_review else 4 if self.stacked_review else content_padding)
        queue = ttk.Frame(content, padding=(0, 4, 16, 0))
        self.queue_panel = queue
        if not self.stacked_review:
            content.add(queue, weight=1)
        ttk.Label(queue, text="Batch queue", style="Section.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self.queue = ttk.Treeview(
            queue,
            columns=("state",),
            show="tree headings",
            height=6,
            selectmode="browse",
        )
        self.queue.heading("#0", text="Batch")
        self.queue.heading("state", text="State")
        self.queue.column("#0", width=144, minwidth=130)
        self.queue.column("state", width=155 if legacy else 92, minwidth=86)
        self.queue.pack(fill="x")
        self.queue.bind("<<TreeviewSelect>>", self.update_open_button)
        self.queue.bind("<Double-1>", lambda _: self.run(self.open_batch))
        self.queue.bind("<Return>", lambda _: self.run(self.open_batch))
        if self.stacked_review:
            batch_actions = ttk.Frame(header, style=frame_style)
            batch_actions.pack(side="right")
        else:
            batch_actions = ttk.Frame(queue)
            batch_actions.pack(anchor="w", pady=(10, 8))
        self.open_button = ttk.Button(
            batch_actions, text="Open batch", command=lambda: self.run(self.open_batch)
        )
        self.open_button.pack(side="left")
        if legacy:
            self.job_picker_window = None
            self.job_picker_button = ttk.Button(batch_actions, text="Choose job…", command=self.open_job_picker)
            self.job_picker_button.pack(side="left", padx=(8, 0))
            self.reopen_button = ttk.Button(
                batch_actions, text="Reopen batch", state="disabled",
                command=lambda: self.run(self.reopen_batch),
            )
        import_controls = ttk.Frame(queue)
        import_controls.pack(anchor="w", pady=(0, 6))
        self.import_button = ttk.Button(
            import_controls, text="Import TIFF Folder", command=self.import_folder
        )
        self.import_button.pack(side="left")
        self.import_files_button = ttk.Button(
            import_controls, text="Import TIFF Files", command=self.import_files
        )
        self.import_files_button.pack(side="left", padx=(8, 0))
        self.import_pending = None
        self.windows_ocr = tk.BooleanVar(master=root)
        self.ocr_checkbox = ttk.Checkbutton(
            import_controls, text="Windows OCR", variable=self.windows_ocr
        )
        self.ocr_checkbox.pack(side="left", padx=(8, 0))
        self.barcode_import_button = ttk.Button(
            queue, text="Import TIFFs by Barcode", command=lambda: self.import_folder(by_barcode=True)
        )
        self.barcode_import_button.pack(anchor="w", pady=(0, 12))
        self.barcode_fields_import_button = ttk.Button(
            queue, text="Import TIFFs for Barcode Review",
            command=lambda: self.import_folder(by_barcode=True, barcode_fields=True),
        )
        self.recognize_barcodes_button = ttk.Button(
            queue, text="Recognize Barcodes and Import TIFFs",
            command=lambda: self.import_folder(barcode_fields=True),
        )
        document_header = ttk.Frame(queue)
        document_header.pack(fill="x", pady=(0, 8))
        ttk.Label(document_header, text="Documents", style="Section.TLabel").pack(
            side="left"
        )
        if legacy:
            self.ocr_filter = ttk.Combobox(
                document_header,
                width=11,
                state="disabled",
                values=("All", "Prefilled", "Missing", "Ambiguous", "Detected", "Mismatch"),
            )
            self.ocr_filter.current(0)
            self.ocr_filter.pack(side="right")
            ttk.Label(document_header, text="OCR filter").pack(
                side="right", padx=(0, 6)
            )
            self.ocr_filter.bind("<<ComboboxSelected>>", self.update_document_list)
        columns = ("state", "ocr") if legacy else ("state",)
        self.documents = ttk.Treeview(
            queue, columns=columns, show="tree headings", height=7, selectmode="browse"
        )
        self.documents.heading("#0", text="Document")
        self.documents.heading("state", text="Review")
        self.documents.column(
            "#0", width=112 if legacy else 144, minwidth=96 if legacy else 130
        )
        self.documents.column("state", width=92, minwidth=80 if legacy else 86)
        if legacy:
            self.documents.heading("ocr", text="OCR")
            self.documents.column("ocr", width=88, minwidth=78)
        self.documents.pack(fill="x")
        self.documents.bind("<<TreeviewSelect>>", self.pick_document)
        if legacy:
            self.batch_history_button = ttk.Button(
                queue, text="Batch correction history", state="disabled",
                command=self.show_batch_correction_history,
            )
            self.batch_history_button.pack(anchor="w", pady=(8, 0))
            self.organize_pages_button = ttk.Button(
                queue, text="Organize pages…", state="disabled",
                command=lambda: self.run(self.organize_pages),
            )
            self.sticky_note_button = ttk.Button(
                queue, text="Sticky note…", state="disabled", command=self.open_sticky_note,
            )
            self.highlight_button = ttk.Button(
                queue, text="Rectangular highlight", state="disabled", command=self.toggle_highlight_drawing,
            )
            self.erase_highlight_button = ttk.Button(
                queue, text="Erase highlight", state="disabled",
                command=lambda: self.run(lambda: self.save_highlight(None)),
            )
            self.no_ocr_matches = ttk.Label(
                queue, text="No documents match this filter."
            )

        review = ttk.Frame(content, padding=0 if self.stacked_review else (16, 4, 2, 0),
                           style=frame_style)
        content.add(review, weight=3)
        if self.stacked_review:
            toolbar = header
        else:
            toolbar = ttk.Frame(review)
            toolbar.pack(fill="x", pady=(0, 8))
        self.title = ttk.Label(toolbar, text="Document review",
                               style="ReviewTitle.TLabel" if self.stacked_review else "Section.TLabel")
        if self.stacked_review:
            ttk.Label(header, text="Enter confirms a field or looks up a barcode",
                      style="ReviewStrip.TLabel").pack(side="right")
            self.title.pack(side="right", padx=12)
            self.batch_header = ttk.Label(header, width=1, style="ReviewTitle.TLabel")
            self.batch_header.pack(side="left", fill="x", expand=True)
        else:
            self.title.pack(side="left")
        self.preferences_button = ttk.Button(
            toolbar, text="Review preferences", command=lambda: self.run(self.edit_review_preferences)
        )
        self.preferences_button.pack(side="right", padx=(0, 8) if self.stacked_review else 0)
        self.review_toolbar = ReviewToolbar(review, classic=self.classic_review)
        self.review_toolbar.pack(fill="x", pady=(0, 2 if self.classic_review else 4))
        document_tools = self.review_toolbar.group()
        self.first_document = ttk.Button(
            document_tools, text="First document",
            command=lambda: self.run(lambda: self.show_document(self.records[0]["position"])),
        )
        self.first_document.pack(side="left")
        self.previous = ttk.Button(document_tools, text="Previous document",
                                   command=lambda: self.run(lambda: self.move(-1)))
        self.previous.pack(side="left", padx=(2, 0))
        self.next = ttk.Button(document_tools, text="Next document",
                               command=lambda: self.run(lambda: self.move(1)))
        self.next.pack(side="left", padx=(2, 0))
        self.last_document = ttk.Button(
            document_tools, text="Last document",
            command=lambda: self.run(lambda: self.show_document(self.records[-1]["position"])),
        )
        self.last_document.pack(side="left", padx=(2, 0))
        self.first_pending_button = ttk.Button(
            document_tools, text="First needing correction", state="disabled",
            command=lambda: self.run(self.go_to_first_pending),
        )
        self.first_pending_button.pack(side="left", padx=(2, 0))
        self.last_edited_button = ttk.Button(
            document_tools, text="Last edited", state="disabled",
            command=lambda: self.run(self.go_to_last_edited),
        )
        self.last_edited_button.pack(side="left", padx=(2, 0))
        scan_tools = self.review_toolbar.group(row=int(self.classic_review), order=1)
        self.previous_scan = ttk.Button(scan_tools, text="Previous scan file", state="disabled",
                                        command=lambda: self.run(lambda: self.move_scan_file(-1)))
        self.previous_scan.pack(side="left")
        self.next_scan = ttk.Button(scan_tools, text="Next scan file", state="disabled",
                                    command=lambda: self.run(lambda: self.move_scan_file(1)))
        self.next_scan.pack(side="left", padx=(2, 0))
        page_tools = self.review_toolbar.group(row=int(self.classic_review), order=2)
        self.previous_scan_page = ttk.Button(page_tools, text="Previous TIFF page",
                                             state="disabled",
                                             command=lambda: self.move_scan_page(-1))
        self.previous_scan_page.pack(side="left")
        self.next_scan_page = ttk.Button(page_tools, text="Next TIFF page",
                                         state="disabled",
                                         command=lambda: self.move_scan_page(1))
        self.next_scan_page.pack(side="left", padx=(2, 0))
        frame_tools = self.review_toolbar.group(row=int(self.classic_review), order=3)
        self.first_tiff_frame = ttk.Button(frame_tools, text="First TIFF frame", state="disabled",
                                          command=self.jump_tiff_frame)
        self.first_tiff_frame.pack(side="left")
        self.last_tiff_frame = ttk.Button(frame_tools, text="Last TIFF frame", state="disabled",
                                         command=lambda: self.jump_tiff_frame(last=True))
        self.last_tiff_frame.pack(side="left", padx=(2, 0))
        fit_tools = self.review_toolbar.group(row=int(self.classic_review), order=0)
        self.image_fit_choice = tk.StringVar(master=self.root, value=self.review_preferences.image_fit)
        self.fit_selector = ttk.Combobox(fit_tools, values=IMAGE_FITS, state="readonly", width=12,
                                         textvariable=self.image_fit_choice)
        if not self.classic_review:
            self.fit_selector.pack(side="left")
        self.fit_selector.bind("<<ComboboxSelected>>", lambda _: self.run(self.choose_image_fit))
        self.fit_width = ttk.Button(fit_tools, text="Fit width", state="disabled",
                                    command=lambda: self.run(lambda: self.choose_image_fit("Fit width")))
        self.fit_height = ttk.Button(fit_tools, text="Fit height", state="disabled",
                                     command=lambda: self.run(lambda: self.choose_image_fit("Fit height")))
        self.zoom_in = ttk.Button(fit_tools, text="Zoom in", state="disabled",
                                  command=lambda: self.change_zoom(ZOOM_STEP))
        self.zoom_out = ttk.Button(fit_tools, text="Zoom out", state="disabled",
                                   command=lambda: self.change_zoom(1 / ZOOM_STEP))
        for control in (self.fit_width, self.fit_height, self.zoom_in, self.zoom_out):
            control.pack(side="left", padx=(2, 0))
        rotation_tools = self.review_toolbar.group(order=-1)
        self.rotation_buttons = []
        for label, turns, icon in (
            ("Rotate left", -1, "rotate-left"),
            ("Rotate 180°", 2, "rotate-half"),
            ("Rotate right", 1, "rotate-right"),
        ):
            button = ttk.Button(rotation_tools, text=label, state="disabled",
                                command=lambda turns=turns: self.rotate_preview(turns))
            button.pack(side="left", padx=(0, 2))
            self.review_toolbar.label_tool(button, self.review_text(label), icon=icon)
            self.rotation_buttons.append(button)
        self.rotate_button = ttk.Menubutton(rotation_tools, text="Rotation options", state="disabled")
        self.rotation_menu = tk.Menu(self.rotate_button, tearoff=False)
        for label, turns in (("Rotate left", -1), ("Rotate right", 1), ("Rotate 180\u00b0", 2)):
            self.rotation_menu.add_command(label=label, command=lambda value=turns: self.rotate_preview(value))
        self.rotation_menu.add_separator()
        self.rotation_menu.add_command(label="Reset rotation", command=lambda: self.rotate_preview(0))
        if self.legacy:
            self.rotation_menu.add_separator()
            self.rotation_menu.add_command(label="Save page rotation", state="disabled",
                                           command=lambda: self.run(self.save_page_rotation))
        self.rotate_button.configure(menu=self.rotation_menu)
        ruler_tools = self.review_toolbar.group(row=2 if self.classic_review else 0)
        self.ruler_button = ttk.Checkbutton(ruler_tools, text="Reading ruler", variable=self.ruler_visible,
                                           command=self.toggle_reading_ruler)
        self.ruler_button.pack(side="left")
        if not self.classic_review:
            self.rotate_button.pack(side="left")
        for control, icon in (
            (self.first_document, "first-document"), (self.previous, "previous-document"),
            (self.next, "next-document"), (self.last_document, "last-document"),
            (self.first_pending_button, "first-needing-correction"),
            (self.last_edited_button, "last-edited"),
            (self.previous_scan, "previous-scan"), (self.next_scan, "next-scan"),
            (self.previous_scan_page, "previous-page"), (self.next_scan_page, "next-page"),
            (self.first_tiff_frame, "first-frame"), (self.last_tiff_frame, "last-frame"),
            (self.fit_width, "fit-width"), (self.fit_height, "fit-height"),
            (self.zoom_in, "zoom-in"), (self.zoom_out, "zoom-out"),
            (self.rotate_button, "rotate"), (self.ruler_button, "ruler"),
        ):
            self.review_toolbar.label_tool(control, self.review_text(control.cget("text")), icon=icon)
        self.review_toolbar.label_tool(self.fit_selector, "Scan fit")
        # Both views own the entire review area. Keep the form and scan together
        # inside Scan, so hiding them never rebuilds inputs or loses drafts.
        self.review_tabs = ttk.Notebook(review)
        self.review_tabs.pack(fill="both", expand=True)
        self.scan_tab = ttk.Frame(self.review_tabs)
        self.thumbnail_tab = ttk.Frame(self.review_tabs)
        self.review_tabs.add(self.scan_tab, text=self.review_text("Scan"))
        self.review_tabs.add(self.thumbnail_tab, text=self.review_text("Thumbnails"))
        if self.stacked_review:
            workspace_panel = ttk.Panedwindow(self.scan_tab, orient="horizontal")
            workspace_panel.pack(fill="both", expand=True)
            form = ttk.Frame(workspace_panel, style="ClassicPaper.TFrame" if self.classic_review else "ReviewPaper.TFrame")
            self.review_split = workspace_panel
            self.review_form = form
            self.divider_start = None
            self.field_viewport = ReviewFormViewport(form, classic_mode=self.classic_review)
            self.field_viewport.pack(fill="both", expand=True)
            workspace_panel.add(form, weight=0)
            self.review_scan_panel = ttk.Frame(workspace_panel)
            workspace_panel.add(self.review_scan_panel, weight=1)
            self.apply_field_position()
            workspace_panel.bind("<Configure>", self.restore_form_width)
            form.bind("<Configure>", self.restore_form_width)
            workspace_panel.bind("<ButtonPress-1>", self.begin_divider_drag)
            workspace_panel.bind("<ButtonRelease-1>", lambda _: self.run(self.save_form_width))
        else:
            self.review_scan_panel = self.scan_tab
        self.review_tabs.bind("<<NotebookTabChanged>>", self.change_review_view)
        self.thumbnail_drag_hint = ttk.Label(
            self.thumbnail_tab, text="Drag a page onto another thumbnail to move it."
        )
        thumbnail_canvas = tk.Canvas(
            self.thumbnail_tab, height=270, highlightthickness=0,
            background=classic.PAPER if self.classic_review else REVIEW_PAPER,
        )
        scrollbar = ttk.Scrollbar(
            self.thumbnail_tab, orient="vertical", command=thumbnail_canvas.yview
        )
        scrollbar.pack(side="right", fill="y")
        thumbnail_canvas.pack(side="left", fill="both", expand=True)
        thumbnail_canvas.configure(yscrollcommand=scrollbar.set)
        self.thumbnail_grid = ttk.Frame(thumbnail_canvas, padding=0 if self.classic_review else 8,
                                        style="ClassicPaper.TFrame" if self.classic_review else "TFrame")
        thumbnail_window = thumbnail_canvas.create_window(
            0, 0, window=self.thumbnail_grid, anchor="nw"
        )
        thumbnail_canvas.bind(
            "<Configure>",
            lambda event: thumbnail_canvas.itemconfigure(
                thumbnail_window, width=event.width
            ),
        )
        self.thumbnail_grid.bind(
            "<Configure>",
            lambda _: thumbnail_canvas.configure(
                scrollregion=thumbnail_canvas.bbox("all")
            ),
        )
        if self.classic_review:
            thumbnail_canvas.bind("<Configure>", self.resize_classic_thumbnails, add="+")
        for column in range(self.review_preferences.thumbnail_columns):
            self.thumbnail_grid.columnconfigure(column, weight=1)
        self.thumbnail_hint = ttk.Label(
            self.thumbnail_grid, text="Open a batch to see its thumbnails."
        )
        self.thumbnail_hint.grid(row=0, column=0, columnspan=self.review_preferences.thumbnail_columns, sticky="w")
        self.thumbnail_menu = tk.Menu(self.thumbnail_tab, tearoff=False)
        self.thumbnail_menu.add_command(label="Split before this page")
        self.thumbnail_menu.add_command(label="Merge with previous document")
        self.scan_viewport = ttk.Frame(self.review_scan_panel)
        self.scan_viewport.pack(fill="both", expand=True)
        self.ruler_hint = ttk.Label(self.scan_viewport, text="Click/drag or use Up/Down to move the ruler.")
        self.ruler_hint.grid(row=0, column=0, columnspan=2, sticky="w")
        self.ruler_hint.grid_remove()
        self.preview = tk.Canvas(
            self.scan_viewport, height=270,
            background=classic.SCAN_BED if self.classic_review else REVIEW_SCAN_BED, highlightthickness=0,
        )
        xscroll = ttk.Scrollbar(self.scan_viewport, orient="horizontal", command=self.preview.xview)
        yscroll = ttk.Scrollbar(self.scan_viewport, orient="vertical", command=self.preview.yview)
        self.preview.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
        self.scan_viewport.rowconfigure(1, weight=1)
        self.scan_viewport.columnconfigure(0, weight=1)
        self.preview.grid(row=1, column=0, sticky="nsew")
        xscroll.grid(row=2, column=0, sticky="ew")
        yscroll.grid(row=1, column=1, sticky="ns")
        self.preview.bind("<Configure>", lambda _: self.draw_document())
        self.preview.bind("<Button-1>", self.focus_scan_preview)
        self.preview.tag_bind("sticky-note", "<Button-1>", self.open_sticky_note)
        self.preview.bind("<B1-Motion>", self.drag_scan_preview)
        self.preview.bind("<ButtonRelease-1>", self.finish_highlight)
        self.preview.bind("<Escape>", lambda _: self.stop_highlight_drawing())
        self.preview.bind("<Up>", lambda _: self.nudge_reading_ruler(-1))
        self.preview.bind("<Down>", lambda _: self.nudge_reading_ruler(1))
        self.preview.bind("<F5>", lambda _: self.jump_tiff_frame())
        self.preview.bind("<F8>", lambda _: self.jump_tiff_frame(last=True))
        self.page_controls = (self.review_toolbar.group(order=1) if self.classic_review and self.legacy
                              else ttk.Frame(self.review_scan_panel))
        self.page_label = ttk.Label(self.page_controls)
        if not self.classic_review:
            self.page_label.pack(side="left")
        self.split_button = ttk.Button(
            self.page_controls,
            text="Split before this page",
            command=lambda: self.run(self.split_document),
        )
        self.merge_button = ttk.Button(
            self.page_controls, text="Merge with previous document", state="disabled",
            command=lambda: self.run(self.merge_document),
        )
        self.delete_button = ttk.Button(
            self.page_controls, text="Delete document", state="disabled",
            command=lambda: self.run(self.toggle_deleted),
        )
        if self.legacy:
            self.split_button.pack(side="left", padx=4)
            self.merge_button.pack(side="left")
            self.delete_button.pack(side="left", padx=(4, 0))
            if self.classic_review:
                self.classic_page_tools = {}
                for button, icon in ((self.split_button, "split"), (self.merge_button, "merge"),
                                     (self.delete_button, "delete")):
                    self.review_toolbar.label_tool(button, self.review_text(button.cget("text")), icon=icon)
                for control, icon, caption in ((self.organize_pages_button, "organize", "Paginazione"),
                                               (self.sticky_note_button, "note", ""),
                                               (self.highlight_button, "highlight", ""),
                                               (self.erase_highlight_button, "erase-highlight", "")):
                    button = ttk.Button(self.page_controls, text=caption, state="disabled",
                                        command=control.invoke)
                    button.pack(side="left", padx=(4, 0))
                    self.review_toolbar.label_tool(button, self.review_text(control.cget("text")),
                                                   icon=icon, caption=bool(caption))
                    self.classic_page_tools[control] = button

        if self.stacked_review:
            editor = self.field_viewport.editor
        else:
            editor = ttk.Frame(self.scan_tab, padding=(0, 14, 0, 0))
            editor.pack(side="bottom", fill="x", before=self.scan_viewport)
        # Feedback stays visible in either view, including a failed pause/export.
        feedback = ttk.Frame(review)
        feedback.pack(side="bottom", fill="x", before=self.review_tabs)
        self.import_status = ttk.Label(feedback, wraplength=700)
        editor_style = ("ClassicPaper.TFrame" if self.classic_review
                        else "ReviewPaper.TFrame" if self.stacked_review else "TFrame")
        self.single_editor = ttk.Frame(editor, style=editor_style)
        self.single_editor.pack(fill="x")
        self.multi_editor = ttk.Frame(editor, style=editor_style)
        ttk.Label(
            self.single_editor, text="Reference number", style="Section.TLabel"
        ).pack(anchor="w")
        self.entry_help = ttk.Label(self.single_editor)
        self.entry_help.pack(anchor="w", pady=(2, 7))
        field = ttk.Frame(self.single_editor)
        field.pack(fill="x")
        self.entry = ttk.Entry(
            field, width=18, textvariable=self.value, font=("Segoe UI", 12)
        )
        self.entry.pack(side="left", ipady=3)
        self.entry.bind("<Return>", lambda _: self.run(self.confirm))
        self.confirm_button = ttk.Button(
            field, text="Confirm reference", command=lambda: self.run(self.confirm)
        )
        self.confirm_button.pack(side="left", padx=(8, 0))
        self.approve_missing_button = ttk.Button(field, text="Approve as missing",
                                                  command=lambda: self.run(self.approve_missing))
        self.ocr_candidate_row = ttk.Frame(self.single_editor)
        ttk.Label(self.ocr_candidate_row, text="OCR candidates").pack(side="left")
        self.ocr_candidates = ttk.Combobox(
            self.ocr_candidate_row, width=24, state="readonly"
        )
        self.ocr_candidates.pack(side="left", padx=(8, 0))
        self.ocr_candidates.bind("<<ComboboxSelected>>", self.pick_ocr_candidate)
        self.ocr_history_button = ttk.Button(
            feedback, text="Correction history", command=self.show_ocr_correction_history
        )
        self.note = ttk.Label(feedback, wraplength=800)
        self.field_message = ttk.Label(feedback, wraplength=800)

        strip_style = ("ClassicStrip.TLabel" if self.classic_review
                       else "ReviewStrip.TLabel" if self.stacked_review else "TLabel")
        self.scan_status = ttk.Label(frame, padding=(4, 1) if self.classic_review else (0, 4, 0, 0),
                                     style=strip_style)
        self.scan_status.pack(side="bottom", fill="x", before=content)
        footer = ttk.Frame(frame, style=frame_style)
        if not self.classic_review:
            footer.pack(side="bottom", fill="x", before=content)
            ttk.Separator(frame).pack(side="bottom", fill="x",
                                     pady=(0, 4 if self.stacked_review else 12), before=content)
        self.summary = ttk.Label(footer, style=strip_style)
        self.summary.pack(side="left")
        self.finish_button = ttk.Button(
            footer, text="Complete batch", command=lambda: self.run(self.finish)
        )
        self.finish_button.pack(side="right")
        self.pause_button = ttk.Button(
            footer, text="Pause batch", command=lambda: self.run(self.pause)
        )
        self.pause_button.pack(side="right", padx=(0, 6))
        if self.legacy:
            self.export_button = ttk.Button(
                footer, text="Export PDFs", command=lambda: self.run(self.export_pdfs)
            )
            self.export_button.pack(side="right", padx=(0, 6))
            self.rerun_ocr_button = ttk.Button(
                footer, text="Rerun OCR", command=self.start_ocr_rerun
            )
            self.rerun_ocr_button.pack(side="right", padx=(0, 6))
        self.exceptions_button = ttk.Button(frame, text="Unresolved documents", command=self.show_exceptions)
        self.previous_exception_button = ttk.Button(
            frame, text="Previous unresolved document", command=lambda: self.run(lambda: self.move_exception(-1)))
        self.next_exception_button = ttk.Button(
            frame, text="Next unresolved document", command=lambda: self.run(lambda: self.move_exception(1)))
        self.create_review_menus()
        self.refresh(batches=initial_batches)
        self.apply_field_font()

    def review_text(self, label):
        return classic.LABELS.get(label, label) if self.classic_review else label

    def create_review_menus(self):
        self.menu_actions = {}
        self.menubar = tk.Menu(self.root)
        self.file_menu = tk.Menu(self.menubar, tearoff=False, postcommand=self.sync_review_menus)
        self.view_menu = tk.Menu(self.menubar, tearoff=False, postcommand=self.sync_view_image_actions)
        self.tools_menu = tk.Menu(self.menubar, tearoff=False, postcommand=self.sync_review_menus)
        self.menubar.add_cascade(label="File", underline=0, menu=self.file_menu)
        self.menubar.add_cascade(label="Visualizza" if self.classic_review else "View",
                                 underline=0, menu=self.view_menu)
        self.menubar.add_cascade(label="Strumenti" if self.classic_review else "Tools",
                                 underline=0, menu=self.tools_menu)
        if self.classic_review:
            help_menu = tk.Menu(self.menubar, tearoff=False)
            help_menu.add_command(label="Comandi da tastiera", command=self.show_classic_shortcuts)
            self.menubar.add_cascade(label="?", menu=help_menu)
        self.root.configure(menu=self.menubar)

        self.review_view = tk.StringVar(master=self.root, value=self.review_tabs.select())
        for label, tab in (("Scan", self.scan_tab), ("Thumbnails", self.thumbnail_tab)):
            self.view_menu.add_radiobutton(label=self.review_text(label), underline=0, variable=self.review_view, value=str(tab),
                                           command=lambda tab=tab: self.review_tabs.select(tab))
        self.view_menu.add_separator()
        for fit in IMAGE_FITS:
            self.view_menu.add_radiobutton(label=self.review_text(fit), variable=self.image_fit_choice, value=fit,
                                           command=lambda fit=fit: self.run(lambda: self.choose_image_fit(fit)))
        self.view_menu.add_separator()
        self.view_menu.add_command(label=self.review_text("Zoom in"), command=self.zoom_in.invoke)
        self.view_menu.add_command(label=self.review_text("Zoom out"), command=self.zoom_out.invoke)
        self.view_menu.add_checkbutton(label=self.review_text("Reading ruler"), variable=self.ruler_visible,
                                       command=self.toggle_reading_ruler)
        if self.classic_review:
            self.view_menu.add_cascade(label="Rotazione", menu=self.rotation_menu)

        def action(menu, label, control):
            # Retain the existing controls as the one action/state source. This
            # also preserves callers that invoke them during fixture acceptance.
            control.pack_forget()
            index = menu.index("end")
            index = 0 if index is None else index + 1
            self.menu_actions[label] = (menu, index, control)
            menu.add_command(label=self.review_text(label), command=lambda: self.invoke_review_menu(label))

        action(self.file_menu, "Open batch", self.open_button)
        if self.legacy:
            action(self.file_menu, "Choose job…", self.job_picker_button)
            action(self.file_menu, "Reopen batch", self.reopen_button)
        self.file_menu.add_separator()
        action(self.file_menu, "Pause batch", self.pause_button)
        action(self.file_menu, "Complete batch", self.finish_button)
        if self.legacy:
            action(self.file_menu, "Export PDFs", self.export_button)
        self.file_menu.add_separator()
        for label, control in (("Import TIFF Folder", self.import_button),
                               ("Import TIFF Files", self.import_files_button),
                               ("Import TIFFs by Barcode", self.barcode_import_button),
                               ("Import TIFFs for Barcode Review", self.barcode_fields_import_button),
                               ("Recognize Barcodes and Import TIFFs", self.recognize_barcodes_button)):
            action(self.file_menu, label, control)
        action(self.tools_menu, "Review preferences…", self.preferences_button)
        self.tools_menu.add_separator()
        action(self.tools_menu, "Unresolved documents…", self.exceptions_button)
        action(self.tools_menu, "Previous unresolved document", self.previous_exception_button)
        action(self.tools_menu, "Next unresolved document", self.next_exception_button)
        self.tools_menu.add_separator()
        self.tools_menu.add_checkbutton(label=self.review_text("Windows OCR for imports"), variable=self.windows_ocr)
        self.ocr_checkbox.pack_forget()
        if self.legacy:
            action(self.tools_menu, "Organize pages…", self.organize_pages_button)
            action(self.tools_menu, "Sticky note…", self.sticky_note_button)
            action(self.tools_menu, "Rectangular highlight", self.highlight_button)
            action(self.tools_menu, "Erase highlight", self.erase_highlight_button)
            action(self.tools_menu, "Rerun OCR", self.rerun_ocr_button)
            action(self.tools_menu, "Batch correction history", self.batch_history_button)

    def sync_review_menus(self):
        for label, (menu, index, control) in self.menu_actions.items():
            # The open/complete captions change with resume, review and error exit.
            caption = control.cget("text") if label in ("Open batch", "Complete batch") else label
            menu.entryconfigure(index, label=self.review_text(caption),
                                state="disabled" if control.instate(("disabled",)) else "normal")
        self.tools_menu.entryconfigure(self.review_text("Windows OCR for imports"),
                                      state="disabled" if self.import_pending else "normal")

    def invoke_review_menu(self, label):
        menu, index, control = self.menu_actions[label]
        self.sync_review_menus()
        if str(menu.entrycget(index, "state")) != "disabled":
            control.invoke()
        self.sync_review_menus()

    def sync_view_image_actions(self):
        fit_state = "disabled" if self.fit_selector.instate(("disabled",)) else "normal"
        for fit in IMAGE_FITS:
            self.view_menu.entryconfigure(self.review_text(fit), state=fit_state)
        for label, control in (("Zoom in", self.zoom_in), ("Zoom out", self.zoom_out),
                               ("Reading ruler", self.ruler_button)):
            self.view_menu.entryconfigure(self.review_text(label),
                                          state="disabled" if control.instate(("disabled",)) else "normal")
        if self.classic_review:
            self.view_menu.entryconfigure("Rotazione", state=fit_state)

    def show_classic_shortcuts(self):
        messagebox.showinfo("Comandi da tastiera",
                            "Invio: conferma il campo o cerca il barcode.\n"
                            "Tab: passa al controllo successivo.\n"
                            "F5 / F8 nel visualizzatore: prima / ultima pagina TIFF.\n"
                            "Maiusc+F10 su una miniatura: apri il menu della pagina.",
                            parent=self.root)

    def change_review_view(self, _=None):
        selected = self.review_tabs.select()
        self.review_view.set(selected)
        if not self.stacked_review:
            thumbnails = selected == str(self.thumbnail_tab)
            queue_visible = str(self.queue_panel) in self.review_content.panes()
            if thumbnails and queue_visible:
                self.queue_width = self.review_content.sashpos(0)
                self.review_content.forget(self.queue_panel)
            elif not thumbnails and not queue_visible:
                self.review_content.insert(0, self.queue_panel, weight=1)
                self.review_content.sashpos(0, self.queue_width)
        self.show_thumbnails()

    def run(self, action):
        try:
            action()
        except WorkflowError as error:
            self.set_note(text=str(error), foreground="#94252f")
            self.show_field_message(error.field_message)
        except sqlite3.Error:
            self.set_note(
                text="Could not access local storage. Try the action again.",
                foreground="#94252f",
            )

    def set_note(self, **options):
        self.note.configure(**options)
        if self.note.cget("text"):
            self.note.pack(anchor="w", pady=(4, 0))
        else:
            self.note.pack_forget()

    def apply_field_font(self):
        # Apply per widget, so another review window keeps its own saved preference
        # until refreshed. Do not rebuild editors or discard their current drafts.
        font = (("Times New Roman", max(9, self.review_preferences.field_font_size - 2))
                if self.classic_review else ("Segoe UI", self.review_preferences.field_font_size))
        family = self.review_preferences.field_font_family
        if family and family in field_font_families(self.root):
            font = (family, font[1])

        def apply(widget):
            if self.classic_review and isinstance(widget, (ttk.Label, ttk.Entry, ttk.Combobox, tk.Entry)):
                widget.configure(font=font)
            elif isinstance(widget, ttk.Label) and widget.cget("style") == "ReviewField.TLabel":
                widget.configure(font=(font[0], max(9, font[1] - 3)))
            elif self.stacked_review and widget.master is self.multi_editor and isinstance(widget, (tk.Entry, ttk.Combobox)):
                widget.configure(font=(font[0], max(9, font[1] - 1)))
            elif (isinstance(widget, (ttk.Label, ttk.Entry, ttk.Combobox, tk.Entry))
                  and not (isinstance(widget, ttk.Label) and widget.cget("style") == "ReviewState.TLabel")):
                widget.configure(font=font)
            for child in widget.winfo_children():
                apply(child)
        for editor in (self.single_editor, self.multi_editor):
            apply(editor)

    def edit_review_preferences(self):
        preferences = ReviewPreferencesDialog(
            self.root, self.review_preferences, show_field_position=self.stacked_review, classic=self.classic_review
        ).result
        self.apply_review_preferences(preferences)

    def choose_image_fit(self, fit=None):
        if fit is None:
            fit = self.fit_selector.get()
        try:
            if fit not in IMAGE_FITS:
                raise WorkflowError("Choose a supported image fit.")
            if fit == self.review_preferences.image_fit and self.manual_zoom is not None:
                self.manual_zoom = None
                self.draw_document()
                self.preview.xview_moveto(0)
                self.preview.yview_moveto(0)
            self.apply_review_preferences(replace(self.review_preferences, image_fit=fit))
        finally:
            self.fit_selector.set(self.image_fit_label())

    def image_fit_label(self):
        return "Manual zoom" if self.manual_zoom is not None else self.review_preferences.image_fit

    def apply_review_preferences(self, preferences):
        previous = self.review_preferences
        if preferences is None or preferences == previous:
            return
        try:
            save_preferences(preferences, classic=self.classic_review)
        except OSError as error:
            raise WorkflowError("Could not save review preferences.") from error
        self.review_preferences = preferences
        if preferences.image_fit != previous.image_fit:
            self.manual_zoom = None
        self.fit_selector.set(self.image_fit_label())
        self.apply_field_font()
        if self.stacked_review and preferences.field_position != previous.field_position:
            self.apply_field_position()
        if (preferences.thumbnail_columns != previous.thumbnail_columns
                or preferences.thumbnail_rows != previous.thumbnail_rows):
            self.clear_thumbnails()
            for column in range(max(previous.thumbnail_columns, preferences.thumbnail_columns)):
                self.thumbnail_grid.columnconfigure(column, weight=int(column < preferences.thumbnail_columns))
            self.thumbnail_hint.grid_configure(columnspan=preferences.thumbnail_columns)
            self.show_thumbnails()
        self.preview.xview_moveto(0)
        self.preview.yview_moveto(0)
        self.draw_document()

    def apply_field_position(self):
        right = self.review_preferences.field_position == "Right"
        self.review_split.insert(0, self.review_scan_panel if right else self.review_form)
        if self.review_preferences.form_width is not None:
            self.review_split.update_idletasks()
            self.restore_form_width()

    def divider_position(self, width):
        return self.review_split.winfo_width() - width if self.review_preferences.field_position == "Right" else width

    def bounded_form_width(self, width):
        # Reserve 270 pixels for the preview, plus space for the divider.
        max_width = max(MIN_FORM_WIDTH, self.review_split.winfo_width() - 276)
        return min(max(width, MIN_FORM_WIDTH), max_width)

    def restore_form_width(self, _event=None):
        if self.divider_start is not None:
            return
        width = self.review_preferences.form_width
        if width is None and self.classic_review:
            width = round(self.review_split.winfo_width() * 0.385)
        if width is not None and self.review_split.winfo_width() >= MIN_FORM_WIDTH + 276:
            position = self.divider_position(self.bounded_form_width(width))
            if self.review_split.sashpos(0) != position:
                self.review_split.sashpos(0, position)

    def begin_divider_drag(self, event):
        self.divider_start = self.review_split.sashpos(0) if str(self.review_split.identify(event.x, event.y)) == "0" else None

    def save_form_width(self):
        start = self.divider_start
        self.divider_start = None
        position = self.review_split.sashpos(0)
        if start is None or position == start:
            return
        width = self.review_split.winfo_width() - position if self.review_preferences.field_position == "Right" else position
        width = self.bounded_form_width(width)
        try:
            save_preferences(replace(load_preferences(classic=self.classic_review), form_width=width),
                             classic=self.classic_review)
        except OSError as error:
            self.review_split.sashpos(0, start)
            raise WorkflowError("Could not save the review divider position.") from error
        self.review_preferences = replace(self.review_preferences, form_width=width)
        self.restore_form_width()

    def update_open_button(self, _=None):
        selection = self.queue.selection()
        state = self.batch_states.get(selection[0]) if selection else None
        self.open_button.configure(
            text={
                "PAUSED": "Resume batch",
                "DONE": "Review batch",
                "EXPORTED": "Review batch",
            }.get(state, "Resume batch" if selection and selection[0] in self.resumable_batches else "Open batch"),
            state="normal" if selection else "disabled",
        )

    def import_folder(self, *, by_barcode=False, barcode_fields=False):
        if self.import_pending is not None:
            return
        folder = filedialog.askdirectory(
            parent=self.root, title="Choose a TIFF folder", mustexist=True
        )
        if not folder:
            return
        barcode_results = None
        if by_barcode:
            barcode_results = filedialog.askopenfilename(
                parent=self.root, title="Choose CodeReader results", initialdir=folder,
                filetypes=(("Text files", "*.txt"), ("All files", "*")),
            )
            if not barcode_results:
                return
        self.begin_import(LegacyWorkspace.import_tiff_folder, folder, barcode_results=barcode_results,
                          barcode_fields=barcode_fields)

    def import_files(self):
        if self.import_pending is not None:
            return
        files = filedialog.askopenfilenames(
            parent=self.root, title="Choose TIFF documents",
            filetypes=(("TIFF documents", "*.tif *.tiff *.TIF *.TIFF"),),
        )
        if files:
            self.begin_import(LegacyWorkspace.import_tiff_files, files)

    def begin_import(self, importer, source, **options):
        self.import_button.configure(state="disabled")
        self.import_files_button.configure(state="disabled")
        self.barcode_import_button.state(("disabled",))
        self.barcode_fields_import_button.state(("disabled",))
        self.recognize_barcodes_button.state(("disabled",))
        self.ocr_checkbox.state(("disabled",))
        steps = ["Importing TIFFs"]
        if options.get("barcode_fields") and not options.get("barcode_results"):
            steps.append("recognizing barcodes")
        if self.windows_ocr.get():
            steps.append("running Windows OCR")
        self.import_status.configure(text=", ".join(steps) + "…")
        self.import_status.pack(anchor="w", pady=(4, 0))
        worker = ThreadPoolExecutor(max_workers=1)
        self.import_pending = worker.submit(importer, source, windows_ocr=self.windows_ocr.get(), **options)
        worker.shutdown(wait=False)
        self.finish_import(self.import_pending)

    def finish_import(self, pending):
        if not pending.done():
            self.root.after(75, self.finish_import, pending)
            return
        self.import_pending = None
        self.import_button.configure(state="normal")
        self.import_files_button.configure(state="normal")
        self.barcode_import_button.state(("!disabled",))
        self.barcode_fields_import_button.state(("!disabled",))
        self.recognize_barcodes_button.state(("!disabled",))
        self.ocr_checkbox.state(("!disabled",))
        try:
            workspace = pending.result()
        except Exception as error:
            self.import_status.configure(text=f"Import failed: {error}. Choose files or a folder to retry.")
            self.import_status.pack(anchor="w", pady=(4, 0))
            return
        # Creation has succeeded. Keep its ID visible even if opening review fails.
        self.import_status.configure(text=f"Imported batch {workspace.batch_id}. Opening review...")

        def open_imported_batch():
            window = tk.Toplevel(self.root)
            try:
                review = ValidationApp(window, workspace, legacy=True)
            except Exception:
                window.destroy()
                raise
            review.run(review.open_batch)
            self.import_status.configure(text=f"Imported batch {workspace.batch_id}. Review is open in a separate window.")

        self.run(open_imported_batch)

    def start_ocr_rerun(self):
        self.rerun_ocr_button.configure(text="Running OCR…", state="disabled")
        worker = ThreadPoolExecutor(max_workers=1)
        self.ocr_rerun_pending = worker.submit(self.workspace.rerun_windows_ocr)
        worker.shutdown(wait=False)
        self.finish_ocr_rerun()

    def finish_ocr_rerun(self):
        pending = self.ocr_rerun_pending
        if not pending.done():
            self.root.after(75, self.finish_ocr_rerun)
            return
        self.ocr_rerun_pending = None
        self.rerun_ocr_button.configure(text="Rerun OCR", state="normal")

        def refresh_ocr_results():
            pending.result()
            record = next((d for d in self.records if d["position"] == self.position), None)
            draft = self.field_draft(record) if record and self.active else {}
            self.refresh("OCR results updated.")
            if self.active:
                self.apply_field_draft(draft)

        self.run(refresh_ocr_results)

    def refresh(self, message="", *, batches=None):
        if batches is None:
            batches = self.workspace.batches()
        names = {
            "READY": "Ready",
            "IN_VALIDATION": "In review",
            "PAUSED": "Paused",
            "DONE": "Done",
            "REVIEW_ERROR": "Review error",
            "EXPORTED": "Exported",
        }
        self.batch_states = {str(b["id"]): b["state"] for b in batches}
        self.resumable_batches = {str(b["id"]) for b in batches if b.get("resumable")}
        wanted = self.queue.selection() or tuple(str(b["id"]) for b in batches[:1])
        for batch in batches:
            key = str(batch["id"])
            values = (batch.get("sql_state", names[batch["state"]]),)
            if self.queue.exists(key):
                self.queue.item(key, values=values)
            else:
                self.queue.insert(
                    "", "end", iid=key, text=f"{key}  {batch['name']}", values=values
                )
        if wanted:
            self.queue.selection_set(wanted)
        self.update_open_button()
        batch = next((b for b in batches if b["id"] == self.batch_id), None)
        batch_context = f"Batch {batch['name']}" if batch else ""
        if batch and batch.get("job"):
            batch_context = f"Job {batch['job']}  ·  {batch_context}"
        self.batch_header.configure(text=batch_context or self.review_description)
        self.root.title(f"Optimo Data Validation — {batch_context}" if batch_context else "Optimo Data Validation")
        self.lookup_fill = bool(batch and batch.get("lookup_fill"))
        self.can_mark_reference_error = bool(batch and batch.get("can_mark_reference_error"))
        self.entry_help.configure(
            text=(
                "Enter one to four digits to look up a reference."
                if batch and batch.get("picker")
                else "Enter the four digits shown on the document."
            )
        )
        self.entry_hint = self.entry_help.cget("text")
        self.records = self.workspace.documents(self.batch_id) if batch else []
        saved_rotations = {key: turns for record in self.records
                           for key, turns in (record.get("page_rotations") or {}).items()}
        if saved_rotations != self.saved_rotations:
            self.saved_rotations = saved_rotations
            self.thumbnail_images.clear()
            self.clear_thumbnails()
        self.active = bool(
            batch and batch["state"] == "IN_VALIDATION" and batch.get("editable", True)
        )
        if not self.active:
            self.thumbnail_drag_hint.pack_forget()
        self.position = self.position or (batch["position"] if batch else None)
        if self.legacy:
            self.ocr_filter.configure(state="readonly" if self.records else "disabled")
            self.batch_history_button.configure(state="normal" if self.records else "disabled")
            self.organize_pages_button.configure(
                state="normal" if self.records and self.can_edit_grouping() else "disabled"
            )
        self.update_document_list()
        self.summary.configure(
            text=(
                f"Batch {self.batch_id}  ·  {batch.get('sql_state', names[batch['state']])}  ·  "
                f"{batch['confirmed']} of {batch['total']} documents reviewed"
                if batch
                else "Select a batch to begin."
            )
        )
        self.pause_button.configure(state="normal" if self.active else "disabled")
        self.finish_button.configure(
            text="Complete with errors" if batch and batch.get("reference_errors") else "Complete batch",
            state=(
                "normal"
                if self.active and batch["total"] == batch["confirmed"]
                else "disabled"
            )
        )
        if self.legacy:
            can_export = batch and batch["state"] == "DONE" and not batch["locked"]
            self.export_button.configure(state="normal" if can_export else "disabled")
            can_reopen = can_export and any(self.has_ocr_mismatch(record) for record in self.records)
            self.reopen_button.configure(state="normal" if can_reopen else "disabled")
            can_rerun = batch and (self.active or not batch["locked"]) and not self.ocr_rerun_pending
            self.rerun_ocr_button.configure(state="normal" if can_rerun else "disabled")
        self.render_record(message)
        self.sync_review_menus()

    @staticmethod
    def reference_missing(record):
        return bool(record and any(field.get('name') == 'REFERENCE' and field.get('ocr_status') in (2, 3)
                                   for field in record.get('fields', [])))

    @staticmethod
    def missing_approved(record):
        return bool(record and any(field.get('name') == 'REFERENCE' and field.get('ocr_status') == 3
                                   and field.get('status') == 0 for field in record.get('fields', [])))

    def update_document_list(self, _=None):
        outcome = self.ocr_filter.get() if self.legacy else "All"
        self.documents.delete(*self.documents.get_children())
        for document in self.records:
            ocr = document.get("ocr_outcome") or ""
            if outcome not in ("All", "Mismatch") and outcome != ocr:
                continue
            mismatch = self.has_ocr_mismatch(document)
            if outcome == "Mismatch" and not mismatch:
                continue
            key = str(document["position"])
            review = "Deleted" if document.get("deleted") else "Confirmed" if document["status"] == 0 else "Pending"
            if document["status"] == 0 and any(field["status"] == -1 for field in document.get("fields", ())):
                review = "Reviewed with error"
            if self.missing_approved(document):
                review = "Reviewed - reference missing"
            elif self.reference_missing(document):
                review = "Reference missing"
            elif mismatch:
                review = "OCR mismatch"
            values = (review,)
            if self.legacy:
                values += (ocr,)
            self.documents.insert(
                "", "end", iid=key, text=f"Document {key}", values=values
            )
        self.select_document_row()
        if self.legacy:
            if self.records and not self.documents.get_children():
                self.no_ocr_matches.pack(anchor="w", pady=(6, 0))
            else:
                self.no_ocr_matches.pack_forget()

    def select_document_row(self):
        key = str(self.position)
        self.documents.selection_set(key if self.documents.exists(key) else ())

    def is_completed_review(self):
        return self.batch_states.get(str(self.batch_id)) in ("DONE", "EXPORTED")

    def has_ocr_mismatch(self, record):
        return (
            record and not self.reference_missing(record) and self.is_completed_review() and record["status"] == 0
            and reference_differs_from_ocr(record)
        )

    def render_record(self, message="", *, scan_file=None):
        record = next((d for d in self.records if d["position"] == self.position), None)
        self.scan = None
        self.ocr_highlight = None
        self.page_count = 0
        preview_error = ""
        paths = self.record_scan_paths(record) if record else ()
        document = (self.batch_id, self.position, paths)
        if document != self.scan_document:
            self.page_index = 0
            self.scan_document = document
        self.scan_pages = self.record_scan_pages(record) if record else []
        self.page_count = len(self.scan_pages)
        if self.scan_pages:
            page_index = min(self.page_index, self.page_count - 1)
            if scan_file is not None:
                page_index = self.first_frame_of_scan(scan_file, default=page_index)
            try:
                self.load_scan_page(page_index)
            except (OSError, EOFError):
                if record.get("image"):
                    preview_error = "Cannot display this TIFF. Check that Pillow and the fixture image are available."
        self.title.configure(
            text=(
                f"Document {self.position} of {len(self.records)}"
                if record
                else "Document review"
            )
        )
        self.value.set(record["value"] if record else "")
        missing = self.reference_missing(record)
        editable = record and self.active and not preview_error and not missing and not record.get("deleted")
        self.entry.configure(state="normal" if editable else "readonly")
        self.confirm_button.configure(state="normal" if editable else "disabled")
        approved = self.missing_approved(record)
        self.entry_help.configure(text="No reference is available. Do not enter an invented number."
                                  if missing else self.entry_hint)
        if missing:
            self.approve_missing_button.pack(side="left", padx=(8, 0))
        else:
            self.approve_missing_button.pack_forget()
        self.approve_missing_button.configure(state="normal" if missing and self.active and not approved
                                              and not preview_error else "disabled")
        fields = record.get("fields", []) if record else []
        self.render_field_rows(fields, editable)
        if self.stacked_review and self.form_document != self.position:
            self.form_document = self.position
            self.field_viewport.canvas.yview_moveto(0)
        self.update_ocr_choices(record, editable)
        if record and record.get("ocr_corrections"):
            self.ocr_history_button.pack(anchor="w", pady=(8, 0),
                                         before=self.note if self.note.winfo_manager() else None)
        else:
            self.ocr_history_button.pack_forget()
        backward = "normal" if record and self.position != self.records[0]["position"] else "disabled"
        forward = "normal" if record and self.position != self.records[-1]["position"] else "disabled"
        self.first_document.configure(state=backward)
        self.previous.configure(state=backward)
        self.next.configure(state=forward)
        self.last_document.configure(state=forward)
        self.first_pending_button.configure(
            state="normal" if self.first_pending_position() is not None else "disabled"
        )
        self.last_edited_button.configure(
            state="normal" if self.active and self.last_edited_position() is not None else "disabled"
        )
        note = preview_error or message
        color = "#94252f" if preview_error else "#245946"
        if not note and self.has_ocr_mismatch(record):
            note = "Confirmed reference differs from the OCR candidates."
            color = "#8b4700"
        if missing and not preview_error:
            note = ("Reviewed with reference missing. The reference is left blank." if approved else
                    "Reference missing. Approve as missing to review it blank, or pause for resolution.")
            color = "#94252f" if not approved else "#245946"
        self.set_note(text=note, foreground=color)
        self.show_field_message("")
        self.update_scan_page_controls()
        self.update_thumbnail_selection()
        self.update_exceptions()
        if (
            record
            and self.is_completed_review()
            and self.show_saved_ocr_reference(record["value"])
        ):
            return
        self.draw_document()

    def exception_target(self, direction):
        positions = [record['position'] for record in self.records if review_issues(record)]
        if direction < 0:
            return next((position for position in reversed(positions)
                         if self.position is None or position < self.position), None)
        return next((position for position in positions if self.position is None or position > self.position), None)

    def update_exceptions(self):
        self.exceptions_button.configure(state='normal' if self.records else 'disabled')
        for direction, button in ((-1, self.previous_exception_button), (1, self.next_exception_button)):
            button.configure(state='normal' if self.exception_target(direction) is not None else 'disabled')
        if self.exceptions_window is not None and self.exceptions_window.winfo_exists():
            self.exceptions_window.refresh()
        self.sync_review_menus()

    def show_exceptions(self):
        if not self.records:
            return
        if self.exceptions_window is None or not self.exceptions_window.winfo_exists():
            self.exceptions_window = ExceptionsWindow(self)
        self.exceptions_window.refresh()
        self.exceptions_window.deiconify()
        self.exceptions_window.lift()
        self.exceptions_window.table.focus_set()

    def open_exception(self, position):
        if not any(record['position'] == position and review_issues(record) for record in self.records):
            self.update_exceptions()
            return
        if position != self.position:
            self.show_document(position)
        self.review_tabs.select(self.scan_tab)
        self.root.lift()
        record = next(record for record in self.records if record['position'] == position)
        pending_field = next((field['id'] for field in record.get('fields', ())
                              if field['status'] == 1 and (field.get('required', True) or field['value'] != '')), None)
        entry = self.field_entries.get(pending_field, self.entry)
        if self.active and self.reference_missing(record) and not self.missing_approved(record):
            entry = self.approve_missing_button
        entry.focus_set()

    def move_exception(self, direction):
        position = self.exception_target(direction)
        if position is not None:
            self.open_exception(position)

    def show_saved_ocr_reference(self, saved_value):
        match = min(
            (
                (page, index)
                for index, (_, value, page, hit) in enumerate(self.ocr_choices)
                if value == saved_value and hit is not None
            ),
            default=None,
        )
        if match is None:
            return False
        self.ocr_candidates.current(match[1])
        return self.pick_ocr_candidate(None)

    def update_ocr_choices(self, record, editable):
        self.ocr_choices = []
        text = ""
        if record:
            can_choose = editable and record.get("ocr_outcome") == "Ambiguous"
            can_preview = not editable and record.get("ocr_locations")
            if "ocr_text" in record or can_choose or can_preview:
                text = document_ocr_text(record)
        if text:
            source = record.get("ocr_image")
            pages = {page: index for index, page in enumerate(self.scan_pages)}
            locations = {}
            for hit in record.get("ocr_locations") or ():
                page = (hit.get("image", source), hit["frame"])
                if page in pages:
                    locations.setdefault(hit["value"], []).append((pages[page], hit))
            for value in reference_candidates(text):
                matches = locations.get(value, ())
                if editable and not matches:
                    self.ocr_choices.append((value, value, None, None))
                for occurrence, (page, hit) in enumerate(matches, 1):
                    label = f"{value} · Page {page + 1}"
                    if len(matches) > 1:
                        label += f" ({occurrence})"
                    self.ocr_choices.append((label, value, page, hit if "box" in hit else None))
        self.ocr_candidates.configure(values=[choice[0] for choice in self.ocr_choices])
        self.ocr_candidates.set("Choose a candidate")
        if self.ocr_choices:
            self.ocr_candidate_row.pack(anchor="w", pady=(8, 0))
        else:
            self.ocr_candidate_row.pack_forget()

    def show_ocr_correction_history(self):
        record = next(d for d in self.records if d["position"] == self.position)
        self.show_correction_history(
            f"Correction history · Document {self.position}", record["ocr_corrections"]
        )

    def show_batch_correction_history(self):
        history = []
        for record in self.records:
            position = record["position"]
            document_id = record["document"]
            label = str(position) if position == document_id else f"{position} (ID {document_id})"
            history.extend(dict(entry, document=label) for entry in record.get("ocr_corrections", ()))
        return self.show_correction_history(
            f"Correction history · Batch {self.batch_id}", history, show_document=True
        )

    def show_correction_history(self, title, history, *, show_document=False):
        window = tk.Toplevel(self.root)
        window.title(title)
        window.transient(self.root)
        window.bind("<Escape>", lambda _: window.destroy())
        content = ttk.Frame(window, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Button(content, text="Close", command=window.destroy).pack(side="bottom", anchor="e", pady=(10, 0))
        if not history:
            ttk.Label(content, text="No corrections recorded for this batch.").pack(anchor="w")
            return window
        columns = (
            ("previous", "Previous reference", 135),
            ("current", "New reference", 115),
            ("corrected_by", "Corrected by", 220),
            ("corrected_utc", "When (UTC)", 165),
        )
        if show_document:
            columns = (("document", "Document", 110), *columns)
        table = ttk.Treeview(
            content,
            columns=tuple(column[0] for column in columns),
            show="headings",
            height=min(8, len(history)),
        )
        for column, label, width in columns:
            table.heading(column, text=label)
            table.column(column, width=width, minwidth=width, anchor="w")
        for entry in history:
            table.insert(
                "", "end", values=tuple(entry.get(column) or "Not recorded" for column, _, _ in columns)
            )
        details = ttk.Frame(content)
        details.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Label(details, text="Reason").pack(anchor="w")
        reason_label = ttk.Label(details, wraplength=620, justify="left")
        reason_label.pack(anchor="w")

        def show_reason(_=None):
            selection = table.selection()
            reason = history[table.index(selection[0])].get("reason") if selection else ""
            reason_label.configure(text=reason or "Not recorded")

        table.bind("<<TreeviewSelect>>", show_reason)
        latest = table.get_children()[-1]
        table.selection_set(latest)
        table.focus(latest)
        table.see(latest)
        show_reason()
        table.pack(side="left", fill="both", expand=True)
        if len(history) > 8:
            scroll = ttk.Scrollbar(content, orient="vertical", command=table.yview)
            scroll.pack(side="right", fill="y")
            table.configure(yscrollcommand=scroll.set)
        table.focus_set()
        return window

    def pick_ocr_candidate(self, _):
        index = self.ocr_candidates.current()
        if index < 0:
            return
        _, value, page, hit = self.ocr_choices[index]
        editable = self.confirm_button.instate(("!disabled",))
        if editable:
            self.value.set(value)
        self.ocr_highlight = None if hit is None else (self.scan_pages[page], hit)
        shown = True
        if page is not None:
            self.review_tabs.select(self.scan_tab)
            shown = self.show_scan_page(page)
            if not shown:
                self.ocr_highlight = None
        else:
            self.draw_document()
        if editable:
            self.entry.focus_set()
        return shown

    def scroll_to_ocr_highlight(self):
        rectangle = self.preview.coords("ocr-highlight")
        if rectangle:
            left, top, right, bottom = rectangle
            _, _, width, height = map(float, self.preview.cget("scrollregion").split())
            self.preview.xview_moveto((left + right - self.preview.winfo_width()) / (2 * width))
            self.preview.yview_moveto((top + bottom - self.preview.winfo_height()) / (2 * height))

    def toggle_reading_ruler(self):
        if self.ruler_visible.get():
            self.ruler_hint.grid()
            self.preview.focus_set()
        else:
            self.ruler_hint.grid_remove()
        self.draw_reading_ruler()

    def focus_scan_preview(self, event):
        # A note opens a dialog and should return focus to the prior field.
        x, y = self.preview.canvasx(event.x), self.preview.canvasy(event.y)
        if self.highlight_drawing:
            self.preview.focus_set()
            self.highlight_start = (x, y)
            return
        if any("sticky-note" in self.preview.gettags(item)
               for item in self.preview.find_overlapping(x, y, x, y)):
            return
        self.preview.focus_set()
        self.move_reading_ruler(event)

    def drag_scan_preview(self, event):
        if not self.highlight_drawing:
            self.move_reading_ruler(event)
        elif self.highlight_start is not None:
            self.preview.delete("highlight-draft")
            self.preview.create_rectangle(*self.highlight_start, self.preview.canvasx(event.x),
                                          self.preview.canvasy(event.y), outline="#b38f00", width=2,
                                          tags=("highlight-draft",))

    def toggle_highlight_drawing(self):
        if self.highlight_drawing:
            self.stop_highlight_drawing()
            return
        self.review_tabs.select(self.scan_tab)
        self.highlight_drawing = True
        self.highlight_focus = self.root.focus_get()
        self.preview.configure(cursor="crosshair")
        self.preview.focus_set()
        self.set_note(text="Drag a rectangle on the scan. It replaces this page's highlight. Press Escape to cancel.",
                      foreground="#36504a")

    def stop_highlight_drawing(self):
        if not self.highlight_drawing:
            return
        self.highlight_drawing = False
        self.highlight_start = None
        self.preview.delete("highlight-draft")
        self.preview.configure(cursor="")
        self.set_note(text="")
        if self.highlight_focus is not None and self.highlight_focus.winfo_exists() \
                and self.highlight_focus.winfo_viewable():
            self.highlight_focus.focus_set()

    def finish_highlight(self, event):
        start, self.highlight_start = self.highlight_start, None
        self.preview.delete("highlight-draft")
        bounds = self.preview.bbox("scan-image")
        if start is None or bounds is None:
            return
        # Keep the part of the drag that lies on the scan, then map it back to unrotated TIFF pixels.
        x0, y0, x1, y1 = bounds
        end = (self.preview.canvasx(event.x), self.preview.canvasy(event.y))
        left, right = (min(max(x, x0), x1) - x0 for x in sorted((start[0], end[0])))
        top, bottom = (min(max(y, y0), y1) - y0 for y in sorted((start[1], end[1])))
        if right - left < 4 or bottom - top < 4:
            return
        turns = self.scan_turns()
        width, height = self.scan.size[::-1] if turns % 2 else self.scan.size
        sx, sy = width / (x1 - x0), height / (y1 - y0)
        shown = (int(left * sx), int(top * sy), min(width, ceil(right * sx)), min(height, ceil(bottom * sy)))
        box = list(rotated_box(shown, (width, height), -turns % 4))
        self.stop_highlight_drawing()
        self.run(lambda: self.save_highlight(box))

    def save_highlight(self, box):
        record = self.records[self.position - 1]
        page = self.scan_pages[self.page_index]
        key = rotation_key(*page)
        self.workspace.save_highlight(self.batch_id, self.position, page, box, record["scan_highlights"].get(key),
                                      document=record["document"])
        if box is None:
            record["scan_highlights"].pop(key)
        else:
            record["scan_highlights"][key] = box
        self.update_scan_page_controls()
        self.draw_document()
        self.set_note(text=f"Highlight {'erased from' if box is None else 'saved to'} the working copy. "
                           "Pause or complete to publish.", foreground="#36504a")

    def scan_turns(self):
        page = self.scan_pages[self.page_index]
        return self.preview_rotations.get(page, self.saved_rotations.get(rotation_key(*page), 0))

    def move_reading_ruler(self, event):
        bounds = self.preview.bbox("scan-image")
        if self.ruler_visible.get() and bounds:
            left, top, right, bottom = bounds
            if left <= self.preview.canvasx(event.x) <= right:
                height = min(self.review_preferences.ruler_height, bottom - top)
                position = (self.preview.canvasy(event.y) - top - height / 2) / max(1, bottom - top - height)
                self.ruler_position = max(0.0, min(1.0, position))
                self.preview.focus_set()
                self.draw_reading_ruler()

    def nudge_reading_ruler(self, direction):
        bounds = self.preview.bbox("scan-image")
        if self.ruler_visible.get() and bounds:
            step = direction * 8 / (bounds[3] - bounds[1])
            self.ruler_position = max(0.0, min(1.0, self.ruler_position + step))
            self.draw_reading_ruler()
            return "break"

    def draw_reading_ruler(self):
        self.preview.delete("reading-ruler")
        bounds = self.preview.bbox("scan-image")
        if not self.ruler_visible.get() or bounds is None:
            return
        left, top, right, bottom = bounds
        height = min(self.review_preferences.ruler_height, bottom - top)
        y = top + (bottom - top - height) * self.ruler_position
        color = RULER_COLORS[self.review_preferences.ruler_color]
        self.preview.create_rectangle(left, y, right, y + height, fill=color, outline="", stipple="gray50",
                                      tags=("reading-ruler",))
        self.preview.tag_raise("ocr-highlight")

    def record_scan_paths(self, record):
        if record.get("images"):
            return tuple(record["images"])
        if record.get("image"):
            return (record["image"],)
        if self.batch_id == 1001 and record["position"] in (1, 2):
            name = "reference.tif" if record["position"] == 1 else "reference-2.tif"
            return (FIXTURE_IMAGES / name,)
        return ()

    def scan_frame_count(self, path):
        if Image is not None:
            try:
                with Image.open(path) as image:
                    return max(1, getattr(image, "n_frames", 1))
            except (OSError, EOFError):
                pass
        return 1

    def record_scan_pages(self, record):
        return document_scan_pages(record, paths=self.record_scan_paths(record))

    def batch_scan_files(self):
        files = {}
        for record in self.records:
            for path in self.record_scan_paths(record):
                files.setdefault(path, record["position"])
        return files

    def current_scan_file_index(self, paths):
        if self.scan is None:
            return None
        path = self.scan_pages[self.page_index][0]
        return paths.index(path) if path in paths else None

    def first_frame_of_scan(self, path, *, default=None):
        return min(
            (index for index, (image, frame) in enumerate(self.scan_pages) if image == path),
            key=lambda index: self.scan_pages[index][1],
            default=default,
        )

    def load_scan_page(self, index):
        if Image is None:
            raise OSError("Pillow is unavailable.")
        path, frame = self.scan_pages[index]
        with Image.open(path) as image:
            image.seek(frame)
            self.scan = image.convert("RGB")
            self.current_image_pages = getattr(image, "n_frames", 1)
        self.page_index = index
        self.preview.xview_moveto(0)
        self.preview.yview_moveto(0)

    def rotate_preview(self, turns):
        if self.scan is None:
            return
        page = self.scan_pages[self.page_index]
        saved = self.saved_rotations.get(rotation_key(*page), 0)
        angle = (self.preview_rotations.get(page, saved) + turns) % 4 if turns else 0
        if angle != saved:
            self.preview_rotations[page] = angle
        else:
            self.preview_rotations.pop(page, None)
        self.preview.xview_moveto(0)
        self.preview.yview_moveto(0)
        self.draw_document()

    def save_page_rotation(self):
        if not self.active or self.scan is None:
            return
        page = self.scan_pages[self.page_index]
        if page not in self.preview_rotations:
            return
        key = rotation_key(*page)
        turns = self.preview_rotations[page]
        self.workspace.save_page_rotation(self.batch_id, self.position, page, turns, self.saved_rotations.get(key, 0))
        if turns:
            self.saved_rotations[key] = turns
        else:
            self.saved_rotations.pop(key, None)
        self.preview_rotations.pop(page)
        self.thumbnail_images.pop(page, None)
        self.clear_thumbnails()
        self.draw_document()
        self.set_note(text="Page rotation saved to the working copy. Pause or complete to publish.",
                            foreground="#36504a")

    def can_edit_grouping(self):
        return self.legacy and self.active and not any(d.get("deleted") for d in self.records)

    def open_sticky_note(self, _=None):
        if not self.legacy or self.scan is None or self.highlight_drawing:
            return
        batch_id, position = self.batch_id, self.position
        record = self.records[position - 1]
        document = record["document"]
        page = self.scan_pages[self.page_index]
        key = rotation_key(*page)
        previous = record.get("scan_notes", {}).get(key, "")
        if not self.active or record.get("deleted"):
            if previous:
                messagebox.showinfo("Sticky note", previous, parent=self.root)
            return "break"

        def save(text):
            self.workspace.save_sticky_note(batch_id, position, page, text, previous, document=document)
            self.records[position - 1]["scan_notes"][key] = text
            self.draw_document()
            self.set_note(text="Sticky note saved to the working copy. Pause or complete to publish.",
                          foreground="#36504a")

        def delete():
            self.workspace.delete_sticky_note(batch_id, position, page, previous, document=document)
            self.records[position - 1]["scan_notes"].pop(key, None)
            self.draw_document()
            self.set_note(text="Sticky note deleted from the working copy. Pause or complete to publish.",
                          foreground="#36504a")

        previous_focus = self.root.focus_get()
        StickyNoteDialog(self.root, previous, save, delete)
        if previous_focus is not None and previous_focus.winfo_exists() and previous_focus.winfo_viewable():
            previous_focus.focus_set()
        return "break"

    def update_scan_page_controls(self):
        record = next((d for d in self.records if d["position"] == self.position), None)
        deleted = bool(record and record.get("deleted"))
        can_group = self.can_edit_grouping() and self.scan is not None
        can_merge = can_group and self.position > 1
        self.merge_button.configure(state="normal" if can_merge else "disabled")
        can_delete = self.legacy and self.active and record is not None
        self.delete_button.configure(text="Restore document" if deleted else "Delete document",
                                     state="normal" if can_delete else "disabled")
        if self.legacy:
            existing_note = self.scan is not None and rotation_key(*self.scan_pages[self.page_index]) in record.get("scan_notes", {})
            can_note = self.scan is not None and ((self.active and not deleted) or existing_note)
            self.sticky_note_button.configure(state="normal" if can_note else "disabled")
            can_highlight = self.scan is not None and self.active and not deleted
            self.highlight_button.configure(state="normal" if can_highlight else "disabled")
            highlighted = can_highlight and rotation_key(*self.scan_pages[self.page_index]) in record["scan_highlights"]
            self.erase_highlight_button.configure(state="normal" if highlighted else "disabled")
            if not can_highlight:
                self.stop_highlight_drawing()
        if self.classic_review and self.legacy:
            for control, button in self.classic_page_tools.items():
                button.configure(state=control.cget("state"))
        elif self.page_count <= 1 and not can_merge and not can_delete:
            self.page_controls.pack_forget()
        else:
            self.page_controls.pack(side="bottom", before=self.scan_viewport, fill="x", pady=(6, 0))
        self.page_label.configure(
            text=f"Page {self.page_index + 1} of {self.page_count}"
        )
        first, last = self.tiff_frame_endpoints()
        self.previous_scan_page.configure(state="normal" if first != self.page_index else "disabled")
        self.next_scan_page.configure(state="normal" if last != self.page_index else "disabled")
        self.first_tiff_frame.configure(state="normal" if first != self.page_index else "disabled")
        self.last_tiff_frame.configure(state="normal" if last != self.page_index else "disabled")
        paths = tuple(self.batch_scan_files())
        current = self.current_scan_file_index(paths)
        self.previous_scan.configure(state="normal" if current is not None and current > 0 else "disabled")
        self.next_scan.configure(
            state="normal" if current is not None and current + 1 < len(paths) else "disabled"
        )
        self.split_button.configure(
            state="normal" if can_group and self.page_index > 0 else "disabled"
        )

    def move_scan_page(self, delta):
        indices = self.current_tiff_indices()
        destination = indices.index(self.page_index) + delta
        if 0 <= destination < len(indices):
            self.show_scan_page(indices[destination])

    def move_scan_file(self, delta):
        files = self.batch_scan_files()
        paths = tuple(files)
        current = self.current_scan_file_index(paths)
        if current is None or not 0 <= current + delta < len(paths):
            return
        path = paths[current + delta]
        position = files[path]
        if position != self.position:
            self.show_document(position, scan_file=path)
        else:
            index = self.first_frame_of_scan(path)
            if index is not None:
                self.show_scan_page(index)

    def current_tiff_indices(self):
        if self.scan is None:
            return [self.page_index]
        path = self.scan_pages[self.page_index][0]
        return sorted(
            (index for index, (image, frame) in enumerate(self.scan_pages) if image == path),
            key=lambda index: self.scan_pages[index][1],
        )

    def tiff_frame_endpoints(self):
        indices = self.current_tiff_indices()
        return indices[0], indices[-1]

    def jump_tiff_frame(self, *, last=False):
        first, end = self.tiff_frame_endpoints()
        destination = end if last else first
        if destination != self.page_index:
            self.show_scan_page(destination)
        return "break"

    def show_scan_page(self, index):
        if not 0 <= index < self.page_count:
            return False
        try:
            self.load_scan_page(index)
        except (OSError, EOFError):
            self.page_label.configure(text=f"Cannot display page {index + 1}.")
            return False
        self.update_scan_page_controls()
        self.update_thumbnail_selection()
        self.draw_document()
        return True

    def update_thumbnail_selection(self):
        self.thumbnail_selection.set(f"{self.position}:{self.page_index}")

    def show_thumbnails(self, _=None):
        if (
            self.review_tabs.select() != str(self.thumbnail_tab)
            or not self.records
            or self.thumbnail_buttons
        ):
            return
        self.thumbnail_hint.grid_remove()
        self.thumbnail_grid.master.yview_moveto(0)
        columns = self.review_preferences.thumbnail_columns
        if self.classic_review:
            width, height = self.classic_tile_size()
            self.last_classic_tile_size = (width, height)
            absolute = 0
            for record in self.records:
                pages = self.record_scan_pages(record) or [(None, 0)]
                for index, (path, frame) in enumerate(pages):
                    photo = self.thumbnail_frame(path, frame, size=(width, height), first=index == 0)
                    row, column = divmod(absolute, columns)
                    position = record["position"]
                    self.add_thumbnail(position, index, photo, row, column,
                                       f"Documento {position} - Pagina {absolute + 1}", len(pages) > 1)
                    absolute += 1
            return
        row = 0
        for record in self.records:
            position = record["position"]
            pages = self.record_scan_pages(record)
            frames = []
            for page in pages:
                photo = self.thumbnail_images.get(page)
                if photo is None:
                    photo = self.thumbnail_frame(*page)
                    if photo:
                        self.thumbnail_images[page] = photo
                frames.append(photo)
            frames = frames or [""]
            heading = ttk.Frame(self.thumbnail_grid)
            heading.grid(row=row, column=0, columnspan=columns, sticky="ew", padx=4,
                         pady=(0 if row == 0 else 10, 2))
            page_label = "page" if len(pages) == 1 else "pages"
            ttk.Label(heading, text=f"Document {position} · {len(pages)} {page_label}").pack(side="left")
            ttk.Separator(heading).pack(side="left", fill="x", expand=True, padx=(8, 0))
            row += 1
            if self.legacy and self.active and len(frames) > 1:
                self.thumbnail_drag_hint.pack(
                    before=self.thumbnail_grid.master,
                    side="bottom",
                    anchor="w",
                    padx=8,
                    pady=(4, 6),
                )
            for index, photo in enumerate(frames):
                self.add_thumbnail(position, index, photo, row + index // columns, index % columns,
                                   f"Doc {position} · Page {index + 1}", len(frames) > 1)
            row += (len(frames) + columns - 1) // columns

    def classic_tile_size(self):
        canvas = self.thumbnail_grid.master
        width = min(480, max(90, canvas.winfo_width() // self.review_preferences.thumbnail_columns - 6))
        height = min(430, max(80, canvas.winfo_height() // self.review_preferences.thumbnail_rows - 25))
        return width, height

    def resize_classic_thumbnails(self, _):
        if self.thumbnail_buttons and self.classic_tile_size() != self.last_classic_tile_size:
            self.clear_thumbnails()
            self.show_thumbnails()

    def add_thumbnail(self, position, index, photo, row, column, label, draggable):
        button = ttk.Radiobutton(
            self.thumbnail_grid, text=label,
            style="ClassicThumbnail.Toolbutton" if self.classic_review else "Toolbutton",
            compound="top", image=photo, variable=self.thumbnail_selection,
            value=f"{position}:{index}",
            command=lambda: self.run(lambda: self.open_thumbnail(position, index)),
        )
        button.preview_image = photo
        gap = 1 if self.classic_review else 4
        button.grid(row=row, column=column, sticky="nsew", padx=gap, pady=gap)
        self.thumbnail_buttons[position, index] = button
        if self.legacy:
            button.bind("<Button-3>", lambda event: self.show_thumbnail_menu(
                event.widget, event.x_root, event.y_root, position, index))
            context_key = "<App>" if button.tk.call("tk", "windowingsystem") == "win32" else "<Menu>"
            for shortcut in ("<Shift-F10>", context_key):
                button.bind(shortcut, lambda event: self.show_thumbnail_menu(
                    event.widget, event.widget.winfo_rootx() + event.widget.winfo_width() // 2,
                    event.widget.winfo_rooty() + event.widget.winfo_height() // 2, position, index))
        if self.legacy and draggable:
            button.bind("<ButtonPress-1>", lambda event: self.begin_thumbnail_drag(event, (position, index)))
            button.bind("<B1-Motion>", self.move_thumbnail_drag)
            button.bind("<ButtonRelease-1>", self.end_thumbnail_drag)

    def show_thumbnail_menu(self, widget, x, y, position, index):
        can_group = self.can_edit_grouping() and bool(widget.preview_image)
        for entry, eligible, action in (
            (0, index > 0, self.split_document),
            (1, position > 1, self.merge_document),
        ):
            self.thumbnail_menu.entryconfigure(
                entry, state="normal" if can_group and eligible else "disabled",
                command=lambda action=action: self.run(
                    lambda: self.run_thumbnail_action(position, index, action)
                ),
            )
        try:
            self.thumbnail_menu.tk_popup(x, y)
        finally:
            self.thumbnail_menu.grab_release()
        if widget.winfo_exists():
            widget.focus_set()  # Escape or a dismissed menu returns focus to the thumbnail.
        return "break"

    def run_thumbnail_action(self, position, index, action):
        if self.can_edit_grouping() and self.open_thumbnail(position, index, show_scan=False):
            action()
            self.focus_selected_thumbnail()

    def focus_selected_thumbnail(self):
        button = self.thumbnail_buttons.get((self.position, self.page_index))
        if button is None:
            return
        canvas = self.thumbnail_grid.master
        canvas.update_idletasks()
        total = max(self.thumbnail_grid.winfo_height(), 1)
        top, bottom = button.winfo_y(), button.winfo_y() + button.winfo_height()
        first, last = (fraction * total for fraction in canvas.yview())
        if top < first or bottom > last:
            canvas.yview_moveto(max(0, min(top, bottom - canvas.winfo_height())) / total)
        button.focus_set()

    def begin_thumbnail_drag(self, event, key):
        event.widget.focus_set()
        self.thumbnail_drag = (key, event.x_root, event.y_root)
        return "break"

    def thumbnail_target(self, event, source):
        x, y = event.x_root, event.y_root
        canvas = self.thumbnail_grid.master
        left, top = canvas.winfo_rootx(), canvas.winfo_rooty()
        if not (
            left <= x < left + canvas.winfo_width()
            and top <= y < top + canvas.winfo_height()
        ):
            return None
        for key, button in self.thumbnail_buttons.items():
            left, top = button.winfo_rootx(), button.winfo_rooty()
            if (
                left <= x < left + button.winfo_width()
                and top <= y < top + button.winfo_height()
            ):
                return key
        return None

    def move_thumbnail_drag(self, event):
        if self.thumbnail_drag and self.active:
            source, x, y = self.thumbnail_drag
            moved = abs(event.x_root - x) + abs(event.y_root - y) >= 6
            target = self.thumbnail_target(event, source) if moved else None
            self.highlight_thumbnail_target(target if target != source else None)
        return "break"

    def highlight_thumbnail_target(self, key):
        if self.thumbnail_drop_target is not None:
            self.thumbnail_buttons[self.thumbnail_drop_target].state(("!pressed",))
        self.thumbnail_drop_target = key
        if key is not None:
            self.thumbnail_buttons[key].state(("pressed",))

    def end_thumbnail_drag(self, event):
        if self.thumbnail_drag:
            source, x, y = self.thumbnail_drag
            target = self.thumbnail_target(event, source)
            moved = abs(event.x_root - x) + abs(event.y_root - y) >= 6
            self.thumbnail_drag = None
            self.highlight_thumbnail_target(None)
            if target == source and not moved:
                event.widget.invoke()
            elif self.active and moved and target is not None and target != source:
                self.run(lambda: self.reorder_thumbnail(source, target))
        return "break"

    def reorder_thumbnail(self, source, target):
        position, start = source
        destination, end = target
        record = next(
            document for document in self.records if document["position"] == position
        )
        displayed = self.scan_pages[self.page_index] if self.scan_pages else None
        if position != destination or record.get("page_group"):
            groups = [self.page_keys(document) for document in self.records]
            previous_groups = self.workspace.snapshot["batch"]["grouping"]
            source_pages = groups[position - 1]
            if position != destination and len(source_pages) <= 1:
                raise WorkflowError("Each document must keep at least one page.")
            groups[destination - 1].insert(end, source_pages.pop(start))
            self.records = self.workspace.regroup_pages(
                self.batch_id, groups, previous_groups
            )
        else:
            previous = record.get("page_order")
            order = list(previous or range(len(self.record_scan_pages(record))))
            order.insert(end, order.pop(start))
            record["page_order"] = self.workspace.reorder_pages(
                self.batch_id, position, order, previous
            )
        current = next(
            document
            for document in self.records
            if document["position"] == self.position
        )
        self.scan_document = (
            self.batch_id,
            self.position,
            self.record_scan_paths(current),
        )
        self.scan_pages = self.record_scan_pages(current)
        self.page_count = len(self.scan_pages)
        self.update_ocr_choices(current, self.confirm_button.instate(("!disabled",)))
        self.update_barcode_candidates(current.get("fields", []))
        if self.barcode_candidates is not None:
            self.apply_field_font()
        self.update_exceptions()
        index = (
            self.scan_pages.index(displayed)
            if displayed in self.scan_pages
            else min(self.page_index, self.page_count - 1)
        )
        self.show_scan_page(index)
        self.update_thumbnail_selection()
        self.clear_thumbnails()
        self.show_thumbnails()
        self.set_note(
            text="Page order saved to the working copy. Pause or complete to publish.",
            foreground="#245946",
        )

    def page_keys(self, record):
        if record.get("page_group"):
            return list(record["page_group"])
        keys = [
            f"{scan}:{frame}"
            for scan, path in zip(record["scan_ids"], record["images"], strict=True)
            for frame in range(self.scan_frame_count(path))
        ]
        return order_pages(keys, record.get("page_order"))

    def organize_pages(self):
        if not self.records or not self.can_edit_grouping():
            return
        documents = [
            (record["document"], self.page_keys(record), self.record_scan_pages(record))
            for record in self.records
        ]
        current = documents[self.position - 1][1]
        selected_page = current[self.page_index]
        snapshot = self.workspace.snapshot or self.workspace.request("read")
        previous_groups = snapshot["batch"]["grouping"]
        self.page_organization = PageOrganization(
            self.root, documents, selected_page, self.thumbnail_frame,
            lambda order, pages: self.save_page_organization(order, pages, previous_groups),
        )

    def save_page_organization(self, document_order, groups, previous_groups):
        current = self.records[self.position - 1]
        draft = self.field_draft(current)
        displayed = self.scan_pages[self.page_index]
        self.records = self.workspace.regroup_pages(
            self.batch_id, groups, previous_groups, document_order=document_order
        )
        self.position = document_order.index(current["document"]) + 1
        self.page_index = 0
        self.clear_thumbnails()
        self.refresh("Page order saved to the working copy. Pause or complete to publish.")
        if displayed in self.scan_pages:
            self.show_scan_page(self.scan_pages.index(displayed))
        self.apply_field_draft(draft)
        self.show_thumbnails()

    def split_document(self):
        if (
            self.split_button.instate(("disabled",))
            or not self.active
            or self.page_index == 0
        ):
            return
        source = next(
            record for record in self.records if record["position"] == self.position
        )
        draft = self.field_draft(source)
        groups = [self.page_keys(record) for record in self.records]
        position = self.workspace.split_document(
            self.batch_id,
            self.position,
            self.page_index,
            groups,
            self.workspace.snapshot["batch"]["grouping"],
        )
        if draft:
            self.document_drafts[source["document"]] = self.document_field_draft(source, draft)
        self.position = position
        self.clear_thumbnails()
        self.refresh("Document split. Review and confirm the new document fields.")
        self.apply_field_draft(draft)
        self.show_thumbnails()

    def merge_document(self):
        if self.merge_button.instate(("disabled",)) or not self.active:
            return
        previous, source = self.records[self.position - 2:self.position]
        grouping = self.workspace.snapshot["batch"]["grouping"]
        page = self.scan_pages[self.page_index]
        if not messagebox.askyesno(
            "Merge with previous document",
            f"Append document {source['position']} to document {previous['position']}? "
            "The previous document keeps its fields. "
            "Unsaved document fields on the appended document will be cleared.",
            parent=self.root,
        ):
            return
        draft = self.field_draft(source)
        document_draft = self.document_field_draft(source, draft)
        shared_draft = {key: value for key, value in draft.items() if key not in document_draft}
        self.workspace.merge_document(self.batch_id, source["position"], grouping)
        self.document_drafts.pop(source["document"], None)
        destination_draft = self.document_drafts.pop(previous["document"], {})
        self.position = previous["position"]
        self.clear_thumbnails()
        self.refresh("Documents merged in the working copy. Pause or complete to publish.")
        self.show_scan_page(self.scan_pages.index(page))
        self.apply_field_draft(destination_draft | shared_draft)
        self.show_thumbnails()

    def toggle_deleted(self):
        if self.delete_button.instate(("disabled",)) or not self.active:
            return
        record = next(d for d in self.records if d["position"] == self.position)
        restore = bool(record.get("deleted"))
        prompt = (f"Restore document {self.position}? Its saved values stay and its fields use the job’s review defaults." if restore else
                  f"Delete document {self.position}? It stays in the batch, is skipped for completion and PDF export, "
                  "and can be restored. Unsaved document fields will be cleared.")
        if not messagebox.askyesno("Restore document" if restore else "Delete document", prompt, parent=self.root):
            return
        draft = self.field_draft(record)
        shared_draft = {key: value for key, value in draft.items()
                        if key not in self.document_field_draft(record, draft)}
        self.workspace.set_document_deleted(self.batch_id, self.position, record["document"], not restore)
        self.document_drafts.pop(record["document"], None)
        self.refresh("Document restored for review." if restore else
                     "Document deleted in the working copy. Pause or complete to publish.")
        self.apply_field_draft(shared_draft)

    def field_draft(self, record):
        inputs = self.field_inputs or {0: self.value}
        saved = (
            {field["id"]: field["value"] for field in record["fields"]}
            if self.field_inputs
            else {0: record["value"]}
        )
        return {
            key: value.get()
            for key, value in inputs.items()
            if value.get() != saved[key]
        }

    def apply_field_draft(self, draft):
        inputs = self.field_inputs or {0: self.value}
        for key, value in draft.items():
            if key in inputs:
                inputs[key].set(value)
        if self.refresh_dependent_choices:
            self.refresh_dependent_choices()

    def document_field_draft(self, record, draft):
        if not self.field_inputs:
            return draft
        return {field["id"]: draft[field["id"]] for field in record.get("fields", ())
                if not field.get("batch_field") and field["id"] in draft}

    def clear_thumbnails(self):
        for widget in self.thumbnail_grid.winfo_children():
            if widget is not self.thumbnail_hint:
                widget.destroy()
        self.thumbnail_buttons.clear()
        self.thumbnail_hint.grid()
        self.thumbnail_drag_hint.pack_forget()

    def thumbnail_frame(self, path, frame, *, size=None, first=False):
        if path and Image is not None:
            try:
                with Image.open(path) as source:
                    source.seek(frame)
                    preview = rotate_image(source.convert("RGB"), self.saved_rotations.get(rotation_key(path, frame), 0))
                    width, height = size or (112, 96)
                    inset = 4 if size and first else 0
                    preview.thumbnail((width - inset, height - inset), Image.Resampling.LANCZOS)
                tile = Image.new("RGB", (width, height), classic.SCAN_BED if size else "#e5ebea")
                tile.paste(preview, ((width - preview.width) // 2, (height - preview.height) // 2))
                if size and first:
                    ImageDraw.Draw(tile).rectangle((0, 0, width - 1, height - 1), outline="#db1717", width=2)
                return ImageTk.PhotoImage(tile, master=self.root)
            except (OSError, EOFError):
                pass
        return ""

    def open_thumbnail(self, position, index, *, show_scan=True):
        try:
            if position != self.position:
                self.show_document(position)
            available = self.scan is not None if index == self.page_index else self.show_scan_page(index)
            if show_scan:
                self.review_tabs.select(self.scan_tab)
            return available
        finally:
            self.update_thumbnail_selection()

    def render_field_rows(self, fields, editable):
        if self.stacked_review:
            self.multi_editor.unbind("<Configure>")
        for widget in self.multi_editor.winfo_children():
            widget.destroy()
        self.field_inputs.clear()
        self.field_buttons.clear()
        self.field_entries.clear()
        self.confirmable_fields.clear()
        self.refresh_dependent_choices = None
        self.barcode_candidates = None
        self.barcode_choices = []
        self.barcode_status = None
        self.setright_targets = {field["id"]: field.get("setright_targets") or () for field in fields}
        self.lookup_targets = {field["id"]: tuple(field["lookup_targets"]) for field in fields if field.get("lookup_targets")}
        self.lookup_field_id = (
            next((f["id"] for f in fields if f["name"] == "REFERENCE"), None)
            if self.lookup_fill
            else None
        )
        if len(fields) < 2:
            self.multi_editor.pack_forget()
            self.single_editor.pack(fill="x")
            return
        self.single_editor.pack_forget()
        if self.stacked_review:
            self.multi_editor.pack(fill="x")
            self.multi_editor.columnconfigure(0, weight=1)
        else:
            self.multi_editor.pack(fill="x")
            self.multi_editor.columnconfigure(1, weight=1)
        heading = "Review fields" if any(field.get("batch_field") for field in fields) else "Document fields"
        if not self.classic_review and (not self.stacked_review or any(field.get("batch_field") for field in fields)):
            ttk.Label(
                self.multi_editor, text=heading,
                style="ReviewField.TLabel" if self.stacked_review else "Section.TLabel",
            ).grid(row=0, column=0, columnspan=2 if self.stacked_review else 4, sticky="w")
        if self.can_mark_reference_error and editable:
            self.reference_error_button = ttk.Button(
                self.multi_editor, text="Mark lookup error", command=lambda: self.run(self.mark_reference_error)
            )
            self.reference_error_button.grid(row=0, column=1 if self.stacked_review else 3,
                                             sticky="e", pady=(0, 6))
        list_entries = {}
        compact_labels = []
        compact_states = []
        dependent = None
        if self.classic_review and self.customer_review:
            fields = sorted(fields, key=lambda field: field["name"] == "REFERENCE")
        for row, field in enumerate(fields, start=1):
            label_row = 2 * row - 1 if self.stacked_review else row
            control_row = label_row + 1 if self.stacked_review else row
            entry_column = 0 if self.stacked_review else 1
            field_id = field["id"]
            value = tk.StringVar(value=field["value"])
            label = field["label"] or field["name"]
            optional = not field.get("required", True)
            if self.classic_review:
                if self.customer_review:
                    label = classic.CORRESPONDENCE_FIELDS.get(field["name"], label)
            elif optional and not self.stacked_review:
                label += " (optional)"
            elif not optional and self.stacked_review:
                label += " *"
            if field.get("batch_field") and not self.classic_review:
                label += " (shared batch)"
            if field.get("barcode_target") and not self.classic_review:
                label += " (12 or 20 digits)"
            if field.get("date_format") and not self.classic_review:
                label += f" ({field['date_format'].upper()})"
            if field.get("text_max_length") and not self.stacked_review:
                label += f" (max. {field['text_max_length']})"
            if field.get("number_format") and not self.classic_review:
                number = field["number_format"]
                if number["decimals"]:
                    label += f" (e.g. 1{number['separator']}2)"
                elif number.get("fixed_length"):
                    suffix = " · zero-padded" if number["zero_pad"] else ""
                    label += f" ({number['fixed_length']} digits{suffix})"
            label_style = ("ClassicField.TLabel" if self.classic_review
                           else "ReviewField.TLabel" if self.stacked_review else "TLabel")
            label_widget = ttk.Label(self.multi_editor, text=label, style=label_style)
            label_widget.grid(
                row=label_row, column=0, sticky="ew", padx=(0, 4),
                pady=(2, 0) if self.classic_review else 0 if self.stacked_review else 3,
            )
            status = "Blank" if optional and field["value"] == "" else (
                {0: "Confirmed", -1: "Lookup error"}.get(field["status"], "Pending")
            )
            if field.get("options") or field.get("dependent_list"):
                options = field.get("options") or ()
                choices = ("", *options) if optional else options
                combobox_style = "ReviewField.TCombobox" if self.stacked_review else "TCombobox"
                if self.classic_review:
                    combobox_style = ("ClassicPending.TCombobox" if editable and status == "Pending"
                                      else "ClassicField.TCombobox")
                entry = ttk.Combobox(
                    self.multi_editor, textvariable=value, values=choices,
                    width=12, state="readonly" if editable else "disabled",
                    style=combobox_style,
                )
                list_entries[field_id] = entry
            elif self.stacked_review:
                if self.classic_review:
                    pending, ink, muted, border, focus = classic.PENDING, "#171717", "#ffffff", "#cccccc", "#808080"
                else:
                    pending, ink, muted, border, focus = REVIEW_PENDING, "#1e3043", "#eef2f6", "#9aabb9", "#25767e"
                entry = tk.Entry(
                    self.multi_editor, textvariable=value, width=1,
                    state="normal" if editable else "readonly",
                    background=pending if editable and status == "Pending" else "#ffffff",
                    readonlybackground=muted, foreground=ink,
                    selectbackground="#25767e", selectforeground="#ffffff",
                    relief="flat", borderwidth=0, highlightthickness=1,
                    highlightbackground=border, highlightcolor=focus,
                )
            else:
                entry = ttk.Entry(
                    self.multi_editor, textvariable=value, width=12,
                    state="normal" if editable else "readonly",
                )
            control_padding = (0, 3) if self.classic_review else (0, 1) if self.stacked_review else 3
            entry.grid(row=control_row, column=entry_column, columnspan=2 if self.stacked_review else 1,
                       sticky="ew", pady=control_padding)
            for sequence in ("<Return>", "<KP_Enter>"):
                entry.bind(sequence, lambda _, key=field_id: self.confirm_field_from_entry(key))
            status_label = ttk.Label(
                self.multi_editor, text=status,
                style="ReviewState.TLabel" if self.stacked_review else "TLabel",
            )
            if field.get("barcode_target"):
                self.barcode_status = status_label
            if self.stacked_review:
                if not self.classic_review or status == "Lookup error" or field.get("dependent_list"):
                    status_label.grid(row=label_row, column=1, sticky="e", padx=(4, 0))
                    compact_states.append(status_label)
                compact_labels.append(label_widget)
                entry.bind("<FocusIn>", self.field_viewport.reveal_focused_field)
            else:
                status_label.grid(row=control_row, column=2, sticky="w", padx=8)
                action = ("Find and fill" if field_id == self.lookup_field_id
                          else "Find customer" if field_id in self.lookup_targets else "Confirm")
                button = ttk.Button(
                    self.multi_editor, text=action, state="normal" if editable else "disabled",
                    command=lambda key=field_id: self.run(lambda: self.confirm_field(key)),
                )
                button.grid(row=control_row, column=3, sticky="e", pady=control_padding)
                self.field_buttons[field_id] = button
            if editable:
                self.confirmable_fields.add(field_id)
            self.field_inputs[field_id] = value
            self.field_entries[field_id] = entry
            if field.get("dependent_list"):
                dependent = field, status_label
        self.update_barcode_candidates(fields)
        self.apply_field_font()
        if self.stacked_review:
            def wrap_labels(event):
                state_width = max((widget.winfo_reqwidth() for widget in compact_states), default=0)
                width = max(80, event.width - state_width - 8)
                for label_widget in compact_labels:
                    if int(label_widget.cget("wraplength") or 0) != width:
                        label_widget.configure(wraplength=width)

            self.multi_editor.bind("<Configure>", wrap_labels)
            for widget in (self.multi_editor, *self.multi_editor.winfo_children()):
                widget.bind("<MouseWheel>", self.field_viewport.scroll)
        if dependent:
            child, status_label = dependent
            rule = child["dependent_list"]
            parent_id = rule["parent_id"]
            parent = next(field for field in fields if field["id"] == parent_id)
            child_id = child["id"]
            child_entry = list_entries[child_id]
            child_button = self.field_buttons.get(child_id)
            parent_input, child_input = self.field_inputs[parent_id], self.field_inputs[child_id]

            def refresh_choices(_=None):
                parent_value = parent_input.get()
                choices = rule["choices"].get(parent_value, ())
                confirmed_parent = parent["status"] == 0 and parent["value"] == parent_value
                if editable and child_input.get() not in choices:
                    child_input.set("")
                child_entry.configure(values=choices, state="readonly" if editable and choices else "disabled")
                can_confirm = bool(editable and choices and confirmed_parent)
                if can_confirm:
                    self.confirmable_fields.add(child_id)
                else:
                    self.confirmable_fields.discard(child_id)
                if child_button is not None:
                    child_button.configure(state="normal" if can_confirm else "disabled")
                if editable and not confirmed_parent:
                    status = "Confirm parent first" if choices else "Choose a parent value"
                else:
                    status = "Confirmed" if child["status"] == 0 and child_input.get() == child["value"] else "Pending"
                status_label.configure(text=status)

            self.refresh_dependent_choices = refresh_choices
            list_entries[parent_id].bind("<<ComboboxSelected>>", refresh_choices)
            child_entry.bind("<<ComboboxSelected>>", refresh_choices)
            refresh_choices()

    def confirm_field_from_entry(self, field_id):
        self.run(lambda: self.confirm_field(field_id))
        return "break"

    def update_barcode_candidates(self, fields):
        if self.barcode_candidates is not None:
            self.barcode_candidates.master.destroy()
            self.barcode_candidates = None
        self.barcode_choices = []
        field = next((field for field in fields if field.get("barcode_target")), None)
        if not field:
            return
        observed = field.get("ocr_value", "")
        conflict = "|" in observed
        if self.barcode_status is not None and field["status"] == 1:
            if not field.get("required", True) and not field["value"]:
                status = "Blank"
            else:
                status = "Check scan" if conflict else "Pending"
            self.barcode_status.configure(text=status)
        if not conflict and field["value"]:
            return
        page_indices = {(str(path), frame): index for index, (path, frame) in enumerate(self.scan_pages)}
        locations = self.records[self.position - 1].get("barcode_locations") or ()
        codes = set(observed.split("|"))
        self.barcode_choices = sorted({
            (hit["value"], page_indices[(hit["image"], hit["frame"])])
            for hit in locations
            if hit["value"] in codes and (hit["image"], hit["frame"]) in page_indices
        }, key=lambda choice: (choice[1], choice[0]))
        if not self.barcode_choices:
            return
        chooser = ttk.Frame(self.multi_editor)
        chooser.grid(row=2 * len(fields) + 1 if self.stacked_review else len(fields) + 1,
                     column=0, columnspan=2 if self.stacked_review else 4, sticky="ew", pady=4)
        chooser.columnconfigure(0, weight=1)
        ttk.Label(chooser, text="Barcode candidates — select to view source page").grid(sticky="w")
        self.barcode_candidates = ttk.Combobox(
            chooser, state="readonly", width=24,
            values=[f"{value} · Page {page + 1}" for value, page in self.barcode_choices])
        self.barcode_candidates.grid(sticky="ew")
        field_id = field["id"]
        self.barcode_candidates.bind(
            "<<ComboboxSelected>>",
            lambda _: self.pick_barcode_candidate(field_id, field_id in self.confirmable_fields))

    def pick_barcode_candidate(self, field_id, editable):
        index = self.barcode_candidates.current()
        if not 0 <= index < len(self.barcode_choices):
            return
        value, page = self.barcode_choices[index]
        if editable:
            self.field_inputs[field_id].set(value)
        self.review_tabs.select(self.scan_tab)
        self.show_scan_page(page)

    def confirm_field(self, field_id):
        if field_id not in self.confirmable_fields:
            return
        fills_row = field_id == self.lookup_field_id
        # A customer lookup overwrites its mapped fields; other unsaved drafts stay.
        filled = self.lookup_targets.get(field_id, ())
        drafts = (
            {}
            if fills_row
            else {
                key: value.get()
                for key, value in self.field_inputs.items()
                if key != field_id and key not in filled
            }
        )
        value = self.field_inputs[field_id].get()
        targets = list(self.setright_targets[field_id]) if value else []
        record = next(record for record in self.records if record['position'] == self.position)
        definition = next(field for field in record['fields'] if field['id'] == field_id)
        derived_target = definition.get('barcode_target')
        if derived_target:
            targets.append(derived_target)
        options = {"field_id": field_id}
        if targets:
            options["setright_drafts"] = {key: drafts[key] for key in targets if key != field_id and key != derived_target}
        saved, field_message = self.confirm_value(value, **options)
        if not saved:
            (self.field_buttons or self.field_entries)[field_id].focus_set()
            return
        self.refresh(
            "Reference and box code saved to the working copy."
            if fills_row
            else "Customer fields filled from the lookup and saved to the working copy."
            if filled and value
            else "Complete barcode saved; review and confirm the derived barcode."
            if derived_target
            else "Field saved to the working copy. Pause or complete to publish."
        )
        self.show_field_message(field_message or "")
        self.apply_field_draft({key: value for key, value in drafts.items() if key not in targets})
        (self.field_buttons or self.field_entries)[field_id].focus_set()

    def show_field_message(self, message):
        self.field_message.configure(text=message)
        if message:
            self.field_message.pack(anchor="w", pady=(4, 0))
        else:
            self.field_message.pack_forget()

    def update_scan_status(self, page, zoom=None):
        document = f"{self.position}/{len(self.records)}" if self.position is not None and self.records else "—"
        image = frame = "—"
        if page is not None:
            path, index = page
            paths = tuple(self.batch_scan_files())
            if path in paths:
                image = f"{paths.index(path) + 1}/{len(paths)}"
            frame = f"{index + 1}/{self.current_image_pages}"
        percent = f"{zoom:.0%}" if zoom is not None else "—"
        if self.classic_review:
            status = f"Documento {document}     Immagine {image}     Pagina {frame}     ({percent})"
        else:
            status = f"Document {document}  ·  Image {image}  ·  Page {frame}  ·  Zoom {percent}"
        self.scan_status.configure(text=status)

    def change_zoom(self, factor):
        if self.rendered_zoom is None:
            return
        left, right = self.preview.xview()
        top, bottom = self.preview.yview()
        self.manual_zoom = self.rendered_zoom * factor
        self.fit_selector.set(self.image_fit_label())
        self.draw_document()
        new_left, new_right = self.preview.xview()
        new_top, new_bottom = self.preview.yview()
        self.preview.xview_moveto((left + right - (new_right - new_left)) / 2)
        self.preview.yview_moveto((top + bottom - (new_bottom - new_top)) / 2)

    def draw_document(self):
        self.preview.delete("all")
        self.highlight_start = None
        self.scan_preview = None
        self.rendered_zoom = None
        w, h = self.preview.winfo_width(), self.preview.winfo_height()
        page = self.scan_pages[self.page_index] if self.scan is not None else None
        saved = self.saved_rotations.get(rotation_key(*page), 0) if page else 0
        turns = self.preview_rotations.get(page, saved)
        self.rotate_button.configure(state="normal" if self.scan is not None else "disabled")
        for control in self.rotation_buttons:
            control.configure(state="normal" if self.scan is not None else "disabled")
        self.fit_selector.configure(state="readonly" if self.scan is not None else "disabled")
        self.ruler_button.configure(state="normal" if self.scan is not None else "disabled")
        available = self.scan is not None and w > 32 and h > 24
        for control in (self.fit_width, self.fit_height, self.zoom_in, self.zoom_out):
            control.configure(state="normal" if available else "disabled")
        self.rotation_menu.entryconfigure("Reset rotation", state="normal" if turns else "disabled")
        if self.legacy:
            self.rotation_menu.entryconfigure("Save page rotation",
                                              state="normal" if self.active and turns != saved else "disabled")
        if not available:
            self.sync_view_image_actions()
            self.preview.configure(scrollregion=(0, 0, w, h))
            self.update_scan_status(page)
        if not self.records or self.position is None:
            self.preview.create_text(
                w / 2,
                h / 2,
                text="Open a batch to see its documents.",
                fill="#36504a",
                font=("Segoe UI", 12),
            )
            return
        if available:
            fitted = rotate_image(self.scan, turns) if turns else self.scan.copy()
            image_width, image_height = fitted.size
            fit = self.review_preferences.image_fit
            padding_x, padding_y = (1, 1) if self.classic_review else (16, 12)
            fit_zoom = min(
                1,
                (w - 2 * padding_x) / image_width if fit != "Fit height" else 1,
                (h - 2 * padding_y) / image_height if fit != "Fit width" else 1,
            )
            max_zoom = min(4, (MAX_PREVIEW_PIXELS / (image_width * image_height)) ** 0.5)
            min_zoom = min(0.05, fit_zoom, max_zoom)
            zoom = min(max_zoom, max(min_zoom, self.manual_zoom or fit_zoom))
            self.rendered_zoom = zoom
            self.zoom_in.configure(state="normal" if zoom < max_zoom else "disabled")
            self.zoom_out.configure(state="normal" if zoom > min_zoom else "disabled")
            self.sync_view_image_actions()
            size = (max(1, round(image_width * zoom)), max(1, round(image_height * zoom)))
            if fitted.size != size:
                fitted = fitted.resize(size, Image.Resampling.LANCZOS)
            box = self.records[self.position - 1].get("scan_highlights", {}).get(rotation_key(*page))
            if box:
                left, top, right, bottom = rotated_box(box, self.scan.size, turns)
                sx, sy = fitted.width / image_width, fitted.height / image_height
                fitted = highlight_image(fitted, (int(left * sx), int(top * sy), ceil(right * sx), ceil(bottom * sy)))
            self.update_scan_status(page, min(fitted.width / image_width, fitted.height / image_height))
            content_width = max(w, fitted.width + 2 * padding_x)
            content_height = max(h, fitted.height + 2 * padding_y)
            x = (content_width - fitted.width) // 2
            y = padding_y if fit == "Fit width" and self.manual_zoom is None else (content_height - fitted.height) // 2
            self.preview.configure(scrollregion=(0, 0, content_width, content_height))
            self.scan_preview = ImageTk.PhotoImage(fitted, master=self.root)
            self.preview.create_image(x, y, anchor="nw", image=self.scan_preview, tags=("scan-image",))
            self.draw_reading_ruler()
            if self.ocr_highlight:
                page, hit = self.ocr_highlight
                if page == self.scan_pages[self.page_index] and self.scan.size == (hit["width"], hit["height"]):
                    source_box = hit["box"]
                    left, top, right, bottom = rotated_box(source_box, self.scan.size, turns)
                    padding = (source_box[3] - source_box[1]) / 5
                    sx, sy = fitted.width / image_width, fitted.height / image_height
                    self.preview.create_rectangle(
                        x + max(0, left - padding) * sx,
                        y + max(0, top - padding) * sy,
                        x + min(image_width, right + padding) * sx,
                        y + min(image_height, bottom + padding) * sy,
                        outline="#ae5100", width=3, tags=("ocr-highlight",),
                    )
                    self.scroll_to_ocr_highlight()
            if self.legacy and rotation_key(*page) in self.records[self.position - 1].get("scan_notes", {}):
                label = self.preview.create_text(x + 10, y + 8, text="Sticky note", anchor="nw",
                                                 fill="#382f17", tags=("sticky-note",))
                left, top, right, bottom = self.preview.bbox(label)
                background = self.preview.create_rectangle(left - 4, top - 2, right + 4, bottom + 2,
                                                           outline="#a17b38", fill="#fff0bf", tags=("sticky-note",))
                self.preview.tag_lower(background, label)
            return
        record = next(d for d in self.records if d["position"] == self.position)
        if record.get("image"):
            self.preview.create_text(
                w / 2,
                h / 2,
                text="TIFF preview unavailable.",
                fill="#36504a",
                font=("Segoe UI", 12),
            )
            return
        paper_w, paper_h = min(w - 32, 428), min(h - 24, 410)
        if paper_w < 220 or paper_h < 110:
            return
        x, y = (w - paper_w) / 2, (h - paper_h) / 2
        self.preview.create_rectangle(
            x, y, x + paper_w, y + paper_h, fill="#fcfbf5", outline="#b8c4bd"
        )
        self.preview.create_text(
            x + 22,
            y + 19,
            anchor="nw",
            text="Reference sheet",
            fill="#182f2a",
            font=("Segoe UI", 16, "bold"),
        )
        self.preview.create_text(
            x + 22,
            y + 52,
            anchor="nw",
            text=f'Synthetic document {record["position"]}',
            fill="#465650",
            font=("Segoe UI", 10),
        )
        self.preview.create_line(
            x + 22, y + 79, x + paper_w - 22, y + 79, fill="#bac5bf"
        )
        if paper_h > 165:
            self.preview.create_text(
                x + 22,
                y + 103,
                anchor="nw",
                text="Reference number",
                fill="#465650",
                font=("Segoe UI", 10),
            )
        self.preview.create_text(
            x + 22,
            y + (131 if paper_h > 165 else 85),
            anchor="nw",
            text=record["scanned_reference"],
            fill="#182f2a",
            font=("Consolas", 24, "bold"),
        )

    def open_batch(self):
        selection = self.queue.selection()
        if not selection:
            return
        batch_id = int(selection[0])
        if self.batch_states[selection[0]] not in ("DONE", "EXPORTED"):
            if not self.acquire_review(self.workspace.open_batch, batch_id):
                return
        self.show_batch(batch_id)

    def open_job_picker(self):
        from datavalidation_app.batch_picker import BatchPicker

        if self.job_picker_window is not None and self.job_picker_window.winfo_exists():
            self.job_picker_window.lift()
            self.job_picker_window.focus_set()
            return
        self.job_picker_window = tk.Toplevel(self.root)
        BatchPicker(self.job_picker_window, lambda workspace: open_picked_review(
            self.root, workspace, classic_review=self.classic_review)).pack(
            fill="both", expand=True)

    def show_batch(self, batch_id):
        self.document_drafts.clear()
        self.last_edited_document = None
        self.clear_thumbnails()
        self.thumbnail_images.clear()
        if self.legacy or batch_id != self.batch_id:
            self.preview_rotations.clear()
        self.review_tabs.select(self.scan_tab)
        self.batch_id, self.position = batch_id, None
        self.refresh()
        if self.active and self.field_entries:
            next(iter((self.field_buttons or self.field_entries).values())).focus_set()
        elif self.active:
            self.entry.focus_set()
            self.entry.selection_range(0, "end")

    def pick_document(self, _):
        selection = self.documents.selection()
        if selection and int(selection[0]) != self.position:
            self.run(lambda: self.show_document(int(selection[0])))

    def reopen_batch(self):
        if self.reopen_button.instate(("disabled",)):
            return
        mismatches = [record["position"] for record in self.records if self.has_ocr_mismatch(record)]
        if not self.acquire_review(self.workspace.reopen_batch, self.batch_id):
            return
        self.last_edited_document = None
        if self.position not in mismatches:
            self.position = mismatches[0]
        if self.ocr_filter.get() == "Mismatch":
            self.ocr_filter.current(0)
        self.review_tabs.select(self.scan_tab)
        self.refresh("Batch reopened. Confirm the correction, then complete the batch.")
        self.entry.focus_set()

    def acquire_review(self, acquire, batch_id):
        try:
            acquire(batch_id)
        except AssignedReviewerRequired as error:
            dialog = ReviewLoginDialog(self.root, {'id': batch_id, 'assignee': error.assignee})
            if dialog.result is None:
                return False
            username, password = dialog.result
            dialog.result = None
            acquire(batch_id, review_login={'username': username, 'password': password})
        return True

    def show_document(self, position, *, scan_file=None):
        shared_draft = {}
        if self.active:
            self.workspace.select_document(self.batch_id, position)
            if self.position is not None and self.position != position:
                record = next(
                    document
                    for document in self.records
                    if document["position"] == self.position
                )
                draft = self.field_draft(record)
                document_draft = self.document_field_draft(record, draft)
                self.document_drafts[record.get("document", self.position)] = document_draft
                shared_draft = {key: value for key, value in draft.items() if key not in document_draft}
        self.position = position
        self.select_document_row()
        self.render_record(scan_file=scan_file)
        if self.active:
            record = next(
                document
                for document in self.records
                if document["position"] == position
            )
            draft = self.document_drafts.pop(record.get("document", position), {})
            self.apply_field_draft(draft | shared_draft)

    def move(self, delta):
        self.show_document(self.position + delta)

    def first_pending_position(self):
        return next((record["position"] for record in self.records if record["status"] == 1), None)

    def go_to_first_pending(self):
        position = self.first_pending_position()
        # Reopening the current document would rebuild its field inputs.
        if position is not None and position != self.position:
            self.show_document(position)

    def remember_edit(self):
        document = next(record for record in self.records if record["position"] == self.position)
        self.last_edited_document = document.get("document", self.position)

    def last_edited_position(self):
        return next((record["position"] for record in self.records
                     if record.get("document", record["position"]) == self.last_edited_document), None)

    def go_to_last_edited(self):
        position = self.last_edited_position()
        if self.active and position is not None and position != self.position:
            self.show_document(position)

    def confirm(self):
        if self.confirm_button.instate(("!disabled",)):
            saved, field_message = self.confirm_value(self.value.get())
            if not saved:
                self.entry.focus_set()
                return
            message = (
                "Reference saved to the working copy. Pause or complete to publish."
                if self.legacy
                else "Reference confirmed and saved."
            )
            self.refresh(message)
            self.show_field_message(field_message or "")

    def confirm_value(self, value, **options):
        saved, result = self.confirm_with_ocr_reason(value, **options)
        if not saved:
            return False, ""
        if isinstance(result, list):
            dialog_options = {"classic": True} if self.classic_review else {}
            selected = LookupDialog(self.root, value, result, **dialog_options).result
            if selected is None:
                self.set_note(
                    text="Lookup canceled. No changes saved.", foreground="#36504a"
                )
                return False, ""
            chosen = next(row for row in result if row["code"] == selected)
            saved, result = self.confirm_with_ocr_reason(
                value,
                selection=selected,
                selection_box=chosen.get("box_code"),
                selection_version=chosen.get("version"),
                **options,
            )
        if saved:
            self.remember_edit()
        return saved, result

    def confirm_with_ocr_reason(self, value, **options):
        try:
            return True, self.workspace.confirm(self.batch_id, self.position, value, **options)
        except CorrectionReasonRequired:
            reason = simpledialog.askstring(
                "OCR correction reason",
                "Enter a reason for the OCR correction (up to 255 characters).",
                parent=self.root,
            )
            if reason is None:
                self.set_note(text="Correction canceled. Reference unchanged.", foreground="#36504a")
                return False, ""
            return True, self.workspace.confirm(
                self.batch_id, self.position, value, correction_reason=reason, **options
            )

    def pause(self):
        self.workspace.pause(self.batch_id)
        self.last_edited_document = None
        if self.legacy:
            self.preview_rotations.clear()
        self.document_drafts.clear()
        self.refresh("Batch paused. Confirmed references are saved.")

    def approve_missing(self):
        if self.approve_missing_button.instate(('disabled',)):
            return
        self.workspace.approve_missing(self.batch_id, self.position)
        self.remember_edit()
        record = next(document for document in self.records if document['position'] == self.position)
        self.document_drafts.pop(record.get('document', self.position), None)
        self.refresh('Reviewed with reference missing. The reference is left blank.')

    def finish(self):
        result = self.workspace.finish(self.batch_id)
        self.last_edited_document = None
        if self.legacy:
            self.preview_rotations.clear()
        self.document_drafts.clear()
        message = "Batch complete. All document reviews are saved."
        if result and result.get("with_errors"):
            message = f"Review published with errors. Batch moved to {result['sql_state']}."
        self.refresh(message)

    def mark_reference_error(self):
        if not self.active or not self.can_mark_reference_error:
            return
        value = self.field_inputs[self.lookup_field_id].get()
        drafts = {key: field.get() for key, field in self.field_inputs.items() if key != self.lookup_field_id}
        self.workspace.mark_reference_error(self.batch_id, self.position, value)
        self.remember_edit()
        self.refresh("Lookup error saved. Review the remaining fields before completing the batch.")
        self.apply_field_draft(drafts)

    def export_pdfs(self):
        destination = export_batch(self.workspace)
        self.refresh(
            f"Batch exported. PDFs and export log are in the local legacy-pdf/{destination.name} folder."
        )


def open_picked_review(parent, workspace, *, classic_review=False):
    window = tk.Toplevel(parent)
    try:
        app = ValidationApp(window, workspace, legacy=True, classic_review=classic_review)
        app.show_batch(workspace.batch_id)
    except WorkflowError:
        window.destroy()
        workspace.pause(workspace.batch_id)
        raise
    return app
