"""All three input routes share exactly the same upload workflow."""

from datetime import datetime
import json
from pathlib import Path
from threading import Event
from typing import Callable
from uuid import uuid4

from .ports import (
    AnalysisClient, ApiResponse, AppEvent, BaselineChanged, CaptureTimeRequired, HistoryLoaded, MeasurementSummary,
    OperationCancelled, Recorder, RegistrationIssue, ServiceEvent, UserIdentity, UserRegistered, UsersLoaded,
)


class VideoService:
    RECORDING_SECONDS = 10

    def __init__(self, recorder: Recorder, client: AnalysisClient,
                 recordings_directory: Path, sample_video: Path,
                 *, read_capture_time: Callable[[Path], datetime | None]):
        self.recorder = recorder
        self.client = client
        self.recordings_directory = recordings_directory
        self.sample_video = sample_video
        self.read_capture_time = read_capture_time

    def load_users(self, emit: Callable[[ServiceEvent], None], cancelled: Event):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "利用者一覧を取得中"))
        payload = self._resource(self.client.list_users(), emit, "利用者一覧の取得")
        try:
            users = tuple(UserIdentity(user["user_id"], user["name"]) for user in payload["users"])
            if not isinstance(payload["users"], list) or any(
                not isinstance(user.user_id, str) or not user.user_id.strip()
                or not isinstance(user.name, str) or not user.name.strip()
                for user in users
            ) or len({user.user_id for user in users}) != len(users):
                raise ValueError()
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("利用者一覧の応答形式が正しくありません。") from exc
        emit(UsersLoaded(users))
        emit(AppEvent("status", "利用者を選択してください" if users else "利用者が登録されていません"))

    def register_user(self, name: str, allow_duplicate: bool,
                      emit: Callable[[ServiceEvent], None], cancelled: Event):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "利用者を登録中"))
        emit(AppEvent("log", "サーバーに利用者の登録を依頼しました。"))
        response = self.client.register_user(name, allow_duplicate)
        if response.status_code == 409:
            self._log_response(response, emit)
            emit(RegistrationIssue("同じ表示名の利用者がいます。", duplicate=True))
            emit(AppEvent("status", "同じ表示名があります"))
            return
        payload = self._resource(response, emit, "利用者の登録")
        user_id = payload.get("user_id")
        if response.status_code != 201 or not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("登録結果を確認できませんでした。「一覧を更新」で確認してください。")
        emit(UserRegistered(user_id))
        emit(AppEvent("log", "利用者の登録に成功しました。一覧を取得し直します。"))
        try:
            self.load_users(emit, cancelled)
        except OperationCancelled:
            raise
        except Exception as exc:
            raise RuntimeError(f"利用者は登録済みです。一覧の再取得に失敗しました。「一覧を更新」で再試行してください。{exc}") from exc
        emit(AppEvent("status", "利用者を登録しました"))

    def load_history(self, user_id: str, emit: Callable[[ServiceEvent], None], cancelled: Event):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "測定履歴を取得中"))
        payload = self._resource(self.client.get_history(user_id), emit, "測定履歴の取得")
        try:
            rows = payload["measurements"]
            baseline = payload["baseline_measurement_id"]
            if not isinstance(rows, list):
                raise ValueError()
            measurements = tuple(
                MeasurementSummary(row["measurement_id"], datetime.fromisoformat(row["captured_at"]))
                for row in rows
            )
            if any(not isinstance(row.measurement_id, str) or not row.measurement_id
                   or row.captured_at.utcoffset() is None for row in measurements):
                raise ValueError()
            ids = {row.measurement_id for row in measurements}
            if len(ids) != len(measurements) or (baseline is not None and baseline not in ids):
                raise ValueError()
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("測定履歴の応答形式が正しくありません。") from exc
        emit(HistoryLoaded(user_id, measurements, baseline))
        emit(AppEvent("status", "測定履歴を取得しました"))

    def load_comparisons(self, user_id, measurement_id, emit, cancelled, mode="both"):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "前回・基準との比較を取得中"))
        if mode not in ("both", "previous", "baseline"):
            raise ValueError("比較表示の指定が不正です。")
        response = self.client.get_comparisons(user_id, measurement_id)
        # Keep error bodies intact; successful single-mode views show only the chosen comparison.
        sink = emit if mode == "both" or not response.ok else lambda event: (
            emit(event) if not isinstance(event, AppEvent) or event.kind != "response" else None)
        payload = self._resource(response, sink, "比較の取得")
        if payload.get("measurement_id") != measurement_id or not {"previous", "baseline"} <= payload.keys():
            raise ValueError("比較結果の応答形式が正しくありません。")
        if mode != "both":
            emit(AppEvent("response", json.dumps({"measurement_id": measurement_id, mode: payload[mode]}, ensure_ascii=False)))
        emit(AppEvent("status", "比較結果を受信しました（判定・警告は本文を確認）"))

    def compare_pair(self, user_id, reference_id, target_id, method, emit, cancelled):
        self._check_cancelled(cancelled)
        if method not in (0, 1) or reference_id == target_id:
            raise ValueError("異なる2測定と比較方法を選んでください。")
        emit(AppEvent("status", "選択した2測定を比較中"))
        payload = self._resource(self.client.compare_pair(user_id, reference_id, target_id, method), emit, "比較の取得")
        if payload.get("status") not in ("succeeded", "failed"):
            raise ValueError("比較結果の応答形式が正しくありません。")
        emit(AppEvent("status", "比較結果を受信しました（判定・警告は本文を確認）"))

    def set_baseline(self, user_id: str, measurement_id: str,
                     emit: Callable[[ServiceEvent], None], cancelled: Event):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "基準表情を設定中"))
        payload = self._resource(self.client.set_baseline(user_id, measurement_id), emit, "基準表情の設定")
        if payload.get("measurement_id") != measurement_id:
            raise ValueError("基準表情の応答を確認できませんでした。履歴を開き直してください。")
        emit(BaselineChanged(user_id, measurement_id))
        emit(AppEvent("status", "基準表情を設定しました"))

    def record_and_send(self, user_id: str, emit: Callable[[ServiceEvent], None], cancelled: Event):
        self._check_cancelled(cancelled)
        emit(AppEvent("status", "カメラを準備中"))
        emit(AppEvent("log", "カメラを準備しています。撮影は10秒で自動停止します。"))
        name = f"{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}.mp4"

        def recording(remaining: int):
            if remaining == self.RECORDING_SECONDS:
                emit(AppEvent("log", "撮影を開始しました。"))
            emit(AppEvent("status", f"撮影中（残り{remaining}秒）"))

        recording_result = self.recorder.record(
            self.recordings_directory / name,
            self.RECORDING_SECONDS,
            recording,
            cancelled,
        )
        emit(AppEvent("log", f"撮影を終了し、保存しました：{recording_result.path}"))
        self.send_video(recording_result.path, user_id, recording_result.captured_at, emit, cancelled)

    def send_video(
        self,
        video: Path,
        user_id: str,
        captured_at: datetime | None,
        emit: Callable[[ServiceEvent], None],
        cancelled: Event,
    ) -> CaptureTimeRequired | None:
        """録画・ファイル選択に共通の送信処理。日時の手入力が必要なら画面に制御を返す。"""
        self._check_cancelled(cancelled)
        if not user_id.strip():
            raise ValueError("利用者を選択してください。")
        video = video.resolve()
        if not video.is_file():
            raise ValueError(f"動画が見つかりません：{video}")
        if video.suffix.lower() not in {".mp4", ".mov"}:
            raise ValueError("対応する動画形式はMP4とMOVです。")
        if video.stat().st_size == 0:
            raise ValueError("動画ファイルが空です。")
        # 録画直後は最初のフレームの日時が渡る。既存ファイルの日時は動画から取得する。
        if captured_at is None:
            emit(AppEvent("status", "動画から撮影日時を取得中"))
            try:
                captured_at = self.read_capture_time(video)
            except FileNotFoundError:
                emit(AppEvent("log", "ffprobeが見つかりません。日時の自動取得にはFFmpegが必要です。"))
            self._check_cancelled(cancelled)
            if captured_at is None:
                emit(AppEvent("status", "撮影日時の入力待ち"))
                return CaptureTimeRequired(video, user_id)
            emit(AppEvent("log", f"動画から取得した撮影日時：{captured_at.isoformat()}"))

        if captured_at.utcoffset() is None:
            raise ValueError("撮影日時には時差を指定してください。")

        emit(AppEvent("status", "送信中"))
        emit(AppEvent("log", f"動画を送信しています：{video}"))

        def waiting():
            emit(AppEvent("status", "レスポンス待ち"))
            emit(AppEvent("log", "送信しました。サーバのレスポンスを待っています。"))

        response = self.client.analyze(video, user_id, captured_at, waiting)
        self._log_response(response, emit)
        if not response.ok:
            emit(AppEvent("status", f"失敗（HTTP {response.status_code}）"))
            emit(AppEvent("log", "送信に失敗しました。上のレスポンス本文を確認してください。"))
            return
        try:
            payload = json.loads(response.body)
        except (ValueError, RecursionError):
            payload = None
        measurement = payload.get("measurement") if isinstance(payload, dict) else None
        if isinstance(measurement, dict) and measurement.get("measurement_id"):
            emit(AppEvent("status", "測定を保存しました"))
            try:
                if measurement.get("user_id") != user_id:
                    raise ValueError("保存結果の利用者IDが一致しません。")
                self.load_comparisons(user_id, measurement["measurement_id"], emit, cancelled)
            except OperationCancelled:
                raise
            except Exception as exc:
                emit(AppEvent("log", f"測定は保存済みです。比較取得に失敗しました。履歴から再試行できます：{exc}"))
                emit(AppEvent("status", "測定保存済み・比較取得に失敗"))
        elif isinstance(payload, dict) and payload.get("status") in ("failed", "partial"):
            emit(AppEvent("status", "測定は保存されませんでした"))
        else:
            emit(AppEvent("status", "受信完了（保存結果は応答を確認）"))
        return None

    @staticmethod
    def _log_response(response: ApiResponse, emit: Callable[[ServiceEvent], None]):
        emit(AppEvent("log", f"レスポンスを受信しました（HTTP {response.status_code}）。"))
        if response.analysis_mode:
            emit(AppEvent("log", f"サーバの分析モード：{response.analysis_mode}"))
        # Keep the original text, including null, unknown fields and HTTP error bodies.
        emit(AppEvent("response", response.body))

    def _resource(self, response: ApiResponse, emit: Callable[[ServiceEvent], None],
                  operation: str) -> dict:
        self._log_response(response, emit)
        if not response.ok:
            raise ValueError(f"{operation}に失敗しました（HTTP {response.status_code}）。")
        try:
            payload = json.loads(response.body)
        except (ValueError, RecursionError):
            payload = None
        if not isinstance(payload, dict):
            raise ValueError(f"{operation}の応答形式が正しくありません。")
        return payload

    @staticmethod
    def _check_cancelled(cancelled: Event):
        if cancelled.is_set():
            raise OperationCancelled()
