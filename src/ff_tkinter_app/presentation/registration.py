"""Registration form whose input remains available after a failed request."""

import tkinter as tk
from tkinter import ttk


class RegistrationWindow:
    def __init__(self, parent, on_submit, on_existing, on_close):
        self.window = tk.Toplevel(parent)
        self.window.title("利用者を登録")
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", on_close)
        content = ttk.Frame(self.window, padding=12)
        content.grid()
        self.name = tk.StringVar(master=self.window)
        self.message = tk.StringVar(master=self.window)
        self.duplicate = False
        ttk.Label(content, text="表示名").grid(row=0, column=0, sticky="w")
        self.entry = ttk.Entry(content, textvariable=self.name, width=36)
        self.entry.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        ttk.Label(content, textvariable=self.message, wraplength=330).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=8,
        )
        self.existing = ttk.Button(content, text="既存の利用者を使う", command=on_existing)
        self.existing.grid(row=2, column=0, padx=(0, 8))
        self.cancel = ttk.Button(content, text="キャンセル", command=on_close)
        self.cancel.grid(row=2, column=1, padx=(0, 8))
        self.submit = ttk.Button(content, text="登録", command=lambda: on_submit(self.name.get(), self.duplicate))
        self.submit.grid(row=2, column=2)
        self.name_trace = self.name.trace_add("write", self._name_changed)
        self.existing.grid_remove()
        self.window.bind("<Return>", lambda _: self.submit.invoke())
        self.entry.focus_set()

    def destroy(self):
        self.name.trace_remove("write", self.name_trace)
        self.window.destroy()

    def _name_changed(self, *_args):
        self.show_issue("")

    def show_issue(self, message, duplicate=False):
        self.message.set(message)
        self.duplicate = duplicate
        self.submit.configure(text="別の利用者として登録" if duplicate else "登録")
        if duplicate:
            self.existing.grid()
        else:
            self.existing.grid_remove()

    def set_busy(self, busy):
        for control in (self.entry, self.existing, self.cancel, self.submit):
            control.state(["disabled" if busy else "!disabled"])
