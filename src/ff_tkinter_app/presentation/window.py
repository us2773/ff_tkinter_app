from datetime import datetime
import http.client
import json
import sys
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText
from typing import Callable

from ..application.ports import (
    AppEvent, BaselineChanged, CaptureTimeRequired, HistoryLoaded, OperationCancelled, RegistrationIssue,
    ServiceEvent, UserRegistered, UsersLoaded,
)
from ..application.service import VideoService
from .history import HistoryWindow
from .registration import RegistrationWindow


class MainWindow:
    def __init__(self, root: tk.Tk, service: VideoService, base_url: str):
        self.root = root
        self.service = service
        self.events: Queue[ServiceEvent] = Queue()
        self.cancelled = Event()
        self.busy = False
        self.closing = False
        self.history: HistoryWindow | None = None
        self.registration: RegistrationWindow | None = None
        self.pending_user_id: str | None = None
        root.title("疲労分析クライアント")
        root.geometry("800x580")
        root.minsize(650, 400)
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        content = ttk.Frame(root, padding=16)
        content.grid(sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(4, weight=1)
        users = ttk.LabelFrame(content, text="利用者", padding=(8, 4))
        users.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        users.columnconfigure(0, weight=1)
        self.selected_user = tk.StringVar()
        self.user_choices = ttk.Frame(users)
        self.user_choices.grid(row=0, column=0, sticky="w")
        self.user_buttons = []
        self.reload_users = ttk.Button(
            users, text="一覧を更新", command=lambda: self._start(service.load_users),
        )
        self.reload_users.grid(row=0, column=1, sticky="ne")
        self.add_user = ttk.Button(users, text="利用者を登録", command=self._show_registration)
        self.add_user.grid(row=0, column=2, sticky="ne", padx=(8, 0))
        actions = ttk.Frame(content)
        actions.grid(row=1, column=0, sticky="w", pady=(0, 12))
        self.buttons = [
            ttk.Button(actions, text="撮影して送信（10秒）", command=self._record_video),
            ttk.Button(actions, text="ファイルを選ぶ", command=self._select_video),
            ttk.Button(actions, text="サンプル動画を送信", command=lambda: self._send_file(service.sample_video)),
            ttk.Button(actions, text="履歴を開く", command=self._load_history),
        ]
        for column, button in enumerate(self.buttons):
            button.grid(row=0, column=column, padx=(0, 8))
        self.status = tk.StringVar(value="状態：待機中")
        ttk.Label(content, textvariable=self.status).grid(row=2, column=0, sticky="w", pady=(0, 12))
        ttk.Label(content, text="処理ログ・受信JSON").grid(row=3, column=0, sticky="w", pady=(0, 4))
        log_font = "MS Gothic" if sys.platform == "win32" else "Consolas"
        self.output = ScrolledText(content, wrap=tk.WORD, font=(log_font, 11), state=tk.DISABLED)
        self.output.grid(row=4, column=0, sticky="nsew")
        # Explicit selection/copy shortcuts also work while the log is read-only.
        self.output.bind("<Control-a>", self._select_all)
        self.output.bind("<Control-A>", self._select_all)
        root.protocol("WM_DELETE_WINDOW", self._close)
        self._log("アプリを起動しました。")
        self._log(f"接続先：{base_url}/v2")
        self.poll_id = root.after(50, self._poll)
        self._start(service.load_users)

    def _select_all(self, _event):
        self.output.tag_add(tk.SEL, "1.0", "end-1c")
        return "break"

    def _select_video(self):
        if self.busy or self.closing:
            return
        filename = filedialog.askopenfilename(
            parent=self.root, title="送信する動画を選択",
            filetypes=[("MP4 / MOV 動画", "*.mp4 *.mov *.MP4 *.MOV"), ("すべてのファイル", "*.*")],
        )
        if filename:
            self._send_file(Path(filename))

    def _record_video(self):
        user_id = self.selected_user.get()
        if user_id:
            self._close_history()
            self._start(lambda emit, cancelled: self.service.record_and_send(user_id, emit, cancelled))

    def _send_file(self, video: Path):
        user_id = self.selected_user.get()
        if not user_id or self.busy or self.closing:
            return
        self._close_history()
        self._start(lambda emit, cancelled: self.service.send_video(video, user_id, None, emit, cancelled))

    def _ask_capture_time(self, event: CaptureTimeRequired):
        while True:
            text = simpledialog.askstring(
                "撮影日時の入力",
                f"{event.video.name}\n動画から時差付きの撮影日時を取得できませんでした。"
                "\n実際の撮影日時を入力してください。\n例：2026-12-03T09:00:00+09:00",
                parent=self.root,
            )
            if text is None:
                self.status.set("状態：送信を中止しました")
                return
            try:
                captured_at = datetime.fromisoformat(text.strip())
                if captured_at.utcoffset() is None:
                    raise ValueError()
            except ValueError:
                messagebox.showerror("撮影日時を確認してください", "日時と時差を入力してください。", parent=self.root)
                continue
            break
        self._start(lambda emit, cancelled: self.service.send_video(
            event.video, event.user_id, captured_at, emit, cancelled,
        ))

    def _show_users(self, event: UsersLoaded):
        for button in self.user_buttons:
            button.destroy()
        self.user_buttons.clear()
        ids = {user.user_id for user in event.users}
        if self.pending_user_id in ids:
            self.selected_user.set(self.pending_user_id)
            self.pending_user_id = None
            self._close_history()
        elif self.selected_user.get() not in ids:
            self.selected_user.set("")
            self._close_history()
        names = [user.name for user in event.users]
        for index, user in enumerate(event.users):
            button = ttk.Radiobutton(
                self.user_choices, text=f"{user.name} ({user.user_id})" if names.count(user.name) > 1 else user.name,
                value=user.user_id,
                variable=self.selected_user, command=self._choose_user,
            )
            row, column = divmod(index, 3)
            button.grid(row=row, column=column, sticky="w", padx=(0, 12))
            self.user_buttons.append(button)

    def _show_registration(self):
        if not self.busy and not self.closing and self.registration is None:
            self.registration = RegistrationWindow(
                self.root, self._register_user, self._use_existing_user, self._cancel_registration,
            )
            self._update_controls()

    def _close_registration(self):
        self.registration.destroy()
        self.registration = None

    def _cancel_registration(self):
        if not self.busy:
            self._close_registration()
            self._update_controls()

    def _use_existing_user(self):
        if not self.busy:
            self._close_registration()
            self._start(self.service.load_users)

    def _register_user(self, name, allow_duplicate):
        name = name.strip()
        if not 1 <= len(name) <= 100:
            self.registration.show_issue("表示名を1〜100文字で入力してください。")
            return
        self.registration.show_issue("登録しています。")

        def register(emit, cancelled):
            try:
                self.service.register_user(name, allow_duplicate, emit, cancelled)
            except OperationCancelled:
                raise
            except Exception as exc:
                emit(RegistrationIssue(str(exc)))
                raise

        self._start(register)

    def _choose_user(self):
        if self.history is not None and self.history.user_id != self.selected_user.get():
            self._close_history()
        self._update_controls()

    def _load_history(self):
        user_id = self.selected_user.get()
        if user_id:
            self._start(lambda emit, cancelled: self.service.load_history(user_id, emit, cancelled))

    def _show_history(self, event: HistoryLoaded):
        if self.history is None:
            self.history = HistoryWindow(self.root, event, self._set_baseline, self._close_history,
                                         self._compare, self._compare_pair)
        else:
            self.history.show_history(event)
        self.history.set_busy(self.busy)

    def _set_baseline(self, user_id: str, measurement_id: str):
        self._start(lambda emit, cancelled: self.service.set_baseline(user_id, measurement_id, emit, cancelled))

    def _compare(self, user_id, measurement_id, mode="both"):
        self._start(lambda emit, cancelled: self.service.load_comparisons(user_id, measurement_id, emit, cancelled, mode=mode))

    def _compare_pair(self, user_id, reference_id, target_id, method):
        self._start(lambda emit, cancelled: self.service.compare_pair(
            user_id, reference_id, target_id, method, emit, cancelled))

    def _close_history(self):
        if self.history is not None:
            self.history.window.destroy()
            self.history = None

    def _update_controls(self):
        ready = not self.busy and not self.closing and self.registration is None
        for button in [self.reload_users, self.add_user, *self.user_buttons]:
            button.state(["!disabled" if ready else "disabled"])
        for button in self.buttons:
            button.state(["!disabled" if ready and self.selected_user.get() else "disabled"])
        if self.history is not None:
            self.history.set_busy(not ready)
        if self.registration is not None:
            self.registration.set_busy(self.busy or self.closing)

    def _start(self, action: Callable):
        if self.busy or self.closing:
            return
        self.busy = True
        self.cancelled.clear()
        self._update_controls()

        # 通信・撮影はワーカーで実行し、画面への通知はキューを通す。
        def run():
            completion = AppEvent("finished", "")
            try:
                result = action(self.events.put, self.cancelled)
                if isinstance(result, CaptureTimeRequired):
                    completion = result
            except OperationCancelled:
                self.events.put(AppEvent("log", "終了操作により処理を中止しました。"))
            except (OSError, http.client.HTTPException, ValueError, RuntimeError) as exc:
                self.events.put(AppEvent("status", "失敗"))
                self.events.put(AppEvent("log", f"処理に失敗しました：{type(exc).__name__}: {exc}"))
            except Exception as exc:
                self.events.put(AppEvent("status", "失敗"))
                self.events.put(AppEvent("log", f"予期しないエラー：{type(exc).__name__}: {exc}"))
            finally:
                self.events.put(completion)

        Thread(target=run, name="client-worker", daemon=True).start()

    def _poll(self):
        """キューを空にしてから、次の確認または終了処理に進む。"""
        try:
            while True:
                event = self.events.get_nowait()
                self._handle_event(event)
        except Empty:
            pass
        if self.closing:
            if not self.busy:
                self._destroy()
                return
            self.status.set("状態：終了処理中")
        self.poll_id = self.root.after(50, self._poll)

    def _handle_event(self, event: ServiceEvent):
        """ワーカーの通知をTkのメインスレッドで画面に反映する。"""
        if isinstance(event, UsersLoaded):
            if not self.closing:
                self._show_users(event)
        elif isinstance(event, UserRegistered):
            self.pending_user_id = event.user_id
            if self.registration is not None:
                self._close_registration()
        elif isinstance(event, RegistrationIssue):
            if self.registration is not None and not self.closing:
                self.registration.show_issue(event.message, event.duplicate)
        elif isinstance(event, HistoryLoaded):
            if not self.closing and event.user_id == self.selected_user.get():
                self._show_history(event)
        elif isinstance(event, BaselineChanged):
            if self.history is not None and self.history.user_id == event.user_id:
                self.history.mark_baseline(event.measurement_id)
        elif isinstance(event, CaptureTimeRequired):
            # 手入力後の再送は新しい処理として開始するため、先に実行中状態を解除する。
            self.busy = False
            if not self.closing:
                self._ask_capture_time(event)
            self._update_controls()
        elif event.kind == "finished":
            self.busy = False
            self._update_controls()
        elif event.kind == "status":
            self.status.set(f"状態：{event.text}")
        elif event.kind == "response":
            try:
                response = json.dumps(json.loads(event.text), ensure_ascii=False, indent=2)
            except (ValueError, RecursionError):
                response = event.text
            self._append(response + "\n")
        else:
            self._log(event.text)

    def _append(self, text: str):
        self.output.configure(state=tk.NORMAL)
        self.output.insert(tk.END, text)
        self.output.configure(state=tk.DISABLED)
        self.output.see(tk.END)

    def _log(self, text: str):
        self._append(f"[{datetime.now():%H:%M:%S}] {text}\n")

    def _close(self):
        if self.closing:
            return
        self.closing = True
        self.cancelled.set()
        self._update_controls()
        if self.busy:
            self._log("終了処理中です。カメラの解放・通信処理の終了を待っています。")
        else:
            self._destroy()

    def _destroy(self):
        self.root.after_cancel(self.poll_id)
        if self.registration is not None:
            self._close_registration()
        self.root.destroy()
