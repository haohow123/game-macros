"""MapleStory (TW) chat watcher.

Captures the MapleStory chat window with Windows Graphics Capture (works even
when the window is covered by other windows, but not when minimized), OCRs it
with the built-in Windows OCR, and posts to a Discord webhook when someone
sponsors a special performance ("贊助了特別演出").

It only reads pixels from the screen. It never touches the game process.
"""

import argparse
import ctypes
import difflib
import io
import json
import os
import re
import sys
import threading
import time
import traceback
import urllib.request
import uuid
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

import winocr
from PIL import Image
from windows_capture import Frame, InternalCaptureControl, WindowsCapture

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
LOG_PATH = HERE / "chat.log"
WINDOW_CLASS = "MapleStoryClassTW"
OCR_LANG = "zh-Hant-TW"

# OCR often drops or garbles "贊" and misreads some name characters, so the
# pattern anchors on "助了特別演出" and takes the text after the timestamp as
# the (approximate) character name.
SPONSOR_RE = re.compile(
    r"(?P<time>\d{1,2}[:：]\d{2})[^\w<]{0,3}"
    r"(?P<name>[^\s<>〔〕\[\]]{1,16}?)"
    r"(?:贊|讚|朁|替|賛)?助了特別演出"
)

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass  # e.g. chat.log locked by another program: never let logging kill the watcher


ERROR_LOG_EVERY = 10 * 60  # log a repeating error at most this often (seconds)
_error_logged_at: dict[str, float] = {}


def log_error(where: str, exc: BaseException) -> None:
    """Log an exception with its traceback; the same error at most once per 10 min.

    Runs under pythonw, which has no console: without this, any error the
    main loop doesn't handle kills the watcher with no trace at all.
    """
    key = f"{where}|{type(exc).__name__}|{exc}"
    now = time.monotonic()
    if now - _error_logged_at.get(key, -ERROR_LOG_EVERY) < ERROR_LOG_EVERY:
        return
    _error_logged_at[key] = now
    tb = "".join(traceback.format_exception(exc)).rstrip()
    log(f"{where}時發生錯誤（同樣的錯誤 10 分鐘內只記一次）：\n{tb}")


