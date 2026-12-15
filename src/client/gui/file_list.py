import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from client.gui.formatting import format_modified, parse_modified
from client.gui.widgets import SectionFrame, apply_treeview_style, bind_treeview_theme

MB = 1024 * 1024
COLUMNS = ("name", "size", "modified")


class FileListView:
    def __init__(self, parent, on_select=None):
        self.files = []
        self.total_size_mb = 0
        self.total_number = 0
        self.sort_column = "modified"
        self.sort_reverse = True

        section = SectionFrame(parent, "Файлы на сервере")
        section.pack(fill="both", expand=True, padx=10, pady=5)
        frame = section.body

        style_name = apply_treeview_style(frame)
        self.tree = ttk.Treeview(frame, columns=COLUMNS, show="headings", style=style_name)
        bind_treeview_theme(self.tree, style_name)
        for column, title, width in (("name", "Имя файла", 300),
                                     ("size", "Размер", 100),
                                     ("modified", "Изменен", 150)):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width)

        scrollbar = ctk.CTkScrollbar(frame, orientation="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        if on_select:
            self.tree.bind("<<TreeviewSelect>>", on_select)

    def selected_filename(self):
        selected = self.tree.selection()
        if not selected:
            return None
        return self.tree.set(selected[0], "name")

    def find(self, filename):
        return next((f for f in self.files if f["name"] == filename), None)

    def set_files(self, files):
        self.files = files
        self.refresh()

    def refresh(self):
        self.clear()
        self.total_number = 0
        self.total_size_mb = 0

        for file in self.files:
            size_mb = file["size"] / MB
            self.tree.insert("", tk.END, values=(
                file["name"], f"{size_mb:.2f} MB", format_modified(file.get("modified", ""))
            ))
            self.total_number += 1
            self.total_size_mb += size_mb

        self.sort(self.sort_column, self.sort_reverse)

    def clear(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

    def reset_totals(self):
        self.total_number = 0
        self.total_size_mb = 0

    def sort(self, column, reverse=None):
        self.sort_reverse = (not self.sort_reverse) if reverse is None else reverse
        self.sort_column = column

        items = [(self.tree.set(item, column), item) for item in self.tree.get_children("")]
        items.sort(key=lambda x: self._sort_key(column, x[0]), reverse=self.sort_reverse)

        for index, (_, item) in enumerate(items):
            self.tree.move(item, "", index)

    @staticmethod
    def _sort_key(column, value):
        if column == "name":
            return value.lower()
        if column == "size":
            return float(value.split()[0]) if value and "MB" in value else 0
        return parse_modified(value)
