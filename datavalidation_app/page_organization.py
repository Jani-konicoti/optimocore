"""Stage page and document moves before applying them to the working batch."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from datavalidation_app.store import WorkflowError


class PageOrganization(tk.Toplevel):
    def __init__(self, parent, documents, selected_page, preview, save):
        super().__init__(parent)
        self.title("Organize pages")
        self.transient(parent)
        self.preview_page = preview
        self.save_order = save
        self.scans = {}
        content = ttk.Frame(self, padding=12)
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(content, show="tree", selectmode="browse", height=13)
        self.tree.column("#0", width=300)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(content, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        side = ttk.Frame(content, padding=(12, 0, 0, 0))
        side.grid(row=0, column=2, sticky="n")
        self.preview = ttk.Label(side, anchor="center")
        self.preview.pack(fill="x", pady=(0, 10))
        self.up = ttk.Button(side, text="Move up", command=lambda: self.move(-1))
        self.down = ttk.Button(side, text="Move down", command=lambda: self.move(1))
        self.up.pack(fill="x", pady=(0, 4))
        self.down.pack(fill="x", pady=(0, 10))
        ttk.Label(side, text="Destination document").pack(anchor="w")
        self.destination = ttk.Combobox(side, state="readonly", width=18)
        self.destination.pack(fill="x", pady=(2, 4))
        self.transfer = ttk.Button(side, text="Move page", command=self.move_to_document)
        self.transfer.pack(fill="x")

        self.feedback = ttk.Label(content, wraplength=420)
        self.feedback.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        footer = ttk.Frame(content)
        footer.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        ttk.Button(footer, text="Cancel", command=self.destroy).pack(side="right")
        self.save_button = ttk.Button(footer, text="Save order", command=self.save)
        self.save_button.pack(side="right", padx=(0, 6))
        self.bind("<Escape>", lambda _: self.destroy())
        self.tree.bind("<<TreeviewSelect>>", self.sync_selection)
        self.destination.bind("<<ComboboxSelected>>", lambda _: self.transfer.state(("!disabled",)))

        for position, (document_id, keys, pages) in enumerate(documents, 1):
            group = f"document-{document_id}"
            self.tree.insert("", "end", iid=group, text=f"Document {position}", open=True)
            for key, (path, frame) in zip(keys, pages, strict=True):
                self.scans[key] = (path, frame)
                self.tree.insert(group, "end", iid=key, text=f"{Path(path).name} · Frame {frame + 1}")
        self.original_order = self.order()
        self.select(selected_page or self.tree.get_children()[0])
        self.tree.focus_set()
        self.wait_visibility()
        self.grab_set()

    def order(self):
        groups = self.tree.get_children()
        return [int(group.removeprefix("document-")) for group in groups], [
            list(self.tree.get_children(group)) for group in groups
        ]

    def select(self, item):
        self.tree.selection_set(item)
        self.tree.focus(item)
        self.tree.see(item)
        self.sync_selection()

    def sync_selection(self, _=None):
        selection = self.tree.selection()
        if not selection:
            return
        item, = selection
        parent = self.tree.parent(item)
        index = self.tree.index(item)
        siblings = self.tree.get_children(parent)
        self.up.configure(state="normal" if index else "disabled")
        self.down.configure(state="normal" if index + 1 < len(siblings) else "disabled")
        self.destinations = [group for group in self.tree.get_children() if group != parent]
        self.destination.configure(
            values=[self.tree.item(group, "text") for group in self.destinations],
            state="readonly" if parent and len(siblings) > 1 and self.destinations else "disabled",
        )
        self.destination.set("")
        self.transfer.state(("disabled",))
        self.photo = self.preview_page(*self.scans[item]) if parent else ""
        self.preview.configure(image=self.photo, text="" if self.photo else "Select a page to preview")
        self.save_button.configure(state="normal" if self.order() != self.original_order else "disabled")

    def move(self, step):
        item, = self.tree.selection()
        self.tree.move(item, self.tree.parent(item), self.tree.index(item) + step)
        self.select(item)

    def move_to_document(self):
        item, = self.tree.selection()
        self.tree.move(item, self.destinations[self.destination.current()], "end")
        self.select(item)

    def save(self):
        try:
            self.save_order(*self.order())
        except WorkflowError as error:
            self.feedback.configure(text=str(error))
        else:
            self.destroy()
