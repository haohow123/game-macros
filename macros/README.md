# game-macros

Small, configurable keyboard/mouse macros for games on Windows.
Originally written for Core Keeper, but nothing is game-specific: keys,
timings and action sequences are all command-line options.

## Setup

Requires Python 3.9+.

```
pip install -r requirements.txt
```

## Usage

Every script waits a few seconds after launch so you can switch to the game
window, then loops until you press the stop key.

- **Stop:** `F8` (change with `--stop-key`)
- **Emergency stop:** slam the mouse into any screen corner
- Held keys are always released when the macro stops.

Run any script with `--help` to see all options.

### autoclick.py — repeated clicking

```
python autoclick.py                          # left click every 0.1s
python autoclick.py --button right --interval 0.5
```

### sweep.py — action + strafe back and forth

Each cycle: play `--actions`, hold the first key, then hold the second key.

```
python sweep.py                              # rclick, lclick, hold D, hold A
python sweep.py --actions lclick --keys right left --hold 1
```

### patrol.py — zigzag walk + click + periodic action

Each step holds forward + a side key and clicks. The side flips every
`--steps` steps. Every `--every` seconds the `--special` sequence is played.

```
python patrol.py                             # W+A/W+D zigzag, every 15s: 5, rclick, 1
python patrol.py --special "e" --every 30 --steps 10
python patrol.py --forward "" --special ""   # only strafe A/D and click
```

### Action sequences

`--actions` and `--special` take comma-separated tokens:
`lclick`, `rclick`, or any key name pyautogui understands
(`a`, `1`, `space`, `shift`, `f1`, ...).

Common options for all scripts:

| Option | Default | Meaning |
|---|---|---|
| `--stop-key` | `f8` | hotkey that stops the macro |
| `--start-delay` | `3` | seconds before starting |

## Notes

- If the game runs as administrator, run the terminal as administrator too,
  otherwise Windows blocks the simulated input.
- Some games read raw input and ignore simulated keys/clicks.
- Use responsibly. Automating input may break the terms of service of online
  games. These are intended for single-player use.

## License

MIT
