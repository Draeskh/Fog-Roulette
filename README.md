# Fog Roulette

This was made by Draeskh and ClaudeAI

Copyright Draeskh, 22.12.26, licensed under the [EUPL](https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12)

---

**Prototype.** A Windows desktop app that picks a random character for your next game and keeps
track of your progress, lives and statistics.

## Run

You need Windows and [Python 3](https://www.python.org/downloads/).

```
pip install pillow
python fog_roulette.py
```

## Gamemodes

Choose the gamemode in the drop-down menu above the portrait. Each one keeps its own progress,
settings and statistics for every list.

In each of them you decide how characters are chosen, with the button in the lower left corner of
the portrait: **rolling**, **in order** (the next character of the grid is selected for you when
one is completed; sort the grid to change the order) or **free picking** (click the one you want). Settings > Gameplay also has *Free Picking
While Rolling*.

- **Roulette:** roll a character and play it. One win completes it, and completed characters are
  not rolled again. With Lives on, every loss costs a life.
- **Matchpoint Roulette:** a character needs several wins to be completed (3 by default).
  - *Losses Cost Wins:* a loss takes one win away. At 0 wins it costs a life, if Lives are on.
  - *Completion Required:* you stay on a character until it has all its wins.
- **Checkpoint Roulette:** no lives. A win completes a character, and every 5 completed characters
  set a checkpoint. A loss opens all characters again that were completed since the last one
  (orange tick).
  - *Checkpoint Distance:* how many characters it takes.
  - *Matchpoint Required:* a character needs several wins (3 by default) to be completed.
    The portrait shows its wins, with the checkpoints underneath.
  - *Losses Cost Wins:* with that, a loss only takes one win; at 0 wins you fall back to the
    checkpoint.
  - *Completion Required:* you stay on a character until you win with it.
  - *Losses Cost Checkpoints:* a loss right after a checkpoint takes the checkpoint itself.
  - *Own Checkpoints:* you set them yourself, 3 per run by default.
  - *Growing Distance:* every checkpoint is one character further than the last.

## Add characters

No character images are included. Open **Settings > Characters** and add a folder or zip file
with your own images, named with a number and the character's name:

```
01 The Trapper.png
02 The Wraith.png
```

The number only sets the order. Settings explains the format in full, including alternate styles.

## Build and test

- `build_exe.bat` builds the program folder `dist\FogRoulette`. The .exe gets the icon you chose
  in Settings; to give it another one, put your own `app_icon.ico` next to the script. It
  also packs in the zips and sounds from your own `%APPDATA%\FogRoulette` folder.
- **Settings > Appearance > App Icon > Create Desktop Shortcut** makes a shortcut that always shows
  the icon you chose, without a new build.
- `run_tests.bat` runs the tests.

A guide to the code is at the top of `fog_roulette.py`.

## Third-party

The bundled Roboto font is licensed under the Apache License 2.0
(`fogroulette/fonts/LICENSE-Roboto.txt`).
