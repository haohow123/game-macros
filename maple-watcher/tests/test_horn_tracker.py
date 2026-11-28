"""HornTracker regression tests. Run: python -m unittest discover -s tests

Fixtures are real OCR results copied from chat.log.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watcher  # noqa: E402

# 2026-11-29: the same 04:13 megaphone was posted again every 5 minutes
# (04:13, 04:18, 04:23, 04:28) while it was still visible in the chat.
# (scan time in seconds, OCR text of the message)
REPEAT_CASE_2026_11_29 = [
    (0, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬天嗎:("),
    (300, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
    (600, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
    (900, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
]


def run_scans(tracker, scans, t0=1_000_000.0):
    """Feed (seconds, text) scans through the real detection path; return results."""
    results = []
    for sec, text in scans:
        msgs = [{"time": watcher.TIME_PREFIX_RE.match(text).expand(r"\1:\2"),
                 "text": text, "y": None}]
        evs = watcher.find_horn_keywords(msgs, ["集資"])
        assert len(evs) == 1, text
        ev = evs[0]
        with mock.patch.object(watcher.time, "time", return_value=t0 + sec):
            results.append(tracker.check(ev["sender"], ev["snippet"], ev["amount"], ev["time"]))
    return results


class HornTrackerTest(unittest.TestCase):
    def test_same_message_still_on_screen_is_announced_once(self):
        t = watcher.HornTracker(cooldown=5 * 60)
        self.assertEqual(run_scans(t, REPEAT_CASE_2026_11_29), ["new", None, None, None])

    def test_new_message_from_same_sender_after_cooldown_is_announced(self):
        t = watcher.HornTracker(cooldown=5 * 60)
        scans = [(0, "〔04:13〕<最嘟嘟>肆嘟嘟c:馬天集資-200E"),
                 (60, "〔04:14〕<最嘟嘟>肆嘟嘟c:馬天集資-200E"),   # within cooldown
                 (360, "〔04:19〕<最嘟嘟>肆嘟嘟c:馬天集資-200E")]  # new message after cooldown
        self.assertEqual(run_scans(t, scans), ["new", None, "new"])

    def test_amount_change_still_announced(self):
        t = watcher.HornTracker(cooldown=5 * 60)
        scans = [(0, "〔04:13〕<最嘟嘟>肆嘟嘟c:馬天集資-200E"),
                 (30, "〔04:14〕<最嘟嘟>肆嘟嘟c:馬天集資-170E"),
                 (32, "〔04:14〕<最嘟嘟>肆嘟嘟c:馬天集資-170E")]
        self.assertEqual(run_scans(t, scans), ["new", None, "change:200"])

    def test_old_state_file_without_times_field(self):
        t = watcher.HornTracker(cooldown=5 * 60)
        t.items = [{"sender": "肆嘟嘟c", "snippet": "x", "amount": None, "pending": None,
                    "alert": 0.0, "seen": 1_000_000.0}]
        self.assertEqual(run_scans(t, REPEAT_CASE_2026_11_29[:2]), ["new", None])


if __name__ == "__main__":
    unittest.main()
