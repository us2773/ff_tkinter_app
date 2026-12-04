from datetime import datetime
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from ff_tkinter_app.infrastructure.video_metadata import read_capture_time


class VideoMetadataTests(unittest.TestCase):
    @patch("ff_tkinter_app.infrastructure.video_metadata.subprocess.run")
    def test_capture_tag_preserves_its_offset_and_takes_priority(self, run):
        run.return_value.stdout = json.dumps({"format": {"tags": {
            "com.apple.quicktime.creationdate": "2026-12-03T09:00:00+0900",
            "creation_time": "2026-12-04T00:00:00Z",
        }}})
        path = Path("撮影 動画.mov").resolve()
        timestamp = read_capture_time(path)
        self.assertEqual(timestamp.isoformat(), "2026-12-03T09:00:00+09:00")
        self.assertEqual(run.call_args.args[0][-2:], ["-i", str(path)])

    @patch("ff_tkinter_app.infrastructure.video_metadata.subprocess.run")
    def test_container_creation_time_accepts_utc(self, run):
        run.return_value.stdout = json.dumps({"format": {"tags": {"creation_time": "2026-12-03T00:00:00Z"}}})
        self.assertEqual(read_capture_time(Path("video.mp4")), datetime.fromisoformat("2026-12-03T00:00:00Z"))

    @patch("ff_tkinter_app.infrastructure.video_metadata.subprocess.run")
    def test_absent_invalid_or_offsetless_capture_time_requires_input(self, run):
        for tags in ({}, {"creation_time": "invalid"}, {"creation_time": "2026-12-03"},
                     {"com.apple.quicktime.creationdate": "2026-12-03T09:00:00",
                      "creation_time": "2026-12-04T00:00:00Z"}):
            with self.subTest(tags=tags):
                run.return_value.stdout = json.dumps({"format": {"tags": tags}})
                self.assertIsNone(read_capture_time(Path("video.mov")))

    @patch("ff_tkinter_app.infrastructure.video_metadata.subprocess.run")
    def test_probe_timeout_leaves_capture_time_unavailable(self, run):
        run.side_effect = subprocess.TimeoutExpired("ffprobe", 5)
        self.assertIsNone(read_capture_time(Path("video.mp4")))
