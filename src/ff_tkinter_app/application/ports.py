from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Callable, Literal, Protocol


class OperationCancelled(Exception):
    """The window was closed before the operation completed."""


@dataclass(frozen=True)
class ApiResponse:
    status_code: int
    body: str
    analysis_mode: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


@dataclass(frozen=True)
class RecordedVideo:
    path: Path
    captured_at: datetime


@dataclass(frozen=True)
class UserIdentity:
    user_id: str
    name: str


@dataclass(frozen=True)
class AppEvent:
    kind: Literal["log", "status", "response", "finished"]
    text: str


@dataclass(frozen=True)
class CaptureTimeRequired:
    video: Path
    user_id: str


@dataclass(frozen=True)
class UsersLoaded:
    users: tuple[UserIdentity, ...]


@dataclass(frozen=True)
class UserRegistered:
    user_id: str


@dataclass(frozen=True)
class RegistrationIssue:
    message: str
    duplicate: bool = False


@dataclass(frozen=True)
class MeasurementSummary:
    measurement_id: str
    captured_at: datetime


@dataclass(frozen=True)
class HistoryLoaded:
    user_id: str
    measurements: tuple[MeasurementSummary, ...]
    baseline_measurement_id: str | None


@dataclass(frozen=True)
class BaselineChanged:
    user_id: str
    measurement_id: str


ServiceEvent = (
    AppEvent | CaptureTimeRequired | UsersLoaded | UserRegistered | RegistrationIssue | HistoryLoaded | BaselineChanged
)


class Recorder(Protocol):
    def record(self, destination: Path, duration_seconds: int,
               on_remaining: Callable[[int], None], cancelled: Event) -> RecordedVideo: ...


class AnalysisClient(Protocol):
    def get_comparisons(self, user_id: str, measurement_id: str) -> ApiResponse: ...

    def compare_pair(self, user_id: str, reference_id: str, target_id: str, method: int) -> ApiResponse: ...

    def list_users(self) -> ApiResponse: ...

    def register_user(self, name: str, allow_duplicate: bool) -> ApiResponse: ...

    def analyze(self, video: Path, user_id: str, captured_at: datetime,
                on_waiting: Callable[[], None]) -> ApiResponse: ...

    def get_history(self, user_id: str) -> ApiResponse: ...

    def set_baseline(self, user_id: str, measurement_id: str) -> ApiResponse: ...
