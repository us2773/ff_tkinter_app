"""Read capture time from MP4/MOV container metadata."""

from datetime import datetime
import json
from pathlib import Path
import subprocess


def read_capture_time(video: Path) -> datetime | None:
    # The input is a local MP4/MOV file. The caller handles a missing ffprobe.
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
                "-show_entries", "format_tags=com.apple.quicktime.creationdate,creation_time",
                "-of", "json", "-i", str(video),
            ],
            check=True, capture_output=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        tags = json.loads(result.stdout).get("format", {}).get("tags", {})
        # The explicit capture tag can preserve the camera's original offset.
        value = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time")
        if not value:
            return None
        captured_at = datetime.fromisoformat(value.strip())
    except (subprocess.SubprocessError, ValueError):
        return None
    return captured_at if captured_at.utcoffset() is not None else None
