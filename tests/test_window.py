from datetime import datetime
import gc
from pathlib import Path
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from ff_tkinter_app.application.ports import (
    AppEvent, BaselineChanged, CaptureTimeRequired, HistoryLoaded, MeasurementSummary, RegistrationIssue,
    UserIdentity, UserRegistered, UsersLoaded,
)
from ff_tkinter_app.presentation.window import MainWindow


class WindowTests(unittest.TestCase):
    def test_comparison_buttons_route_selected_measurements(self):
        self.choose_user()
        history = HistoryLoaded("a", (
            MeasurementSummary("new", datetime.fromisoformat("2026-12-07T00:00:00Z")),
            MeasurementSummary("old", datetime.fromisoformat("2026-12-06T00:00:00Z"))), None)
        self.window._show_history(history)
        self.assertTrue(self.window.history.pair_button.instate(["disabled"]))
        for mode in ("previous", "baseline", "both"):
            self.window.history.compare_buttons[mode].invoke()
            self.pump_until_idle()
            self.assertEqual(self.service.load_comparisons.call_args.kwargs["mode"], mode)
        self.window.history.compare_button.invoke()
        self.pump_until_idle()
        self.assertEqual(self.service.load_comparisons.call_args.args[:2], ("a", "new"))
        self.window.history.left.set("old")
        self.window.history.right.set("new")
        self.window.history.set_busy(False)
        self.window.history.pair_button.invoke()
        self.pump_until_idle()
        self.assertEqual(self.service.compare_pair.call_args.args[:4], ("a", "old", "new", 0))
        self.window.history.left.set("new")
        self.window.history.set_busy(False)
        self.assertTrue(self.window.history.pair_button.instate(["disabled"]))

    def setUp(self):
        # Collect Tcl objects left by previous tests on the Tk thread.
        gc.collect()
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"GUI display unavailable: {exc}")
        self.root.withdraw()
        self.service = Mock()
        self.service.sample_video = Path("sample.mp4")
        self.service.load_users.side_effect = lambda emit, _: emit(
            UsersLoaded((UserIdentity("a", "利用者A"), UserIdentity("b", "利用者B")))
        )
        self.window = MainWindow(self.root, self.service, "http://127.0.0.1:8000")
        self.addCleanup(self.window._destroy)
        self.pump_until_idle()

    def choose_user(self, index=0):
        self.window.user_buttons[index].invoke()

    def pump_until_idle(self):
        deadline = time.monotonic() + 3
        while self.window.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertFalse(self.window.busy, "Background task did not complete")

    def test_sample_button_runs_off_main_thread_and_displays_pretty_json(self):
        self.choose_user()
        worker_ids = []
        gate = threading.Event()

        def action(video, user_id, captured_at, emit, _cancelled):
            self.assertEqual((video, user_id, captured_at), (Path("sample.mp4"), "a", None))
            worker_ids.append(threading.get_ident())
            gate.wait(1)
            emit(AppEvent("response", '{"message":"日本語", "unknown":null}'))

        self.service.send_video.side_effect = action
        self.window.buttons[2].invoke()
        self.assertTrue(all(button.instate(["disabled"]) for button in self.window.buttons))
        self.assertTrue(all(button.instate(["disabled"]) for button in self.window.user_buttons))
        gate.set()
        self.pump_until_idle()
        self.assertNotEqual(worker_ids[0], threading.get_ident())
        self.assertIn('{\n  "message": "日本語",\n  "unknown": null\n}', self.window.output.get("1.0", "end"))
        self.assertTrue(all(not button.instate(["disabled"]) for button in self.window.buttons))
        self.assertEqual(self.window.output.cget("state"), tk.DISABLED)

    def test_non_json_response_is_displayed_unchanged(self):
        self.window.events.put(AppEvent("response", "<html>Server error</html>"))
        self.window._poll()
        self.assertIn("<html>Server error</html>", self.window.output.get("1.0", "end"))

    def test_file_dialog_cancel_does_not_send_and_selection_does(self):
        self.choose_user(1)
        with patch("ff_tkinter_app.presentation.window.filedialog.askopenfilename", return_value=""):
            self.window.buttons[1].invoke()
        self.service.send_video.assert_not_called()
        self.service.send_video.side_effect = lambda video, user_id, captured_at, *_: (
            CaptureTimeRequired(video, user_id) if captured_at is None else None
        )
        with patch("ff_tkinter_app.presentation.window.filedialog.askopenfilename", return_value="C:/video.mp4"), \
             patch("ff_tkinter_app.presentation.window.simpledialog.askstring", return_value=None):
            self.window.buttons[1].invoke()
            self.pump_until_idle()
        self.assertEqual(self.service.send_video.call_args.args[:3], (Path("C:/video.mp4"), "b", None))
        self.service.send_video.assert_called_once()
        with patch("ff_tkinter_app.presentation.window.filedialog.askopenfilename", return_value="C:/video.mp4"), \
             patch("ff_tkinter_app.presentation.window.simpledialog.askstring",
                   side_effect=["2026-12-03T09:00:00", "2026-12-03T09:00:00+09:00"]), \
             patch("ff_tkinter_app.presentation.window.messagebox.showerror") as showerror:
            self.window.buttons[1].invoke()
            self.pump_until_idle()
        showerror.assert_called_once()
        self.assertEqual(self.service.send_video.call_args.args[:3],
                         (Path("C:/video.mp4"), "b", datetime.fromisoformat("2026-12-03T09:00:00+09:00")))

    def test_selected_file_does_not_open_capture_time_dialog_if_send_completes(self):
        self.choose_user()
        self.service.send_video.return_value = None
        with patch("ff_tkinter_app.presentation.window.filedialog.askopenfilename", return_value="C:/video.mov"), \
             patch("ff_tkinter_app.presentation.window.simpledialog.askstring") as askstring:
            self.window.buttons[1].invoke()
            self.pump_until_idle()
        self.assertEqual(self.service.send_video.call_args.args[:3], (Path("C:/video.mov"), "a", None))
        askstring.assert_not_called()

    def test_users_load_at_start_and_require_explicit_selection(self):
        self.service.load_users.assert_called_once()
        self.assertEqual(self.window.selected_user.get(), "")
        self.assertTrue(all(button.instate(["disabled"]) for button in self.window.buttons))
        self.choose_user(1)
        self.assertEqual(self.window.selected_user.get(), "b")
        self.assertTrue(all(not button.instate(["disabled"]) for button in self.window.buttons))

    def test_registration_keeps_name_on_duplicate_then_selects_created_id(self):
        def register(name, allow_duplicate, emit, _):
            if not allow_duplicate:
                emit(RegistrationIssue("同じ表示名の利用者がいます。", duplicate=True))
                return
            emit(AppEvent("log", "利用者の登録に成功しました。"))
            emit(UserRegistered("new-id"))
            emit(UsersLoaded((UserIdentity("a", name), UserIdentity("new-id", name))))

        self.service.register_user.side_effect = register
        self.window.add_user.invoke()
        form = self.window.registration
        form.name.set("利用者A")
        form.submit.invoke()
        self.pump_until_idle()
        self.assertEqual(form.name.get(), "利用者A")
        self.assertEqual(form.submit.cget("text"), "別の利用者として登録")
        form.submit.invoke()
        self.pump_until_idle()
        self.assertIsNone(self.window.registration)
        self.assertEqual(self.window.selected_user.get(), "new-id")
        self.assertIn("利用者の登録に成功しました。", self.window.output.get("1.0", "end"))
        self.assertNotEqual(self.window.user_buttons[0].cget("text"), self.window.user_buttons[1].cget("text"))

    def test_history_selection_baseline_update_and_switching_user(self):
        self.choose_user()
        rows = (
            MeasurementSummary("new", datetime.fromisoformat("2026-12-03T00:00:00Z")),
            MeasurementSummary("old", datetime.fromisoformat("2026-12-02T00:00:00Z")),
        )
        self.service.load_history.side_effect = lambda user_id, emit, _: emit(HistoryLoaded(user_id, rows, "old"))
        self.service.set_baseline.side_effect = (
            lambda user_id, measurement_id, emit, _: emit(BaselineChanged(user_id, measurement_id))
        )
        self.window.buttons[3].invoke()
        self.pump_until_idle()
        history = self.window.history
        self.assertEqual(history.rows.selection(), ("new",))
        self.assertEqual(history.rows.set("old", "baseline"), "基準")
        history.set_baseline_button.invoke()
        self.pump_until_idle()
        self.assertEqual(self.service.set_baseline.call_args.args[:2], ("a", "new"))
        self.assertEqual(history.rows.set("old", "baseline"), "")
        self.assertEqual(history.rows.set("new", "baseline"), "基準")
        self.assertTrue(history.set_baseline_button.instate(["disabled"]))
        self.choose_user(1)
        self.assertIsNone(self.window.history)

    def test_empty_history_does_not_offer_baseline(self):
        self.choose_user()
        self.service.load_history.side_effect = lambda user_id, emit, _: emit(HistoryLoaded(user_id, (), None))
        self.window.buttons[3].invoke()
        self.pump_until_idle()
        self.assertEqual(self.window.history.rows.get_children(), ())
        self.assertTrue(self.window.history.set_baseline_button.instate(["disabled"]))

    def test_failure_is_logged_and_buttons_are_restored(self):
        self.choose_user()
        self.service.record_and_send.side_effect = RuntimeError("camera unavailable")
        self.window.buttons[0].invoke()
        self.pump_until_idle()
        self.assertEqual(self.window.status.get(), "状態：失敗")
        self.assertIn("camera unavailable", self.window.output.get("1.0", "end"))
        self.assertTrue(all(not button.instate(["disabled"]) for button in self.window.buttons))

    def test_duplicate_start_is_ignored(self):
        gate = threading.Event()
        self.service.load_users.reset_mock(side_effect=True)
        self.service.load_users.side_effect = lambda *_: gate.wait(1)
        self.window._start(self.service.load_users)
        self.window._start(self.service.load_users)
        gate.set()
        self.pump_until_idle()
        self.service.load_users.assert_called_once()
