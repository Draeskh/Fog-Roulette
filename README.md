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

## Games

The drop-down menu in the upper left corner shows everything (**All Games**) or only one game. Its
entries come from the `game` in the resource files. With a game chosen, you only see and roll its
characters, and only lists with something of it are offered. The progress of a list is the same in
every game.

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

- **Loadout Randomizer:** *Roll All* picks a character first, then four perks and two of its add-ons.
  - *Roll Character, Roll Add-Ons, Roll Perks:* roll only that part. Another character clears the
    add-ons, the perks stay.
  - *Locks:* a locked card stays when you reroll.
  - *Three lists:* the character, the perks and the add-ons each have their own list. Click a card to
    show its list in the grid.
  - *Limited Rerolls:* 3 per loadout by default.
  - *Same Perk / Add-On More Than Once:* off by default.
  - *No Perk / Add-On Repetition:* what you won with is not picked again until you press Reset.
    The crossed out R buttons on the portrait switch it. With Matchpoint Required, a second click
    turns the R into two dice (*Reroll Allowed*): it can come again until the character is completed.
    Settings also has *Per Character*: every perk or add-on can be played once with each
    character. *Losses Use Them Up* (on by default) says whether a loss counts too.
  - *Add-Ons by Character:* on by default. Off: every add-on can be picked for every character.
  - *Lives, Completion Progress and Matchpoint Required* work as in the other gamemodes and count for
    the character.

## Add characters

No character images are included. Open **Settings > Resources** and add a folder or zip file
with your own images. Every folder or zip needs a small resource file, `fog_roulette.json`, that is
read first. **Create Resource File** in Settings makes it for you. This is the least it says:

```json
{
  "fog_roulette_resource": true,
  "type": "characters"
}
```

The type is `characters`, `perks`, `equipment`, `addons` or one of your own (**Settings > Resources >
Custom Resource Types**, for example `maps`). With `false`, or without the file, the folder or
zip is not read. Everything else is optional:

```json
{
  "fog_roulette_resource": true,
  "format": 1,
  "name": "My Game Complete",
  "game": "My Game",
  "version": "1.0",
  "author": "Me",
  "description": "Everything in one zip",
  "contents": [
    { "type": "characters", "folder": "characters" },
    { "type": "perks", "folder": "perks" },
    { "type": "equipment", "folder": "equipment" }
  ]
}
```

Every gamemode shows characters at first. **Settings > Gameplay > Resource Types** lets it show
the other types as well, or instead.

### Add-ons of a character

Add-ons (or perks and so on) can belong to one character: they get its name as a tag, and Loadout
Randomizer only picks them for that character. Either assign a list to a character (**Settings >
Resources > Lists > Assign to Character**), or put them into a subfolder and assign that in the
resource file (**Assign Subfolders** writes it for you):

```json
{ "type": "addons", "folder": "addons/The Trapper", "character": "The Trapper" }
```

Perks that belong to nobody can be picked for every character. Add-ons have to be assigned: without the
tag of the rolled character they are not picked, unless *Add-Ons by Character* is off
(**Settings > Gameplay**).

### More about the file

`contents` replaces `type` when there are several types, each in its own subfolder. `name` is the
name shown in the app. `format` is the version of this layout and stays 1.

Name every image with a number and the name of the character, perk or equipment:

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