def find_window(which: str) -> int | None:
    """Return hwnd of the MapleStory chat ('chat' = smallest) or main window."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value == WINDOW_CLASS and user32.IsWindowVisible(hwnd):
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            found.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        return None
    found.sort()
    return found[0][1] if which == "chat" else found[-1][1]


class WindowGrabber:
    """Keeps the latest frame of a window via Windows Graphics Capture."""

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        self._lock = threading.Lock()
        self._frame: Image.Image | None = None
        self._stamp = 0.0
        self.closed = threading.Event()
        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd)

        @cap.event
        def on_frame_arrived(frame: Frame, control: InternalCaptureControl):
            bgra = frame.frame_buffer
            img = Image.fromarray(bgra[:, :, [2, 1, 0]].copy(), "RGB")
            with self._lock:
                self._frame, self._stamp = img, time.monotonic()

        @cap.event
        def on_closed():
            self.closed.set()

        self._control = cap.start_free_threaded()

    def latest(self) -> tuple[Image.Image | None, float]:
        with self._lock:
            return self._frame, self._stamp

    def stop(self) -> None:
        try:
            self._control.stop()
        except Exception:
            pass


SCALE = 3          # upscale before OCR; small game font reads much better
CROP_TOP = 24      # skip the very top strip (window title / overlays)


def ocr_lines(img: Image.Image) -> list[tuple[str, int]]:
    """OCR the image; return (text, top-y in original pixels) per visual row.

    OCR sometimes splits one chat row into several pieces (e.g. around the
    'CH.07' badge in megaphone messages); pieces on the same row are merged
    back together left-to-right.
    """
    big = img.convert("L").resize((img.width * SCALE, img.height * SCALE), Image.LANCZOS)
    res = winocr.recognize_pil_sync(big.convert("RGBA"), OCR_LANG)
    pieces = []
    for line in res["lines"]:
        top = min(w["bounding_rect"]["y"] for w in line["words"]) / SCALE
        left = min(w["bounding_rect"]["x"] for w in line["words"]) / SCALE
        pieces.append((top, left, line["text"].replace(" ", "")))
    pieces.sort()
    rows: list[list] = []  # [top, [(left, text), ...]]
    for top, left, text in pieces:
        if rows and abs(top - rows[-1][0]) <= 4:
            rows[-1][1].append((left, text))
        else:
            rows.append([top, [(left, text)]])
    return [("".join(t for _, t in sorted(parts)), int(top)) for top, parts in rows]


def ocr_text(img: Image.Image) -> list[str]:
    return [t for t, _ in ocr_lines(img)]


ROW_HEIGHT = 16  # chat row pitch in pixels
# (crop width fraction, zoom) combos for re-reading one row. Windows OCR is
# erratic on small ASCII names ('waLAIWEiii' -> 'hA工iii'); each combo fails
# differently, so reading the row several ways and voting is much more reliable.
ROW_VARIANTS = [(1.0, 3), (1.0, 4), (0.75, 4), (0.75, 5), (0.6, 5)]
_name_cache: dict[tuple[str, str], str] = {}


def reocr_row_variants(img: Image.Image, y: int) -> list[str]:
    texts = []
    for frac, k in ROW_VARIANTS:
        row = img.crop((0, max(0, y - 2), int(img.width * frac),
                        min(img.height, y + ROW_HEIGHT - 1)))
        big = row.convert("L").resize((row.width * k, row.height * k), Image.LANCZOS)
        res = winocr.recognize_pil_sync(big.convert("RGBA"), OCR_LANG)
        texts.append("".join(line["text"].replace(" ", "") for line in res["lines"]))
    return texts


def voted_name(img: Image.Image, y: int, extract, fallback: str, cache_key: str) -> str:
    """Re-read row `y` several ways, extract a name from each, return the most common."""
    key = (cache_key, fallback)
    if key in _name_cache:
        return _name_cache[key]
    cands = [extract(t) for t in reocr_row_variants(img, y)] + [fallback]
    cands = [c for c in cands if len(c) >= 2]
    best = max(set(cands), key=lambda c: (cands.count(c), len(c))) if cands else fallback
    if cands.count(best) < 2:  # no agreement between reads: keep what we had
        best = fallback
    if len(_name_cache) > 300:
        _name_cache.clear()
    _name_cache[key] = best
    return best


def sponsor_name_from_row(text: str) -> str:
    """Name from a row like '〔00:20〕waLAIWEiii贊助了特別演出…' (tolerant of OCR damage)."""
    m = TIME_PREFIX_RE.match(text)
    body = re.sub(r"^\W+", "", text[m.end():] if m else text)
    cut = re.search(r"(?:贊|讚|朁|替|賛|锜)?助|了特|牜|特別|\d分|[|!！]", body)
    return (body[:cut.start()] if cut else body)[:16]


def crop_system_area(img: Image.Image, lines: list[tuple[str, int]]) -> Image.Image:
    """Crop to the '系統' section: from the top down to the '喇叭' header."""
    bottom = next((y - 4 for t, y in lines if t == "喇叭" and y > CROP_TOP + 20), None)
    if bottom is None:
        bottom = img.height // 4
    return img.crop((0, CROP_TOP, img.width, bottom))


HORN_HEADER = "喇叭"
TAB_BAR_WORDS = ("全體", "隊伍", "聯盟")  # the tab row under the megaphone area
# OCR often prepends a stray char to the stamp ("t23:13〕", "100:10〕").
TIME_PREFIX_RE = re.compile(r"^.{0,3}?(\d{1,2})[:：](\d{2})")
# Letters OCR reads in place of digits inside a stamp ("〔l8:01〕" -> 18:01).
STAMP_DIGIT_FIX = str.maketrans("lI|Oo", "11100")
# A megaphone stamp whose hour was lost, e.g. ':01〕愛吃…' (2026-11-29 18:01).
HOURLESS_STAMP_RE = re.compile(r"^.{0,2}?[:：](\d{2})\s*[〕\]）)]")


def parse_stamp(text: str, prev_time: str | None = None) -> str | None:
    """'HH:MM' of a megaphone row that starts a message, else None.

    A stamp that lost its hour takes the hour of the message above it
    (`prev_time`), so the row isn't glued onto that message as a continuation.
    """
    m = TIME_PREFIX_RE.match(text[:6].translate(STAMP_DIGIT_FIX) + text[6:])
    if m:
        return f"{m[1]}:{m[2]}"
    m = HOURLESS_STAMP_RE.match(text)
    if m and prev_time:
        ph, pm = (int(x) for x in prev_time.split(":"))
        hour = ph if int(m[1]) >= pm else (ph + 1) % 24
        return f"{hour:02d}:{m[1]}"
    return None


def stamp_in_range(stamp: str, start: datetime, end: datetime) -> bool:
    """True if a chat stamp 'HH:MM' falls within [start, end], to the minute.

    Stamps carry no date, so the range wraps at midnight (00:01 is after
    23:58). Only meaningful for ranges shorter than a day.
    """
    h, m = (int(x) for x in stamp.split(":"))
    s = h * 60 + m
    a = start.hour * 60 + start.minute
    b = end.hour * 60 + end.minute
    return (s - a) % 1440 <= (b - a) % 1440


# Keyword -> regex tolerant of OCR misreads. On the purple megaphone background
# 資 is read as 窅 or dropped entirely ("馬天集一70E").
KEYWORD_PATTERNS = {
    "集資": r"集[資窅賫貸咨姿賁]|馬[天夭]集|集.?[-一－~]\s*\d{2,4}\s*[Ee]",
}
# Fundraising amount like "-200E" / "一170E"; 2+ digits so a misread "0E" is ignored.
AMOUNT_RE = re.compile(r"[-一－~]\s*(\d{2,4})\s*[Ee]")


def keyword_regex(k: str) -> re.Pattern:
    return re.compile(KEYWORD_PATTERNS.get(k, re.escape(k)))


def parse_amount(text: str) -> int | None:
    m = AMOUNT_RE.search(text)
    return int(m[1]) if m else None


def horn_bounds(img: Image.Image, lines: list[tuple[str, int]]) -> tuple[int, int] | None:
    """(top, bottom) pixel rows of the megaphone area, or None if not found."""
    header = next((y for t, y in lines if t == HORN_HEADER and y > CROP_TOP + 20), None)
    if header is None:
        return None
    bottom = next((y - 2 for t, y in lines
                   if y > header + 10 and any(w in t for w in TAB_BAR_WORDS)), img.height)
    return header, bottom


def crop_horn_area(img: Image.Image, lines: list[tuple[str, int]]) -> Image.Image:
    b = horn_bounds(img, lines)
    top, bottom = b if b else (img.height // 4, img.height // 2)
    return img.crop((0, top - 2, img.width, bottom))


def horn_messages(img: Image.Image, lines: list[tuple[str, int]]) -> list[dict]:
    """Group megaphone-area rows into messages; each starts with a [HH:MM] stamp."""
    b = horn_bounds(img, lines)
    if not b:
        return []
    top, bottom = b
    msgs: list[dict] = []
    for text, y in lines:
        if not top + 10 < y < bottom:
            continue
        stamp = parse_stamp(text, msgs[-1]["time"] if msgs else None)
        if stamp:
            msgs.append({"time": stamp, "text": text, "y": y})
        elif msgs:
            msgs[-1]["text"] += text  # wrapped continuation line
        # rows before the first timestamp belong to a message scrolled off the top
    return msgs


def sender_name(text: str) -> str:
    """Best-effort sender ID from '[HH:MM] <medal> NAME CH.xx : message'.

    OCR mangles this a lot (e.g. 'waLAIWEiii', 'waLAIWEiii28', ';iii1' for the
    same player, or '' when the colon is missed), so it is only logged for
    reference and never used to decide whether a message was already sent.
    """
    body = TIME_PREFIX_RE.sub("", text, count=1)
    body = re.sub(r"<[^<>]*>", "", body)                  # <medal>
    body = re.sub(r"<[一-鿿]+[^\w]?", "", body)  # <medal whose '>' was missed
    if not re.search(r"[:：]", body):
        # colon not read: fall back to a leading run of letters/digits (ASCII IDs)
        m = re.match(r"[\W_]*([A-Za-z0-9]{3,})", body)
        return re.sub(r"\d+$", "", m[1]) if m else ""
    head = re.split(r"[:：]", body, maxsplit=1)[0]
    return re.sub(r"^[\W_]+|[\W_\d]+$", "", head)[:20]


def horn_body(text: str) -> str:
    """Message text without the [HH:MM] stamp and punctuation, for comparison."""
    return re.sub(r"[\W_]", "", TIME_PREFIX_RE.sub("", text, count=1))


def coverage(a: str, b: str) -> float:
    """Share of the shorter text that also appears (in order) in the longer one.

    Unlike a plain similarity ratio this stays high when one read has the next
    message glued on (OCR missed that message's stamp): 0.649 -> 1.0 for the
    18:01 case in tests/test_horn_dedup.py.
    """
    short, long_ = sorted((a, b), key=len)
    if not short:
        return 0.0
    sm = difflib.SequenceMatcher(None, short, long_, autojunk=False)
    return sum(blk.size for blk in sm.get_matching_blocks()) / len(short)


class HornDedup:
    """Announce each megaphone message exactly once.

    A message is identified by its [HH:MM] stamp plus its text, never by the
    OCR'd sender name, which is too unstable ('', a real name, or garbage for
    the same message). Two reads are the same message when the stamps match
    and `coverage()` of their texts >= SAME_COVER (real reads of one message:
    0.95-1.0; two people in the same minute: 0.17).

    Stamps must match exactly. Tolerating a one-digit stamp difference was
    tried and dropped: real reposts like waLAIWEiii's 23:42/23:43 and
    23:44/23:54 are near-identical text one digit apart and were swallowed,
    while no real one-digit stamp misread has been seen. A duplicate post is
    better than a missed one.

    Every new message is announced; there is no per-sender cooldown.
    State is saved to disk so restarts don't re-announce what is on screen.
    """

    SAME_COVER = 0.8
    KEEP = 60 * 60   # forget a message once it hasn't been seen for an hour
    SAVE_EVERY = 60  # how often to persist 'seen' refreshes of messages on screen

    def __init__(self, path: Path | None = None):
        self.path = path
        self.items: list[dict] = []  # each: {"time": "HH:MM", "body": str, "seen": epoch}
        self._saved_at = 0.0
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.items = [i for i in data if isinstance(i, dict)
                              and isinstance(i.get("time"), str)
                              and isinstance(i.get("body"), str)
                              and isinstance(i.get("seen"), (int, float))]
            except Exception:
                self.items = []

    def _save(self, now: float) -> None:
        self._saved_at = now
        if self.path:
            self.path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")

    def _same(self, it: dict, msg_time: str, body: str) -> bool:
        return it["time"] == msg_time and coverage(it["body"], body) >= self.SAME_COVER

    def is_new(self, msg_time: str, text: str) -> bool:
        """True (and remember it) the first time a message is seen."""
        now = time.time()
        self.items = [i for i in self.items if now - i["seen"] < self.KEEP]
        body = horn_body(text)
        for it in self.items:
            if self._same(it, msg_time, body):
                it["seen"] = now  # still on screen: keep remembering it
                if now - self._saved_at >= self.SAVE_EVERY:
                    self._save(now)
                return False
        self.items.append({"time": msg_time, "body": body, "seen": now})
        self._save(now)
        return True


def find_horn_keywords(msgs: list[dict], keywords: list[str],
                       img: Image.Image | None = None) -> list[dict]:
    """Messages containing any keyword (one event per message, first keyword wins).

    With `img`, the header row (where the sender ID is) is re-read at higher zoom.
    """
    out = []
    for m in msgs:
        for k in keywords:
            hit = keyword_regex(k).search(m["text"])
            if hit:
                pos = hit.start()
                # A snippet around the keyword; the full row may include a
                # neighbouring message when OCR misses a header line.
                snippet = m["text"][max(0, pos - 15): pos + 25]
                sender = sender_name(m["text"])
                if img is not None and m.get("y") is not None:
                    sender = voted_name(img, m["y"], sender_name, sender,
                                        "horn:" + m["time"])
                out.append(dict(m, keyword=k, snippet=snippet, sender=sender,
                                amount=parse_amount(m["text"][pos:])))
                break
    return out


def find_sponsors(lines: list, img: Image.Image | None = None) -> list[dict]:
    """Find sponsor announcements. `lines` is [(text, y)] (or plain [text]).

    With `img`, the row holding the name is re-read at higher zoom for a
    more accurate name.
    """
    rows = [(l, None) if isinstance(l, str) else l for l in lines]
    text, starts = "", []
    for t, _ in rows:  # messages wrap across rows; join before matching
        starts.append(len(text))
        text += t
    events = []
    for m in SPONSOR_RE.finditer(text):
        ev = {"time": m["time"].replace("：", ":"), "name": m["name"]}
        idx = max(i for i, s in enumerate(starts) if s <= m.start("name"))
        y = rows[idx][1]
        if img is not None and y is not None:
            ev["name"] = voted_name(img, y, sponsor_name_from_row, ev["name"],
                                    "sponsor:" + ev["time"])
        events.append(ev)
    return events


class Seen:
    """Dedupe events across frames; OCR may read the same name slightly differently."""

    def __init__(self, ttl: float = 15 * 60):
        self.ttl = ttl
        self.items: list[tuple[float, str, str]] = []

    def check_and_add(self, t: str, key: str, min_ratio: float = 0.4) -> bool:
        """True if (time, key) is new; key is compared fuzzily to absorb OCR noise.

        An item is forgotten `ttl` after it was last seen, not first seen: on a
        quiet server the 馬天 line can stay on screen for over 15 minutes and
        was re-posted every 15 minutes (2026-11-30 13:33 and 16:30).
        """
        now = time.monotonic()
        self.items = [i for i in self.items if now - i[0] < self.ttl]
        for i, (_, seen_t, seen_key) in enumerate(self.items):
            if seen_t == t and difflib.SequenceMatcher(None, seen_key, key).ratio() >= min_ratio:
                self.items[i] = (now, seen_t, seen_key)  # still on screen: keep remembering
                return False
        self.items.append((now, t, key))
        return True


def post_discord(webhook: str, content: str, role_id: str = "",
                 image: Image.Image | None = None) -> None:
    """Post to a Discord webhook, optionally pinging a role and attaching a PNG."""
    if role_id:
        content = f"<@&{role_id}> {content}"
    payload = {
        "content": content,
        "allowed_mentions": {"roles": [role_id] if role_id else []},
    }
    headers = {"User-Agent": "maple-watcher/1.0"}
    if image is None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    else:
        buf = io.BytesIO()
        image.save(buf, "PNG")
        boundary = uuid.uuid4().hex
        parts = [
            (f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
             f"Content-Type: application/json\r\n\r\n").encode() + json.dumps(payload).encode("utf-8"),
            (f'--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="chat.png"\r\n'
             f"Content-Type: image/png\r\n\r\n").encode() + buf.getvalue(),
        ]
        body = b"\r\n".join(parts) + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(webhook, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def format_message(ev: dict) -> str:
    return f"🎪 **{ev['time']}** 馬天\n贊助者 {ev['name']}"


def format_horn_message(ev: dict) -> str:
    amt = f"（-{ev['amount']}E）" if ev.get("amount") is not None else ""
    head = f"💰 **{ev['time']}** 有人在喇叭{ev['keyword']}{amt}"
    return f"{head}\n> …{ev['snippet']}…"


STARTUP_LNK = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Startup\maple-watcher.lnk"


def expired(until: str) -> bool:
    """True once the 'until' date (inclusive, YYYY-MM-DD) has passed."""
    return bool(until) and datetime.now().date() > datetime.strptime(until, "%Y-%m-%d").date()


def finish(until: str) -> None:
    log(f"活動已結束（設定到 {until}），停止監控並移除開機自動啟動。")
    STARTUP_LNK.unlink(missing_ok=True)


ENV_PATH = HERE / ".env"


def load_env() -> None:
    """Load KEY=VALUE lines from .env into os.environ (real env vars take precedence)."""
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        sys.exit(f"找不到設定檔 {CONFIG_PATH}。")
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def main() -> None:
    p = argparse.ArgumentParser(description="MapleStory chat watcher")
    p.add_argument("--window", choices=["chat", "main"], default="chat",
                   help="capture the popped-out chat window (default) or the main game window")
    p.add_argument("--interval", type=float, default=2.0, help="seconds between OCR scans")
    p.add_argument("--dry-run", action="store_true", help="don't post to Discord, just print")
    p.add_argument("--test-discord", action="store_true", help="send a test message and exit")
    args = p.parse_args()

    cfg = load_config()
    load_env()
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not args.dry_run and not webhook.startswith("https://discord.com/api/webhooks/"):
        sys.exit(".env 的 DISCORD_WEBHOOK_URL 沒設定或格式不對，請參考 .env.example。")

    until = str(cfg.get("until", "")).strip()
    role_id = os.environ.get("DISCORD_MENTION_ROLE_ID", "").strip()
    attach = bool(cfg.get("attach_screenshot", True))
    horn_keywords = [k for k in cfg.get("horn_keywords", ["集資"]) if k]

    if args.test_discord:
        img = None
        hwnd = find_window(args.window)
        if attach and hwnd:
            g = WindowGrabber(hwnd)
            for _ in range(30):
                img, _stamp = g.latest()
                if img is not None:
                    break
                time.sleep(0.1)
            g.stop()
        if img is not None:
            img = crop_system_area(img, ocr_lines(img))
        post_discord(webhook, "✅ maple-watcher 測試訊息：連線成功！", role_id, img)
        print("已送出測試訊息。")
        return

    # Only one watcher at a time (e.g. auto-start + manual run.bat would double-post).
    kernel32 = ctypes.windll.kernel32
    _mutex = kernel32.CreateMutexW(None, False, "Local\\maple-watcher")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        print("maple-watcher 已經在執行中（可能是開機自動啟動的那個），這個視窗不用開。")
        return

    if expired(until):
        finish(until)
        return

    seen = Seen()
    horn_dedup = HornDedup(HERE / "horn_seen.json")
    first_scan = True
    last_scan_at: datetime | None = None  # when the last scanned frame was captured

    def was_already_there(ev_time: str) -> bool:
        """On the first scan after connecting: was this message in the chat before?

        At startup, everything on screen is old. After a reconnect (the game
        recreates the chat window, e.g. when switching characters) only what is
        older than our last scan is: a message stamped since then may have come
        in during the switch (2026-11-30 00:06: such a 馬天 was never sent).
        Messages already sent are filtered out by the dedup before this, but
        only while it still remembers them, so after a longer gap (or if the PC
        clock went back) everything on screen counts as old, as at startup.
        """
        now = datetime.now()
        if last_scan_at is None or not (
                timedelta(0) <= now - last_scan_at <= timedelta(seconds=seen.ttl)):
            return True
        # 1 minute of slack each side for the PC clock vs the game's stamps
        return not stamp_in_range(ev_time, last_scan_at - timedelta(minutes=1),
                                  now + timedelta(minutes=1))

    def notify(kind: str, ev: dict, msg: str, shot_fn, mention: bool = True) -> None:
        log(f"偵測到{kind}：{ev}")
        if args.dry_run:
            print("[dry-run] " + msg, flush=True)
            return
        try:
            post_discord(webhook, msg, role_id if mention else "",
                         shot_fn() if attach else None)
            log("已發送到 Discord")
        except Exception as e:
            log(f"Discord 發送失敗：{e}")

    grabber = None
    waiting_logged = False
    last_window_check = time.monotonic()
    log("監控開始，等待楓之谷視窗…")
    try:
        while True:
            try:
                if expired(until):
                    finish(until)
                    break
                if grabber is not None and not user32.IsWindow(grabber.hwnd):
                    grabber.closed.set()  # on_closed doesn't always fire; check directly
                # The game sometimes recreates the chat window (new hwnd). Re-check
                # every 10s and switch if a better match (the chat window) appears.
                if grabber is not None and time.monotonic() - last_window_check > 10:
                    last_window_check = time.monotonic()
                    best = find_window(args.window)
                    if best and best != grabber.hwnd:
                        log(f"偵測到新的聊天室視窗 {hex(best)}，切換過去")
                        grabber.closed.set()
                if grabber is None or grabber.closed.is_set():
                    if grabber is not None:
                        grabber.stop()
                        grabber = None
                        log("已中斷目前的視窗，重新尋找…")
                    hwnd = find_window(args.window)
                    if not hwnd:
                        if not waiting_logged:
                            print("找不到楓之谷視窗，每 10 秒重試…", flush=True)
                            waiting_logged = True
                        time.sleep(10)
                        continue
                    waiting_logged = False
                    try:
                        grabber = WindowGrabber(hwnd)
                    except Exception as e:
                        # The window can be hidden or destroyed between find_window()
                        # and here, e.g. while switching characters: capture then
                        # fails with "Failed to convert item to GraphicsCaptureItem".
                        log_error(f"連接視窗 {hex(hwnd)} ", e)
                        time.sleep(2)
                        continue
                    first_scan = True  # don't re-post messages already in the chat
                    log(f"已連接楓之谷視窗 {hex(hwnd)}")
                    time.sleep(1)

                img, stamp = grabber.latest()
                if img is None or time.monotonic() - stamp > 30:
                    print("收不到畫面（視窗是否最小化？）", flush=True)
                    time.sleep(args.interval)
                    continue

                frame_at = datetime.now() - timedelta(seconds=time.monotonic() - stamp)
                lines = ocr_lines(img)
                for ev in find_sponsors(lines, img):
                    if not seen.check_and_add(ev["time"], ev["name"]):
                        continue
                    if first_scan and was_already_there(ev["time"]):
                        log(f"[連接前已存在，略過] {ev}")
                        continue
                    notify("馬天", ev, format_message(ev),
                           lambda: crop_system_area(img, lines))

                for ev in find_horn_keywords(horn_messages(img, lines), horn_keywords, img):
                    # each message once, identified by its stamp + text (not the sender)
                    if not horn_dedup.is_new(ev["time"], ev["text"]):
                        continue
                    if first_scan and was_already_there(ev["time"]):
                        log(f"[連接前已存在，略過] {ev}")
                        continue
                    notify("喇叭關鍵字", ev, format_horn_message(ev),
                           lambda: crop_horn_area(img, lines), mention=False)
                first_scan = False
                last_scan_at = frame_at
                time.sleep(args.interval)
            except Exception as e:
                # Anything unexpected: record it, reconnect, keep watching.
                log_error("監控", e)
                if grabber is not None:
                    grabber.stop()
                    grabber = None
                time.sleep(5)
    except KeyboardInterrupt:
        log("已停止。")
    finally:
        if grabber:
            grabber.stop()


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if isinstance(e.code, str):  # sys.exit("message"): pythonw would drop it
            log(e.code)
        raise
    except Exception as e:
        log_error("啟動", e)
        raise
