"""Shared helpers: stop hotkey, interruptible sleep, safe key holding."""

import argparse
import threading

import keyboard
import pyautogui

# pyautogui sleeps 0.1s after every call by default, which silently slows
# every macro down. Timing is controlled explicitly by each script instead.
pyautogui.PAUSE = 0
# Slamming the mouse into a screen corner aborts the macro (emergency stop).
pyautogui.FAILSAFE = True


def add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--stop-key", default="f8",
                        help="hotkey that stops the macro (default: f8)")
    parser.add_argument("--start-delay", type=float, default=3,
                        help="seconds to wait before starting, so you can switch "
                             "to the game window (default: 3)")


def parse_sequence(text: str) -> list[str]:
    """'5,rclick,1' -> ['5', 'rclick', '1']"""
    return [t.strip() for t in text.split(",") if t.strip()]


class Macro:
    """Runs a step function in a loop until the stop hotkey is pressed."""

    def __init__(self, stop_key: str, start_delay: float):
        self.stop_key = stop_key
        self.start_delay = start_delay
        self._stop = threading.Event()
        self._held: set[str] = set()

    @property
    def running(self) -> bool:
        return not self._stop.is_set()

    def sleep(self, seconds: float) -> bool:
        """Sleep, waking early if stopped. Returns True if still running."""
        if seconds > 0:
            self._stop.wait(seconds)
        return self.running

    def hold(self, keys: list[str], seconds: float) -> bool:
        """Hold several keys together for `seconds`, always releasing them."""
        try:
            for k in keys:
                pyautogui.keyDown(k)
                self._held.add(k)
            return self.sleep(seconds)
        finally:
            for k in keys:
                pyautogui.keyUp(k)
                self._held.discard(k)

    def play(self, sequence: list[str], gap: float = 0.1) -> bool:
        """Play tokens in order: 'lclick' / 'rclick' click, anything else is a key."""
        for token in sequence:
            if not self.running:
                return False
            if token == "lclick":
                pyautogui.click(button="left")
            elif token == "rclick":
                pyautogui.click(button="right")
            else:
                pyautogui.press(token)
            self.sleep(gap)
        return self.running

    def run(self, step) -> None:
        keyboard.add_hotkey(self.stop_key, self._stop.set)
        print(f"{self.start_delay:g} 秒後開始，請切換到遊戲視窗。"
              f"按 {self.stop_key.upper()} 結束（或把滑鼠甩到螢幕角落緊急停止）。")
        try:
            if self.sleep(self.start_delay):
                while self.running:
                    step(self)
            print("已停止。")
        except pyautogui.FailSafeException:
            print("滑鼠移到螢幕角落，緊急停止。")
        except KeyboardInterrupt:
            print("Ctrl+C，已停止。")
        finally:
            for k in list(self._held):
                pyautogui.keyUp(k)
            keyboard.unhook_all()
