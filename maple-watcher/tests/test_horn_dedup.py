"""Megaphone dedup regression tests. Run: python -m unittest discover -s tests

Fixtures marked "real" are OCR results copied from chat.log. Every duplicate or
missed megaphone seen in Discord should be added here before changing the logic.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watcher  # noqa: E402

# ---- real fixtures, 2026-11-29: [(seconds since first scan, OCR text)] -------

# The same 04:13 megaphone was posted every 5 minutes while it stayed visible.
CASE_0413_STILL_ON_SCREEN = [
    (0, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬天嗎:("),
    (300, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
    (600, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
    (900, "〔04:13〕<最嘟嘟>肆嘟嘟c:【…亅這ㄍ時間點有拨拨麻麻放或集窅馬夭嗎:("),
]

# Posted twice: the first read missed the colon so the sender came out as '',
# the second read it as '倪眼中的我'.
CASE_1440_SENDER_MISSED = [
    (0, "〔14:40〕<飛在天派門徒>倪眼中的我CH.05·叼里亅有馬天集窅嗎??"),
    (144, "〔14:40〕<飛在天派門徒>倪眼中的我〕〕:叼里亅有馬夭集窅嗎??"),
]

# Two different people fundraising in the same minute: both must be announced.
ROW_1735_A = "〔17:35〕<混沌倫殺手>小恆:升等亅了!亅我好愛等馬天集窅一250E"
ROW_1735_B = "〔17:35〕<超明星*>鼠尼:集窅找仙女冰雷第一仙女小恆"
CASE_1735_TWO_PEOPLE_SAME_MINUTE = [(0, ROW_1735_A), (35, ROW_1735_B)]

# 18:01 posted twice: in the second read the next row's stamp came out as
# ':01〕' and that row was glued onto this message. 18:03 is a new message from
# the same person and must be announced (no per-sender cooldown).
ROW_1801 = "〔18:01〕<戟國第一劍>鶴紈帼永〕〔〕·馬天集一100e預計1830撒"
ROW_1801_NEXT_HOURLESS = ":01〕愛吃香菜披薩使用神祕方塊將咶痛的根源〕的等提為傅說·"
ROW_1803 = "〔18:03〕<戟國第一劍>鶴紈帼永〕〔〕·馬天集窅一100e我自出200e預計1830前集窅完"
CASE_1801_GLUED_ROW_THEN_1803 = [
    (0, ROW_1801),
    (8, ROW_1801 + ROW_1801_NEXT_HOURLESS),
    (156, ROW_1803),
]

# 2026-11-28 23:42 - 2026-11-29 00:22: ten separate megaphones (mostly one
# person reposting near-identical text), each posted at its own minute. All ten
# must be announced. 23:42/23:43 and 23:44/23:54 are one stamp digit apart.
REAL_REPOSTS = [
    (0, "〔23:42〕<根源的支配者>waLAIWEiii〕:【幸心亅過點馬天集窅一200E"),
    (64, "〔23:43〕<根源的支配者>waLAIWEiii28:【亅過點馬天集窅一200E"),
    (129, "〔23:44〕<根源的支配者>waLAIWEiii:【幸心亅馬天集窅一180E"),
    (325, "23:47〕<艮源的支配者亠;iii1:巴厮亅我帶了一匹小寵物馬回來了~亅馬天集窅一180E"),
    (733, "〔23:54〕<根源的支配者>waLAIWEiii28啈心亅馬天集窅一180E"),
    (901, "〔23:57〕<根源的支配者>waLAIWEiii:【命亅亅馬天集窅一18一喊到00差太多就放棄了3Q"),
    (1007, "〔23:58〕<根源的支配者>waLAIWEiii28馬天集窅一170E有點進展了"),
    (1308, "〔00:03〕<根源的支配者>waLAIWEiii〕:【高彡色稜鏡亅馬天集窅一160E"),
    (1705, "〔00:10〕<根源的支配者>waLAIWEiii〕:馬天集窅一70E滿了就'"),
    (2401, "〔00:22〕<七日怪物公園看守者>蘑菇退谷〕:馬天集一299e"),
]

# ---- synthetic: a message without the keyword, right above a fundraising one
ROW_1800_NO_KEYWORD = "〔18:00〕<咖啡>愛吃香菜披薩:有人要組隊打王嗎"


def run_scans(dedup, scans, t0=1_000_000.0):
    """Feed (seconds, message text) scans through keyword detection + dedup."""
    results = []
    for sec, text in scans:
        msgs = [{"time": watcher.parse_stamp(text), "text": text, "y": None}]
        evs = watcher.find_horn_keywords(msgs, ["集資"])
        assert len(evs) == 1, text
        with mock.patch.object(watcher.time, "time", return_value=t0 + sec):
            results.append(dedup.is_new(evs[0]["time"], evs[0]["text"]))
    return results


class _Img:
    height = 400


def horn_rows(rows):
    """OCR rows of the megaphone area -> messages, via the real horn_messages()."""
    lines = ([(watcher.HORN_HEADER, 50)] + [(t, 70 + 20 * i) for i, t in enumerate(rows)]
             + [("全體 隊伍 聯盟", 380)])
    return watcher.horn_messages(_Img(), lines)


def run_frames(dedup, frames, t0=1_000_000.0):
    """Feed (seconds, [OCR rows]) frames through the whole megaphone path.
    Returns, per frame, the stamps that would be posted to Discord."""
    posted = []
    for sec, rows in frames:
        evs = watcher.find_horn_keywords(horn_rows(rows), ["集資"])
        with mock.patch.object(watcher.time, "time", return_value=t0 + sec):
            posted.append([ev["time"] for ev in evs if dedup.is_new(ev["time"], ev["text"])])
    return posted


class SameMessageTest(unittest.TestCase):
    def test_same_message_still_on_screen_is_announced_once(self):
        self.assertEqual(run_scans(watcher.HornDedup(), CASE_0413_STILL_ON_SCREEN),
                         [True, False, False, False])

    def test_sender_missed_in_one_read_is_still_the_same_message(self):
        self.assertEqual(run_scans(watcher.HornDedup(), CASE_1440_SENDER_MISSED), [True, False])
        self.assertEqual(run_scans(watcher.HornDedup(), CASE_1440_SENDER_MISSED[::-1]),
                         [True, False])

    def test_two_people_in_the_same_minute_are_both_announced(self):
        self.assertEqual(run_scans(watcher.HornDedup(), CASE_1735_TWO_PEOPLE_SAME_MINUTE),
                         [True, True])

    def test_glued_row_is_same_message_and_next_message_is_announced(self):
        self.assertEqual(run_scans(watcher.HornDedup(), CASE_1801_GLUED_ROW_THEN_1803),
                         [True, False, True])

    def test_two_unstamped_rows_glued_on_is_still_the_same_message(self):
        glued = ROW_1801 + "整批收購帳號整批裝備收道產5200全服賣幣2900w官方Wei666" + "速度退谷整裝收購秒打款安全第一"
        self.assertEqual(run_scans(watcher.HornDedup(), [(0, ROW_1801), (2, glued)]),
                         [True, False])

    def test_letters_read_as_stamp_digits_are_not_reannounced(self):
        for bad in ("〔l8:01〕", "〔I8:01〕", "〔18:0l〕", "〔18:O1〕"):
            with self.subTest(stamp=bad):
                misread = bad + ROW_1801[len("〔18:01〕"):]
                self.assertEqual(run_scans(watcher.HornDedup(), [(0, ROW_1801), (2, misread)]),
                                 [True, False])

    def test_real_reposts_one_digit_apart_are_all_announced(self):
        """Each repost is scanned when it appears, with the earlier ones still
        on screen (up to 4 visible), and every one must be announced once."""
        dedup, got = watcher.HornDedup(), []
        for i, (sec, text) in enumerate(REAL_REPOSTS):
            visible = REAL_REPOSTS[max(0, i - 3): i + 1]
            got.append(run_scans(dedup, [(sec, t) for _, t in visible]))
        self.assertEqual(got, [[False] * (len(g) - 1) + [True] for g in got])


class SegmentationTest(unittest.TestCase):
    def test_hourless_stamp_row_starts_its_own_message(self):
        msgs = horn_rows([ROW_1801, ROW_1801_NEXT_HOURLESS])
        self.assertEqual([m["time"] for m in msgs], ["18:01", "18:01"])
        self.assertEqual(msgs[0]["text"], ROW_1801)

    def test_hourless_stamp_after_minute_59_rolls_the_hour(self):
        msgs = horn_rows(["〔18:59〕<a>b:hello", ":00〕<c>d:world"])
        self.assertEqual([m["time"] for m in msgs], ["18:59", "19:00"])

    def test_wrapped_continuation_row_is_still_glued(self):
        msgs = horn_rows(["〔18:01〕<戟國第一劍>鶴紈帼永〕〔〕·馬天集一100e", "預計1830撒"])
        self.assertEqual(len(msgs), 1)

    def test_fundraiser_with_lost_hour_below_non_keyword_message(self):
        hourless = ":01〕" + ROW_1801[len("〔18:01〕"):]
        frames = [(0, [ROW_1800_NO_KEYWORD, ROW_1801]),
                  (2, [ROW_1800_NO_KEYWORD, hourless]),
                  (4, [ROW_1800_NO_KEYWORD, ROW_1801])]
        self.assertEqual(run_frames(watcher.HornDedup(), frames), [["18:01"], [], []])

    def test_second_person_same_minute_with_lost_hour_is_still_announced(self):
        hourless_b = ":35〕" + ROW_1735_B[len("〔17:35〕"):]
        frames = [(0, [ROW_1735_A, hourless_b]), (2, [ROW_1735_A, ROW_1735_B])]
        self.assertEqual(run_frames(watcher.HornDedup(), frames), [["17:35", "17:35"], []])


class PersistenceTest(unittest.TestCase):
    def test_message_on_screen_for_over_an_hour_is_not_reannounced(self):
        text = CASE_0413_STILL_ON_SCREEN[0][1]
        scans = [(sec, text) for sec in range(0, 3 * 3600, 600)]  # every 10 min, 3 h
        self.assertEqual(run_scans(watcher.HornDedup(), scans),
                         [True] + [False] * (len(scans) - 1))

    def test_same_stamp_after_being_gone_for_an_hour_is_new(self):
        text = CASE_0413_STILL_ON_SCREEN[0][1]
        self.assertEqual(run_scans(watcher.HornDedup(), [(0, text), (3601, text)]),
                         [True, True])

    def test_state_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "horn_seen.json"
            self.assertEqual(run_scans(watcher.HornDedup(path), CASE_1440_SENDER_MISSED[:1]),
                             [True])
            self.assertEqual(run_scans(watcher.HornDedup(path), CASE_1440_SENDER_MISSED[1:]),
                             [False])

    def test_long_visible_message_survives_restart(self):
        """'seen' refreshes are saved, so a restart after >1h on screen doesn't re-post."""
        text = CASE_0413_STILL_ON_SCREEN[0][1]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "horn_seen.json"
            first = run_scans(watcher.HornDedup(path), [(s, text) for s in range(0, 3600, 600)])
            self.assertEqual(first, [True] + [False] * 5)
            self.assertEqual(run_scans(watcher.HornDedup(path), [(4000, text)]), [False])

    def test_bad_state_files_are_ignored(self):
        old_format = [{"sender": "", "snippet": "倪眼中的我", "amount": None, "pending": None,
                       "alert": 1.0, "seen": 1.0, "times": ["14:40"]}]
        wrong_types = [{"time": 1, "body": None, "seen": "x"}, "str", 5]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "horn_seen.json"
            for content in (json.dumps(old_format, ensure_ascii=False), json.dumps(wrong_types),
                            json.dumps({"a": 1}), "not json"):
                with self.subTest(content=content):
                    path.write_text(content, encoding="utf-8")
                    dedup = watcher.HornDedup(path)
                    self.assertEqual(dedup.items, [])
                    self.assertEqual(run_scans(dedup, CASE_1440_SENDER_MISSED), [True, False])


if __name__ == "__main__":
    unittest.main()
