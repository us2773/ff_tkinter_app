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
        normal = ttk.LabelFrame(content, text="表で選択した測定を比較", padding=8)
        normal.grid(row=2, column=0, sticky="ew", pady=8)
        self.compare_buttons = {}
        for column, (mode, label) in enumerate((("previous", "前回との比較"),
                ("baseline", "基準との比較"), ("both", "前回・基準との比較"))):
            button = ttk.Button(normal, text=label, command=lambda mode=mode:
                on_compare(self.user_id, self.rows.selection()[0], mode))
            button.grid(row=0, column=column, padx=4)
            self.compare_buttons[mode] = button
        self.compare_button = self.compare_buttons["both"]
        pair = ttk.LabelFrame(content, text="任意の2測定を比較", padding=8)
        pair.grid(row=3, column=0, sticky="nsew")
        pair.columnconfigure(0, weight=1)
        pair.columnconfigure(2, weight=1)
        ttk.Label(pair, text="左の測定と比べて、右の測定がどう変化したかを表示します。").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=4)
        self.left = tk.StringVar(value="")
        self.right = tk.StringVar(value="")
        self.radio_frames = []
        for column, title in ((0, "この測定と比べて"), (2, "この測定の変化を見る")):
            box = ttk.LabelFrame(pair, text=title, padding=4)
            box.grid(row=1, column=column, sticky="nsew")
            canvas = tk.Canvas(box, height=150, width=260, highlightthickness=0)
            scroll = ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scroll.set)
            canvas.pack(side="left", fill="both", expand=True)
            scroll.pack(side="right", fill="y")
            frame = ttk.Frame(canvas)
            canvas.create_window((0, 0), window=frame, anchor="nw")
            frame.bind("<Configure>", lambda event, canvas=canvas:
                       canvas.configure(scrollregion=canvas.bbox("all")))
            self.radio_frames.append(frame)
        ttk.Label(pair, text="→").grid(row=1, column=1, padx=10)
        self.radio_buttons = []
        self.pair_button = ttk.Button(pair, text="左と比べた右の結果を表示", command=lambda:
            on_compare_pair(self.user_id, self.left.get(), self.right.get(), 0))
        self.pair_button.grid(row=2, column=0, columnspan=3, pady=8)
        self.rows.bind("<<TreeviewSelect>>", lambda _: self.set_busy(self.busy))
        self.show_history(history)

    def show_history(self, history: HistoryLoaded):
        self.rows.delete(*self.rows.get_children())
        self.baseline = history.baseline_measurement_id
        self.left.set("")
        self.right.set("")
        self.radio_buttons = []
        for frame, variable in zip(self.radio_frames, (self.left, self.right)):
            for widget in frame.winfo_children():
                widget.destroy()
            for index, row in enumerate(history.measurements):
                label = f"{index + 1}. {row.captured_at.astimezone().isoformat(sep=' ', timespec='seconds')}"
                button = ttk.Radiobutton(frame, text=label, variable=variable,
                    value=row.measurement_id, command=lambda: self.set_busy(self.busy))
                button.pack(anchor="w", pady=2)
                self.radio_buttons.append(button)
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
        for button in self.compare_buttons.values():
            button.state(["!disabled" if not busy and selected else "disabled"])
        pair_ready = not busy and self.left.get() and self.right.get() and self.left.get() != self.right.get()
        self.pair_button.state(["!disabled" if pair_ready else "disabled"])
        for button in self.radio_buttons:
            button.state(["disabled" if busy else "!disabled"])

    def mark_baseline(self, measurement_id: str):
        if self.baseline is not None:
            self.rows.set(self.baseline, "baseline", "")
        self.baseline = measurement_id
        self.rows.set(measurement_id, "baseline", "基準")
        self.set_busy(self.busy)
