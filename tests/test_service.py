from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock

from ff_tkinter_app.application.ports import (
    ApiResponse, AppEvent, BaselineChanged, CaptureTimeRequired, HistoryLoaded, MeasurementSummary, OperationCancelled,
    RecordedVideo, RegistrationIssue, UserIdentity, UserRegistered, UsersLoaded,
)
from ff_tkinter_app.application.service import VideoService


class ServiceTests(unittest.TestCase):
    def test_single_comparison_displays_only_selected_result(self):
        import json
        self.client.get_comparisons.return_value = ApiResponse(200,
            '{"measurement_id":"m","previous":null,"baseline":{"status":"failed","metadata":{"warnings":[]}}}')
        for mode in ("previous", "baseline", "both"):
            self.events.clear()
            self.service.load_comparisons("a", "m", self.events.append, self.cancelled, mode=mode)
            bodies = [json.loads(e.text) for e in self.events if e.kind == "response"]
            self.assertEqual(len(bodies), 1)
            if mode != "both":
                self.assertEqual(set(bodies[0]), {"measurement_id", mode})
            else:
                self.assertIn("previous", bodies[0])
                self.assertIn("baseline", bodies[0])

    def test_saved_measurement_fetches_comparison_and_retains_both_responses(self):
        self.response = ApiResponse(200, '{"measurement":{"measurement_id":"m","user_id":"a"}}')
        body = '{"measurement_id":"m","previous":null,"baseline":null,"advise":null}'
        self.client.get_comparisons.return_value = ApiResponse(200, body)
        self.service.send_video(self.video, "a", self.captured_at, self.events.append, self.cancelled)
        self.client.get_comparisons.assert_called_once_with("a", "m")
        self.assertIn(AppEvent("response", body), self.events)
        self.assertIn(AppEvent("response", self.response.body), self.events)

    def test_comparison_failure_does_not_undo_saved_measurement(self):
        self.response = ApiResponse(200, '{"measurement":{"measurement_id":"m","user_id":"a"}}')
        self.client.get_comparisons.side_effect = TimeoutError("timeout")
        self.service.send_video(self.video, "a", self.captured_at, self.events.append, self.cancelled)
        self.assertIn(AppEvent("status", "測定保存済み・比較取得に失敗"), self.events)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.video = self.directory / "sample.mp4"
        self.video.write_bytes(b"video")
        self.events = []
        self.cancelled = Event()
        self.recorder = Mock()
        self.client = Mock()
        self.response = ApiResponse(200, '{"status":"partial","unknown":null}')
        self.client.analyze.side_effect = lambda path, user, captured_at, waiting: (waiting(), self.response)[1]
        self.read_capture_time = Mock(return_value=None)
        self.service = VideoService(self.recorder, self.client, self.directory, self.video,
                                    read_capture_time=self.read_capture_time)
        self.captured_at = datetime.fromisoformat("2026-12-03T09:00:00+09:00")

    def test_register_user_logs_both_responses_and_refreshes_users(self):
        created = '{"user_id":"new-id","name":"利用者"}'
        directory = '{"users":[' + created + ']}'
        self.client.register_user.return_value = ApiResponse(201, created)
        self.client.list_users.return_value = ApiResponse(200, directory)

        self.service.register_user("利用者", False, self.events.append, self.cancelled)

        self.client.register_user.assert_called_once_with("利用者", False)
        self.client.list_users.assert_called_once_with()
        self.assertIn(UserRegistered("new-id"), self.events)
        self.assertIn(UsersLoaded((UserIdentity("new-id", "利用者"),)), self.events)
        self.assertEqual([event.text for event in self.events if isinstance(event, AppEvent)
                          and event.kind == "response"], [created, directory])

    def test_duplicate_does_not_refresh_or_register_again(self):
        self.client.register_user.return_value = ApiResponse(409, '{"error":{"code":"USER_NAME_EXISTS"}}')
        self.service.register_user("利用者", False, self.events.append, self.cancelled)
        self.client.register_user.assert_called_once()
        self.client.list_users.assert_not_called()
        self.assertTrue(any(isinstance(event, RegistrationIssue) and event.duplicate for event in self.events))

    def test_file_upload_passes_user_and_capture_time(self):
        self.service.send_video(self.video, "a", self.captured_at, self.events.append, self.cancelled)
        self.assertEqual(self.client.analyze.call_args.args[:3], (self.video.resolve(), "a", self.captured_at))
        self.assertEqual([e.text for e in self.events if e.kind == "response"], [self.response.body])
        self.assertIn("測定は保存されませんでした", [e.text for e in self.events if e.kind == "status"])
        self.read_capture_time.assert_not_called()

    def test_file_upload_reads_capture_time_when_not_supplied(self):
        self.read_capture_time.return_value = self.captured_at
        self.service.send_video(self.video, "a", None, self.events.append, self.cancelled)
        self.read_capture_time.assert_called_once_with(self.video.resolve())
        self.assertEqual(self.client.analyze.call_args.args[:3], (self.video.resolve(), "a", self.captured_at))

    def test_file_upload_waits_for_manual_input_when_capture_time_is_missing(self):
        result = self.service.send_video(self.video, "a", None, self.events.append, self.cancelled)
        self.assertEqual(result, CaptureTimeRequired(self.video.resolve(), "a"))
        self.client.analyze.assert_not_called()

    def test_load_users_returns_ids_and_names(self):
        self.client.list_users.return_value = ApiResponse(200, '{"users":[{"user_id":"a","name":"利用者A"}]}')
        self.service.load_users(self.events.append, self.cancelled)
        self.assertIn(UsersLoaded((UserIdentity("a", "利用者A"),)), self.events)

    def test_history_maps_timestamp_and_baseline(self):
        self.client.get_history.return_value = ApiResponse(200, """{
            "measurements":[{"measurement_id":"saved","captured_at":"2026-12-03T00:00:00Z"}],
            "baseline_measurement_id":"saved"
        }""")
        self.service.load_history("a", self.events.append, self.cancelled)
        self.client.get_history.assert_called_once_with("a")
        self.assertIn(HistoryLoaded("a", (MeasurementSummary("saved", self.captured_at),), "saved"), self.events)

    def test_baseline_only_changes_after_successful_matching_response(self):
        self.client.set_baseline.side_effect = [
            ApiResponse(404, '{"error":{"code":"MEASUREMENT_NOT_FOUND"}}'),
            ApiResponse(200, '{"measurement_id":"other"}'),
            ApiResponse(200, '{"measurement_id":"saved"}'),
        ]
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.service.set_baseline("a", "saved", self.events.append, self.cancelled)
            self.assertFalse(any(isinstance(event, BaselineChanged) for event in self.events))

        self.service.set_baseline("a", "saved", self.events.append, self.cancelled)
        self.assertIn(BaselineChanged("a", "saved"), self.events)

    def test_record_ten_seconds_then_upload_closed_file(self):
        steps = []

        def record(destination, seconds, remaining, cancelled):
            self.assertEqual(seconds, 10)
            remaining(10)
            destination.write_bytes(b"recorded")
            steps.append("saved_and_released")
            return RecordedVideo(destination, self.captured_at)

        def analyze(video, user_id, captured_at, waiting):
            self.assertEqual(steps, ["saved_and_released"])
            self.assertEqual(video.read_bytes(), b"recorded")
            self.assertEqual(user_id, "a")
            self.assertIs(captured_at, self.captured_at)
            steps.append("upload")
            return self.response

        self.recorder.record.side_effect = record
        self.client.analyze.side_effect = analyze
        self.service.record_and_send("a", self.events.append, self.cancelled)
        self.assertEqual(steps, ["saved_and_released", "upload"])
        self.assertTrue(any("撮影中（残り10秒）" == e.text for e in self.events))

    def test_record_failure_does_not_upload(self):
        self.recorder.record.side_effect = RuntimeError("camera unavailable")
        with self.assertRaises(RuntimeError):
            self.service.record_and_send("a", self.events.append, self.cancelled)
        self.client.analyze.assert_not_called()

    def test_cancel_before_upload_does_not_send(self):
        self.cancelled.set()
        with self.assertRaises(OperationCancelled):
            self.service.send_video(self.video, "a", self.captured_at, self.events.append, self.cancelled)
        self.client.analyze.assert_not_called()

    def test_invalid_inputs_do_not_send(self):
        empty = self.directory / "empty.mp4"
        empty.touch()
        wrong_type = self.directory / "sample.txt"
        wrong_type.write_text("text")
        for video in [self.directory / "missing.mp4", empty, wrong_type]:
            with self.subTest(video=video), self.assertRaises(ValueError):
                self.service.send_video(video, "a", self.captured_at, self.events.append, self.cancelled)
        self.client.analyze.assert_not_called()

    def test_missing_user_or_timezone_does_not_upload(self):
        for user, time in [("", self.captured_at), ("a", self.captured_at.replace(tzinfo=None))]:
            with self.subTest(user=user, time=time), self.assertRaises(ValueError):
                self.service.send_video(self.video, user, time, self.events.append, self.cancelled)
        self.client.analyze.assert_not_called()

    def test_http_error_body_is_displayed(self):
        self.response = ApiResponse(409, '{"status":"failed","result":null}')
        self.service.send_video(self.video, "a", self.captured_at, self.events.append, self.cancelled)
        self.assertIn(self.response.body, [e.text for e in self.events if e.kind == "response"])
        self.assertIn("失敗（HTTP 409）", [e.text for e in self.events if e.kind == "status"])
