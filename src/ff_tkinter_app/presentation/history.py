"""Display the selected user's measurements and choose a baseline."""

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..application.ports import HistoryLoaded


class HistoryWindow:
    def __init__(self, parent: tk.Tk, history: HistoryLoaded,
                 on_set_baseline: Callable[[str, str], None], on_close: Callable[[], None]):
        self.user_id = history.user_id
        self.window = tk.Toplevel(parent)
        self.window.title("測定履歴")
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", on_close)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)
        self.busy = False
        self.baseline = history.baseline_measurement_id

        content = ttk.Frame(self.window, padding=12)
        content.grid(sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        self.rows = ttk.Treeview(
            content, columns=("captured_at", "baseline"), show="headings",
            selectmode="browse", height=8,
        )
        self.rows.heading("captured_at", text="撮影日時")
        self.rows.heading("baseline", text="基準表情")
        self.rows.column("captured_at", width=240)
        self.rows.column("baseline", width=76, anchor=tk.CENTER, stretch=False)
        self.rows.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(content, orient=tk.VERTICAL, command=self.rows.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.rows.configure(yscrollcommand=scrollbar.set)

        self.set_baseline_button = ttk.Button(
            content, text="基準表情に設定",
            command=lambda: on_set_baseline(self.user_id, self.rows.selection()[0]),
        )
        self.set_baseline_button.grid(row=1, column=0, sticky="e", pady=(8, 0))
        self.rows.bind("<<TreeviewSelect>>", lambda _: self.set_busy(self.busy))
        self.show_history(history)

    def show_history(self, history: HistoryLoaded):
        self.rows.delete(*self.rows.get_children())
        self.baseline = history.baseline_measurement_id
        for row in history.measurements:
            self.rows.insert(
                "", "end", iid=row.measurement_id,
                values=(row.captured_at.astimezone().isoformat(sep=" ", timespec="seconds"),
                        "基準" if row.measurement_id == self.baseline else ""),
            )
        if history.measurements:
            newest = history.measurements[0].measurement_id
            self.rows.selection_set(newest)
            self.rows.focus(newest)
        self.set_busy(self.busy)
        self.window.lift()

    def set_busy(self, busy: bool):
        self.busy = busy
        selected = self.rows.selection()
        enabled = not busy and selected and selected[0] != self.baseline
        self.set_baseline_button.state(["!disabled" if enabled else "disabled"])

    def mark_baseline(self, measurement_id: str):
        if self.baseline is not None:
            self.rows.set(self.baseline, "baseline", "")
        self.baseline = measurement_id
        self.rows.set(measurement_id, "baseline", "基準")
        self.set_busy(self.busy)
