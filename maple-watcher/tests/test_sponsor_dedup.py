"""A 馬天 still on screen must be announced once, however long it stays there.

Run: python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watcher  # noqa: E402

# 2026-11-30: a quiet afternoon, the 馬天 line stayed in the system area for
# over 15 minutes and was posted again every 15 minutes (with a role ping):
#   13:33:47 / 13:48:49 / 14:03:50 偵測到馬天：{'time': '13:33', 'name': '叧刂氵出'}
#   16:30:03 / 16:45:05            偵測到馬天：{'time': '16:30', 'name': '抓著馬尾輸出'}
CASE_1333 = ("13:33", "叧刂氵出")
CASE_1630 = ("16:30", "抓著馬尾輸出")


def announced(seen, sightings):
    """Feed (seconds, stamp, name) sightings; return the seconds that are new."""
    out = []
    for sec, stamp, name in sightings:
        with mock.patch.object(watcher.time, "monotonic", return_value=1000.0 + sec):
            if seen.check_and_add(stamp, name):
                out.append(sec)
    return out


class SponsorStillOnScreenTest(unittest.TestCase):
    def test_line_on_screen_for_30_minutes_is_announced_once(self):
        for stamp, name in (CASE_1333, CASE_1630):
            with self.subTest(stamp=stamp):
                scans = [(sec, stamp, name) for sec in range(0, 30 * 60, 2)]
                self.assertEqual(announced(watcher.Seen(), scans), [0])

    def test_forgotten_15_minutes_after_last_seen(self):
        stamp, name = CASE_1333
        scans = ([(sec, stamp, name) for sec in range(0, 10 * 60, 2)]  # on screen 10 min
                 + [(10 * 60 + 15 * 60 + 1, stamp, name)])             # back 15 min later
        self.assertEqual(announced(watcher.Seen(), scans), [0, 25 * 60 + 1])

    def test_different_sponsor_in_the_same_minute_is_announced(self):
        scans = [(0, "13:33", "叧刂氵出"), (2, "13:33", "抓著馬尾輸出"), (4, "13:33", "叧刂氵出")]
        self.assertEqual(announced(watcher.Seen(), scans), [0, 2])


if __name__ == "__main__":
    unittest.main()
