"""The watcher must survive errors instead of dying silently under pythonw.

Run: python -m unittest discover -s tests

Runs the real main() with the window, capture and OCR faked. Nothing real is
touched: the log goes to a temp file, the startup shortcut path and the state
file are redirected, and the single-instance mutex is faked so this also runs
while the background watcher is up.
"""

import sys
import tempfile
import time as real_time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watcher  # noqa: E402

RealHornDedup = watcher.HornDedup

# 2026-11-29: real error from windows-capture when the window was hidden or
# destroyed between find_window() and WindowGrabber() (switching characters).
CAPTURE_ERROR = Exception("Capture session threw an exception: "
                          "Failed to convert item to `GraphicsCaptureItem`")


class FakeGrabber:
    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.closed = mock.Mock(is_set=lambda: False, set=lambda: None)

    def latest(self):
        return Image.new("RGB", (40, 40)), real_time.monotonic()

    def stop(self):
        pass


class MainLoopSurvivesErrorsTest(unittest.TestCase):
    def run_main(self, grabber_results, ocr_results, max_sleeps=12):
        """Run main() until it has slept `max_sleeps` times, then stop it."""
        sleeps = []

        def fake_sleep(sec):
            sleeps.append(sec)
            if len(sleeps) >= max_sleeps:
                raise KeyboardInterrupt  # main() logs '已停止。' and returns

        grabbers = iter(grabber_results)

        def fake_grabber(hwnd):
            r = next(grabbers, None)
            if isinstance(r, BaseException):
                raise r
            return FakeGrabber(hwnd)

        ocr_calls = []

        def fake_ocr(img):
            ocr_calls.append(1)
            r = ocr_results[len(ocr_calls) - 1] if len(ocr_calls) <= len(ocr_results) else []
            if isinstance(r, BaseException):
                raise r
            return r

        with tempfile.TemporaryDirectory() as d:
            log_path = Path(d) / "chat.log"
            kernel32 = mock.Mock()
            kernel32.GetLastError.return_value = 0  # mutex is free
            with mock.patch.object(watcher, "LOG_PATH", log_path), \
                 mock.patch.object(watcher, "STARTUP_LNK", Path(d) / "x.lnk"), \
                 mock.patch.object(watcher, "load_config", return_value={"until": ""}), \
                 mock.patch.object(watcher, "HornDedup", lambda path: RealHornDedup()), \
                 mock.patch.object(watcher.ctypes, "windll", mock.Mock(kernel32=kernel32)), \
                 mock.patch.object(watcher, "user32", mock.Mock(IsWindow=lambda h: True)), \
                 mock.patch.object(watcher, "find_window", return_value=0x123), \
                 mock.patch.object(watcher, "WindowGrabber", side_effect=fake_grabber), \
                 mock.patch.object(watcher, "ocr_lines", side_effect=fake_ocr), \
                 mock.patch.object(watcher.time, "sleep", side_effect=fake_sleep), \
                 mock.patch.object(watcher, "_error_logged_at", {}), \
                 mock.patch.object(sys, "argv", ["watcher.py", "--dry-run"]):
                watcher.main()
            return log_path.read_text(encoding="utf-8"), len(ocr_calls)

    def test_capture_failure_while_switching_characters_is_retried(self):
        log, ocr_calls = self.run_main([CAPTURE_ERROR, CAPTURE_ERROR, "ok"], [])
        self.assertIn("連接視窗 0x123 時發生錯誤", log)
        self.assertIn("GraphicsCaptureItem", log)
        self.assertEqual(log.count("GraphicsCaptureItem`\n"), 1)  # same error logged once
        self.assertIn("已連接楓之谷視窗 0x123", log)
        self.assertGreater(ocr_calls, 0)  # kept scanning after reconnecting
        self.assertIn("已停止。", log)

    def test_unexpected_error_in_scan_is_logged_and_watching_continues(self):
        boom = OSError("Image dimensions are too large!")
        log, ocr_calls = self.run_main(["ok", "ok"], [boom, []])
        self.assertIn("監控時發生錯誤", log)
        self.assertIn("Traceback", log)
        self.assertIn("Image dimensions are too large!", log)
        self.assertEqual(log.count("已連接楓之谷視窗 0x123"), 2)  # reconnected after the error
        self.assertGreater(ocr_calls, 1)
        self.assertIn("已停止。", log)


class LogErrorTest(unittest.TestCase):
    def test_same_error_is_logged_at_most_every_10_minutes(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(watcher, "LOG_PATH", Path(d) / "chat.log"), \
                mock.patch.object(watcher, "_error_logged_at", {}):
            t = [1000.0]
            with mock.patch.object(watcher.time, "monotonic", lambda: t[0]):
                for sec in (0, 1, 599, 600, 601):
                    t[0] = 1000.0 + sec
                    watcher.log_error("監控", ValueError("x"))
                watcher.log_error("監控", ValueError("different"))
            log = (Path(d) / "chat.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("ValueError: x"), 2)  # at 0 and 600
        self.assertEqual(log.count("ValueError: different"), 1)


if __name__ == "__main__":
    unittest.main()
