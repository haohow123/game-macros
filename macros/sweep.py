"""Sweep: play an action sequence, then strafe one way and back, repeatedly.

Default reproduces the original Core Keeper "dig" macro:
right click, left click, hold D 0.5s, hold A 0.5s.
"""

import argparse

from common import Macro, add_common_args, parse_sequence


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--actions", default="rclick,lclick",
                   help="comma-separated actions each cycle; 'lclick'/'rclick' "
                        "for mouse, anything else is a key (default: rclick,lclick)")
    p.add_argument("--keys", nargs=2, default=["d", "a"], metavar=("OUT", "BACK"),
                   help="keys to strafe out and back (default: d a)")
    p.add_argument("--hold", type=float, default=0.5,
                   help="seconds to hold each strafe key (default: 0.5)")
    p.add_argument("--interval", type=float, default=0.1,
                   help="extra pause between cycles (default: 0.1)")
    add_common_args(p)
    args = p.parse_args()
    actions = parse_sequence(args.actions)

    def step(m: Macro) -> None:
        if not m.play(actions):
            return
        for key in args.keys:
            if not m.hold([key], args.hold):
                return
        m.sleep(args.interval)

    Macro(args.stop_key, args.start_delay).run(step)


if __name__ == "__main__":
    main()
