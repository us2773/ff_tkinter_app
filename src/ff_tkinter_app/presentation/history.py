"""Display the selected user's measurements and choose a baseline."""

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..application.ports import HistoryLoaded


class HistoryWindow:
    def __init__(self, parent: tk.Tk, history: HistoryLoaded,
                 on_set_baseline: Callable[[str, str], None], on_close: Callable[[], None],
                 on_compare=None, on_compare_pair=None):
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
        self.compare_button = ttk.Button(content, text="前回・基準との比較",
            command=lambda: on_compare(self.user_id, self.rows.selection()[0]))
        self.compare_button.grid(row=2, column=0, sticky="e", pady=4)
        ttk.Label(content, text="任意比較：比較元を選択（比較先は上の選択行）").grid(row=3, column=0, sticky="w")
        self.reference = ttk.Combobox(content, state="readonly", width=48)
        self.reference.grid(row=4, column=0, sticky="ew")
        self.method = ttk.Combobox(content, state="readonly", values=("前回として比較", "基準として比較"))
        self.method.current(0)
        self.method.grid(row=5, column=0, sticky="w")
        self.pair_button = ttk.Button(content, text="選択した2測定を比較", command=lambda:
            on_compare_pair(self.user_id, self.reference_ids[self.reference.current()],
                            self.rows.selection()[0], self.method.current()))
        self.pair_button.grid(row=6, column=0, sticky="e")
        self.reference.bind("<<ComboboxSelected>>", lambda _: self.set_busy(self.busy))
        self.rows.bind("<<TreeviewSelect>>", lambda _: self.set_busy(self.busy))
        self.show_history(history)

    def show_history(self, history: HistoryLoaded):
        self.rows.delete(*self.rows.get_children())
        self.baseline = history.baseline_measurement_id
        self.reference_ids = [row.measurement_id for row in history.measurements]
        self.reference.configure(values=[f"{row.captured_at.astimezone().isoformat()} | {row.measurement_id}"
                                         for row in history.measurements])
        if self.reference_ids:
            self.reference.current(0)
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
        self.compare_button.state(["!disabled" if not busy and selected else "disabled"])
        index = self.reference.current()
        pair_ready = not busy and selected and index >= 0 and self.reference_ids[index] != selected[0]
        self.pair_button.state(["!disabled" if pair_ready else "disabled"])
        self.reference.configure(state="disabled" if busy else "readonly")
        self.method.configure(state="disabled" if busy else "readonly")

    def mark_baseline(self, measurement_id: str):
        if self.baseline is not None:
            self.rows.set(self.baseline, "baseline", "")
        self.baseline = measurement_id
        self.rows.set(measurement_id, "baseline", "基準")
        self.set_busy(self.busy)
