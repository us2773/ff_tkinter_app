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
class UsersLoaded:
    users: tuple[UserIdentity, ...]


ServiceEvent = AppEvent | UsersLoaded


class Recorder(Protocol):
    def record(self, destination: Path, duration_seconds: int,
               on_remaining: Callable[[int], None], cancelled: Event) -> RecordedVideo: ...


class AnalysisClient(Protocol):
    def list_users(self) -> ApiResponse: ...

    def analyze(self, video: Path, user_id: str, captured_at: datetime,
                on_waiting: Callable[[], None]) -> ApiResponse: ...
