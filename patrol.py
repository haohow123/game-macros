"""Patrol: walk in a zigzag while clicking, with a periodic extra action.

Each step holds FORWARD + current side key briefly, then left-clicks.
After STEPS steps the side flips (e.g. A -> D -> A ...).
Every EVERY seconds the --special sequence is played.

Default reproduces the original Core Keeper "click" macro:
W+A / W+D zigzag, 7 steps per side, and every 15s: press 5, right click, press 1.
"""

import argparse
import time

import pyautogui

from common import Macro, add_common_args, parse_sequence


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--forward", default="w",
                   help="key held on every step; pass '' to disable (default: w)")
    p.add_argument("--sides", nargs=2, default=["a", "d"], metavar=("SIDE1", "SIDE2"),
                   help="side keys to alternate between (default: a d)")
    p.add_argument("--steps", type=int, default=7,
                   help="steps before switching side (default: 7)")
    p.add_argument("--step-time", type=float, default=0.1,
                   help="seconds to hold movement keys per step (default: 0.1)")
    p.add_argument("--interval", type=float, default=0,
                   help="extra pause after each click (default: 0)")
    p.add_argument("--special", default="5,rclick,1",
                   help="periodic action sequence; '' to disable (default: 5,rclick,1)")
    p.add_argument("--every", type=float, default=15,
                   help="seconds between special actions (default: 15)")
    add_common_args(p)
    args = p.parse_args()
    special = parse_sequence(args.special)
    state = {"step": 0, "side": 0, "last_special": time.monotonic()}

    def step(m: Macro) -> None:
        now = time.monotonic()
        if special and now - state["last_special"] >= args.every:
            print("執行特殊動作:", ",".join(special))
            state["last_special"] = now
            if not m.play(special):
                return

        keys = [k for k in (args.forward, args.sides[state["side"]]) if k]
        if keys and not m.hold(keys, args.step_time):
            return
        pyautogui.click()

        state["step"] += 1
        if state["step"] >= args.steps:
            state["step"] = 0
            state["side"] ^= 1
        m.sleep(args.interval)

    Macro(args.stop_key, args.start_delay).run(step)


if __name__ == "__main__":
    main()
