"""Read and write capture time in video container metadata."""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


CAPTURE_TIME_TAG = "com.apple.quicktime.creationdate"


def write_capture_time(video: Path, captured_at: datetime, ffmpeg: str) -> None:
    video = video.resolve()
    try:
        with TemporaryDirectory(dir=video.parent) as directory:
            tagged = Path(directory) / video.name
            subprocess.run(
                [
                    ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file",
                    "-f", "mov", "-i", str(video), "-map", "0", "-c", "copy",
                    "-movflags", "use_metadata_tags",
                    "-metadata", f"{CAPTURE_TIME_TAG}={captured_at.isoformat()}",
                    "-metadata", f"creation_time={captured_at.astimezone(timezone.utc).isoformat()}",
                    str(tagged),
                ],
                check=True, capture_output=True, timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            # Keep the original until the tagged file is ready.
            tagged.replace(video)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(
            f"撮影日時を動画に記録できませんでした。元の動画は保存されています：{video}"
        ) from exc


def read_capture_time(video: Path) -> datetime | None:
    # The input is a local MP4/MOV file. The caller handles a missing ffprobe.
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
                "-show_entries", f"format_tags={CAPTURE_TIME_TAG},creation_time",
                "-of", "json", "-i", str(video),
            ],
            check=True, capture_output=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        tags = json.loads(result.stdout).get("format", {}).get("tags", {})
        # The explicit capture tag can preserve the camera's original offset.
        value = tags.get(CAPTURE_TIME_TAG) or tags.get("creation_time")
        if not value:
            return None
        captured_at = datetime.fromisoformat(value.strip())
    except (subprocess.SubprocessError, ValueError):
        return None
    return captured_at if captured_at.utcoffset() is not None else None
