"""Auto-clicker: click a mouse button repeatedly."""

import argparse

import pyautogui

from common import Macro, add_common_args


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--button", choices=["left", "right", "middle"], default="left",
                   help="mouse button to click (default: left)")
    p.add_argument("--interval", type=float, default=0.1,
                   help="seconds between clicks (default: 0.1)")
    add_common_args(p)
    args = p.parse_args()

    def step(m: Macro) -> None:
        pyautogui.click(button=args.button)
        m.sleep(args.interval)

    Macro(args.stop_key, args.start_delay).run(step)


if __name__ == "__main__":
    main()
