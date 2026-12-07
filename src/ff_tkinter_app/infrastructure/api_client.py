"""Stream the video as the raw HTTP body; never multipart or base64."""

from datetime import datetime
import http.client
import json
import os
from pathlib import Path
from typing import BinaryIO, Callable
from urllib.parse import quote, urlencode, urlsplit

from ..application.ports import ApiResponse


class HttpAnalysisClient:
    def __init__(self, base_url: str, connect_timeout_seconds: float = 5,
                 response_timeout_seconds: float = 120):
        self.url = urlsplit(base_url)
        self.connect_timeout = connect_timeout_seconds
        self.response_timeout = response_timeout_seconds

    def list_users(self) -> ApiResponse:
        return self._request("GET", "/v2/users")

    def register_user(self, name: str, allow_duplicate: bool) -> ApiResponse:
        return self._request(
            "POST", "/v2/users",
            body=json.dumps({"name": name, "allow_duplicate": allow_duplicate}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

    def get_history(self, user_id: str) -> ApiResponse:
        return self._request("GET", f"/v2/users/{quote(user_id, safe='')}/measurements")

    def get_comparisons(self, user_id: str, measurement_id: str) -> ApiResponse:
        return self._request("GET", f"/v2/users/{quote(user_id, safe='')}/measurements/"
                             f"{quote(measurement_id, safe='')}/comparisons")

    def compare_pair(self, user_id: str, reference_id: str, target_id: str, method: int) -> ApiResponse:
        query = urlencode(dict(reference_id=reference_id, target_id=target_id, method=method))
        return self._request("GET", f"/v2/users/{quote(user_id, safe='')}/comparisons?{query}")

    def set_baseline(self, user_id: str, measurement_id: str) -> ApiResponse:
        return self._request(
            "PUT", f"/v2/users/{quote(user_id, safe='')}/baseline",
            body=json.dumps({"measurement_id": measurement_id}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

    def analyze(self, video: Path, user_id: str, captured_at: datetime,
                on_waiting: Callable[[], None]) -> ApiResponse:
        media_type = {".mp4": "video/mp4", ".mov": "video/quicktime"}[video.suffix.lower()]
        query = urlencode({
            "pipeline": "daily",
            "user_id": user_id,
            "captured_at": captured_at.isoformat(),
        })
        with video.open("rb") as stream:
            return self._request(
                "POST", f"/v2/analyses?{query}", body=stream, on_sent=on_waiting,
                headers={"Content-Type": media_type,
                         "Content-Length": str(os.fstat(stream.fileno()).st_size)},
            )

    def _request(self, method: str, path: str, *, body: BinaryIO | bytes | None = None,
                 headers: dict[str, str] | None = None,
                 on_sent: Callable[[], None] | None = None) -> ApiResponse:
        connection_type = (http.client.HTTPSConnection if self.url.scheme == "https"
                           else http.client.HTTPConnection)
        connection = connection_type(self.url.hostname, self.url.port,
                                     timeout=self.connect_timeout)
        try:
            connection.connect()
            connection.sock.settimeout(self.response_timeout)
            connection.request(method, path, body=body,
                               headers={"Accept": "application/json", **(headers or {})})
            if on_sent is not None:
                on_sent()
            response = connection.getresponse()
            payload = response.read()
            encoding = response.headers.get_content_charset() or "utf-8"
            try:
                text = payload.decode(encoding, errors="replace")
            except LookupError:
                text = payload.decode("utf-8", errors="replace")
            return ApiResponse(response.status, text, response.getheader("X-Analysis-Mode"))
        finally:
            connection.close()
