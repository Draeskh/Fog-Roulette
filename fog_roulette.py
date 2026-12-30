r"""Fog Roulette - desktop app for Windows 11 (Python + tkinter + Pillow).

START HERE. This file starts the app; the code itself is in the fogroulette folder. Below is
first what the app does, then a map of the code, so you can find your way around on your own.

Setup (once):   pip install pillow          Run:   python fog_roulette.py  (or double-click it)
Tests:          run_tests.bat               .exe:  build_exe.bat  (makes dist\FogRoulette\)


WHAT THE APP DOES
-----------------
- Settings (top right) has seven tabs: Characters (resource locations, characters without
  an image, lists), Gameplay (the settings of every gamemode, Undo bar on/off and its time),
  Sound (main switch and volume, and four sound groups - Rolling, Results, Actions,
  Shortcuts - each with its own switch and volume, every sound with its own switch, a
  play button and "File..." to use a WAV file of yours instead), Statistics
  (Match History on/off, Rolling History),
  Appearance (headline, animations, font, location tags, window size and frame, app icon and
  desktop shortcut), Data (Backup & Restore, Problem Log) and About (version, credits).
- Only one copy of the app runs at a time; starting it again brings the open window forward.
- The text uses Roboto Bold by default (bundled in fogroulette\fonts, nothing to install);
  another font can be chosen in Settings > Appearance (applies after a restart).
- Every resource location (folder or zip) needs a resource file, fog_roulette.json. It is read
  first; without it, or when it says "fog_roulette_resource": false, nothing else is read. It also
  says the resource type - characters, perks, equipment, addons, a type of your own, or several in
  their own subfolders - and
  can hold a name, game, version, author and description. Settings > Resources > Create Resource
  File makes it (resources.py explains every entry).
- Lists get the types in them as tags by themselves. A gamemode has slots (all three have
  one), and every slot takes one or more types: only characters at first, Settings > Gameplay >
  Resource Types changes it. Only lists with a chosen type are offered, and only that part of a
  mixed list is shown. All
  Characters, All Perks, All Equipment and All Add-Ons hold everything of their type. Settings >
  Resources > Custom Resource Types makes more types (e.g. Maps), which work the same way. Resource Tags (Settings >
  Appearance, off by default) shows the type on every card.
- Games: the drop-down in the upper left corner. All Games shows everything; every "game" in a
  resource file is an entry of its own. With a game chosen, only its characters (perks ...) are shown and rolled,
  and only lists with something of it are offered. The progress of a list is the same in every game.
- Name every image like "01 The Trapper.png": a number from 0 to 10000, a space (or
  underscore, dash, dot), then the name. The number only sets the order, by its value (2
  comes before 10; 1, 01 and 001 all work). It is shown as "The Trapper". Images named
  differently are skipped.
- Every .zip in %APPDATA%\FogRoulette\resources (your resources folder) is loaded
  automatically as a location by itself (Settings > Resources > Open Resources Folder).
  build_exe.bat builds them into the program, where they are read as built-in zips (see
  Program). Any location can be disabled in Settings without losing its progress.
- Alternate styles: a subfolder called alternates next to the images. "01 The Trapper.png"
  in it is the first alternate, "01 The Trapper_.png" the second, ... and a ! gives an
  alternate its own name ("01 The Trapper!The Krampus.png"). Switch with the little arrows
  button on a character.
- Gamemodes: the drop-down above the main portrait. A gamemode is a set of rules: the buttons
  and bars under the portrait, its own settings, progress, selected character and Statistics.
  Lists and excluded characters are the same in every gamemode. There are four:
  Roulette, described in the next points, Matchpoint Roulette, Checkpoint Roulette and Loadout
  Randomizer.
- Matchpoint Roulette: like Roulette, but a character needs several wins (3 by default) to be
  completed. A small bar in the portrait and a badge on the cards show its wins. Options:
  Losses Cost Wins (the "-1" on the portrait: a loss takes a win; only at 0 wins a life), and Completion Required (the
  padlock on the portrait: no reroll and no other character until this one has all its wins).
- Checkpoint Roulette: no lives. Every 5 completed characters set a checkpoint (flags on the big
  bar); a loss opens the characters again that were completed since the last one (orange ticks).
  Options, all with a shortcut on the
  portrait: Completion Required (padlock: stay on the character until it won), Losses Cost
  Checkpoints ("-C": a loss can take a checkpoint), Own Checkpoints (flag: you set them with a
  button above the shortcuts, 3 per run) and Growing Distance (steps: 5, 6, 7 ... characters).
  Matchpoint Required (the tennis ball next to the dice): several wins complete a character.
  A second click turns it into "-1", Losses Cost Wins: a loss takes only one win, and at 0 wins
  everything since the checkpoint. A third click switches both off. The portrait then has two
  small bars: the wins, and the checkpoints underneath.
- Loadout Randomizer: Roll All picks a character (the big portrait), then four perks (below it) and two
  add-ons (next to it). Only add-ons with the tag of that character are picked (see the next point).
  Roll Character, Roll Add-Ons and Roll Perks roll only that part. Another character clears the
  add-ons; the perks stay. Each card has a little lock: a locked card stays when you reroll. Every slot has
  its own list; a click on its cards shows that list in the grid. Won! and Lost! count for the
  character, with Lives, Completion Progress and Matchpoint Required as in the other gamemodes.
  Options: Limited Rerolls (3), the same perk or add-on more than once, No Perk Repetition and No
  Add-On Repetition (what won is not picked again until Reset), Completion Required. The crossed out R
  above the heart and the trophy (perks) and the one next to the add-ons switch the repetition. With
  Matchpoint Required, a second click turns it into two dice, Reroll Allowed: perks or add-ons can come
  again until the character is completed. A third click switches it off. Settings > Gameplay has a fourth choice, Per
  Character ("1x"): every perk or add-on can be played once with each character
  (Losses Use Them Up, on by default; off: a loss does not count). Add-Ons by Character (on by
  default) switched off: every add-on can be picked for every character, whatever its tag.
- Resources of a character: a list with add-ons (or perks ...) can be assigned to a character
  (Settings > Resources > Lists > Assign to Character), or a subfolder in the resource file (Assign
  Subfolders on a location: "character": "The Trapper"). They get the character as a tag (Character
  Tags, on by default), and Loadout Randomizer only picks them for that one. Perks of nobody fit everyone, add-ons of
  nobody are not picked.
- Choosing characters, in every gamemode but the last (the button in the lower left corner of the portrait, or
  Settings > Gameplay): Rolling (dice); In Order (crossed out dice: the first character of the
  grid begins, in whatever way it is sorted, and the next one is selected when it is completed;
  the Roll button is Next then and skips a character, unless the padlock is on); or Free Picking (arrow: click the one you want). While rolling, only completed cards can be clicked,
  unless Free Picking While Rolling is on (Settings; off by default).
- Roll / Reroll flips through the characters that are not completed yet and slows down
  until one is selected. After the game, press Won! or Lost! for the selected character.
- Completion Progress (optional): Won! also ticks the character off (the button then reads
  "Undo Won") and the progress bar counts them. Lives (optional): a counter under the
  buttons; Lost! also takes one life, and a pop-up appears when the last one is gone. Both
  can be toggled with the little heart and trophy buttons on the main portrait; Won! and
  Lost! work either way.
- Statistics: every Won! and Lost! is recorded with its character, per gamemode and list
  (optionally every roll too). The Statistics button next to Excluded opens it for the open
  gamemode: games, per-character stats,
  win rate, streaks, finished runs, a list filter, CSV export and Reset Statistics (one list).
  Right-click an entry there to delete just that one.
- Click a character to select it (with Free Picking), double-click for Won!, right-click for more
  (exclude it, add it to a list, switch style). Excluded characters are never rolled and not
  counted; the Excluded button next to the list menu brings them back. After Exclude and
  Won! / Lost! an Undo bar appears for a few seconds (6 by default) (Ctrl+Z does the same).
- The search box above the grid shows only the characters whose name contains the text. The
  three-dots button below it sorts the grid: by file number, name, location, not completed first
  or recently added, and in reverse order.
- A location that was moved (or whose drive letter changed) gets a Relocate... button in
  Settings, which keeps its list and progress.
- Every character and every resource location has a permanent id, so renumbering or
  renaming image files keeps their progress, lists, style and history. The same name in
  two locations is two characters with a small location tag (Settings > Appearance >
  Tags on Cards: for same names, on by default, or for all characters); two images with
  the same name in one location make the app ask once: two characters, or one with an
  alternate. Two characters of one name in one location get the file's number in
  their tag ("Killers #03"; Numbers for Same-Name Characters, on by default).
- A character whose image is gone keeps its progress and shows a placeholder picture (drawn
  by the app, nothing is written to your folders). One message after start-up says what
  changed; Settings > Resources can exclude such characters automatically and opens the
  Unmatched Characters window, where a renamed image is linked to its character.
- The version number is at the bottom right; Settings > About shows it, who made the app and
  the license (EUPL).
  It goes up with every change (fogroulette\version.py).
- Animations: the big portrait plays one after a roll (Shockwave by default), a quick version of it
  after a click on a card, another one when a character is completed (Embers), and one
  after Lost! (Hit; not when the loss only took a win in Matchpoint Roulette).
  A checkpoint has its own as well (Raised Flag), and the ticks fall off the cards when
  progress is lost (Falling Ticks). Settings >
  Appearance > Animations offers more, the confetti of earlier versions, and Off.
- Numbers: every card shows its place in the grid (lower left), which changes when the grid is
  sorted another way, and if you like the number of its image file (lower right; the three-dots
  menu above the grid, or Settings > Resources, where Skip Input Zeroes shows 01 as 1).
- Lists: switch the list above the grid; each list has its own excluded characters, and its own
  progress and lives in every gamemode. Settings > Resources > Lists sorts them (by name or number
  of characters), or drag them into an order of your own.
- Keyboard: Space = Roll / Reroll, Enter = Won! (the gamemode decides), Ctrl+Z = Undo (while the Undo bar is
  shown), Ctrl+F = search, Esc in the search box = clear it.

Your data:  %APPDATA%\FogRoulette\state.json    settings, the order of lists and locations
                                                (written safely, with state.json.bak as an
                                                automatic safety copy)
            %APPDATA%\FogRoulette\sound.json    the sound settings
            %APPDATA%\FogRoulette\saves\       <gamemode>\<list>\ with one file per run: its
                                                matches, completed characters and lives, named
                                                "<list>_<gamemode> <date> (<run id>).json"
            %APPDATA%\FogRoulette\locations\   one file per resource location (path, disabled,
                                                same-name answers), "<name> (<location id>).json"
            %APPDATA%\FogRoulette\lists\       one file per list: members and excluded characters,
                                                named "<list name> (<list id>).json"
            %APPDATA%\FogRoulette\characters\  a subfolder per location with one file per
                                                character: "01 The Trapper (<character id>).json"
            %APPDATA%\FogRoulette\statistics\  the Statistics, <gamemode>\ with one file
                                                per list, named "<list name> (<list id>).json"
            %APPDATA%\FogRoulette\resources\   your .zip files (each one a location)
            %APPDATA%\FogRoulette\sounds\      <name>.wav replaces one of the app's own sounds
                                                (chosen with File... in Settings, or dropped in)
            %APPDATA%\FogRoulette\logs\        errors.log, the Problem Log (Settings > Data)
            %APPDATA%\FogRoulette\old data\    copies of files an update had to change
            %APPDATA%\FogRoulette\sound cache\  WAV files made for playing (rebuilt any time)
            %APPDATA%\FogRoulette\shortcut icons\  the icons of the desktop shortcut
            %LOCALAPPDATA%\FogRoulette\cache    picture previews (safe to delete any time)
Program:    build_exe.bat makes the folder dist\FogRoulette (FogRoulette.exe + _internal); the
            .exe gets the icon chosen in Settings (or your own app_icon.ico next to the .bat)
            and "Fog Roulette <version>.zip" to share it. The zips and WAVs of YOUR
            resources and sounds folders (above) are packed into _internal\resources and
            _internal\sounds. The program reads them from there: built-in zips and default
            sounds (config.py, program_folder). A built-in zip and one in your resources
            folder are separate locations even with the same name; Settings can disable
            either (Disable/Enable on every location). A sound in your sounds folder wins
            over the default one. Running as a script, only the folders above are used.


MAP OF THE CODE  (fogroulette folder)
-------------------------------------
The main window is ONE class, FogRoulette in app.py. Its methods are spread over several files
by topic; each of those files holds a "mixin" - a class that only contributes methods - and
FogRoulette inherits from all of them. So inside any of these files, `self` is always the one
main window, and a method from one file can call any method from another one.

  Parts of the main window (mixins)
    app.py        FogRoulette itself: start-up order, the loading window, the main layout,
                  closing the app
    window.py     the borderless window: title bar, moving, resizing, maximize, window sizes,
                  remembering size and position, several monitors, Windows-specific calls
    state.py      saving and loading, backup & restore, the problem log
    locations.py  resource locations (folders and zips), scanning them, alternate styles
    lists.py      lists, adding/removing characters, the Excluded window
    grid.py       the character grid: pictures (made in the background), drawing, the mouse,
                  the search box
    game.py       the roll animation and the Undo bar (the same for every gamemode)
    gamemodes.py  what a gamemode is (the base class), how to add one, and the drop-down that
                  switches between them
    games.py      the drop-down with the games: only the resources and lists of one game
    resource_window.py  the Create / Edit Resource File window, and the resource types of lists
    assign.py     perks, add-ons ... that belong to a character: lists, subfolders, the windows for it
    characters.py permanent ids for characters: matching images to them (renumbered files
                  keep their progress), the files in the characters folder, the location
                  tag and the question about two images with the same name
    saves.py      the save files: every run of every list and gamemode with its matches
    history.py    the history: every Won! / Lost! (and roll) per gamemode and list (one file
                  each in the statistics folder), and the Statistics window (button next to Excluded)
    dialogs.py    message boxes, text input, menus, centring windows
    settings.py   the Settings window with its seven tabs (Characters, Gameplay, Sound,
                  Statistics, Appearance, Data, About)
    settings_cards.py  builds the cards of the Settings window

  The gamemodes (a class each; the main window is self.app there)
    picking.py    how the next character is chosen: rolling, in order or freely (all gamemodes)
    roulette.py   Roulette: Won! / Lost!, completing characters, lives, resetting, its buttons
                  and bars, its pop-ups and finished runs
    matchpoint.py Matchpoint Roulette: several wins complete a character (builds on roulette.py)
    loadout.py    Loadout Randomizer: a character with perks and add-ons (builds on roulette.py)
    checkpoint.py Checkpoint Roulette: a loss goes back to the last checkpoint (builds on roulette.py)

  Helpers without a window of their own
    version.py    the version number, the only place where it is written
    config.py     where files live, the problem log, safe file writing, basic constants
    theme.py      colours and sizes, the screen scale (px / font for sharp high-DPI screens),
                  the app font (Roboto Bold by default; the font files are in fonts\)
    animations.py the animations of the portrait: selected, completed, match lost, checkpoint
    graphics.py   every picture of the interface (rounded cards, frames, icons, symbols),
                  drawn with Pillow
    images.py     the character images: name format, zips, the preview cache, grid pictures
    sound.py      the sound effects: made by the app itself, or WAV files you choose;
                  prepared in a background thread
    widgets.py    hand-drawn widgets: buttons, drop-down, slider, lives panel, title bar,
                  loading window, the Undo bar
    resources.py  the resource file (fog_roulette.json): reading, checking, writing; resource types
    dragging.py   moves the rows of a list with the mouse (the Lists card in Settings)
    portrait.py   the big portrait and the completion bar
    shortcut.py   the desktop shortcut with the icon chosen in Settings (Windows)
    instance.py   lets only one copy of the app run; a second start brings it to the front

  Next to this file
    tests\         the automatic tests (run_tests.bat); tests\README.txt says what they check
    build_exe.bat  builds the program folder with PyInstaller; run_tests.bat runs the tests


WHAT HAPPENS WHEN THE APP STARTS  (FogRoulette.__init__ in app.py, in this order)
  0. main() (bottom of this file) first makes sure no other copy runs (instance.py); a
     second start only brings the running window to the front and quits.
  1. The bundled Roboto font is loaded (theme.py) and the main window is created but kept hidden.
  2. state.json is read (load_look in state.py), the window gets its saved size and position
     (window.py), and the small loading window appears there.
  3. The other files are read (load_state): characters, lists, save files and statistics. The
     sounds start being prepared in the background (sound.py).
  4. All buttons, panels and the grid are built (build_ui in app.py).
  5. Every resource location is read (scan_folder in locations.py). The grid pictures are then
     made by worker threads (grid.py); the loading bar follows their progress. The
     loading window names each step: the files being read, the gamemodes being prepared, every
     resource location, matching the characters, the picture just loaded, the sounds being prepared (app.py,
     loading_state / loading_step).
  6. When everything is ready, the loading window closes and the main window fades in.
After that, tkinter's mainloop waits for clicks and keys and calls the matching methods.

WHAT HAPPENS ON A ROLL  (game.py)
  start_roll picks the winner at random FIRST, then builds a list of 24-32 characters to flip
  through that ends on it. roll_tick shows them one by one with growing pauses (the slowing
  animation); finish_roll shows the result, plays the landing sound and saves.

WHAT HAPPENS ON WON! OR LOST!  (roulette.py)
  mark_completed / lose_life write the game into the Statistics (history.py) and into the run's
  save file (saves.py), complete the character or take a life, save, and offer Undo.

WHEN IS SAVED?  After every change (a click on Won!, a new list, a setting ...) through
  save_state in state.py, and once more when the app is closed. The history has its own
  file, written by save_history in history.py whenever an entry is added or removed.


RULES THAT KEEP THE APP WORKING  (read before changing code)
  - Only the main thread may touch the window or anything of tkinter. The worker threads in
    grid.py only work with Pillow images; the main thread turns them into window pictures.
  - Keep a reference to every PhotoImage (the pictures tkinter shows) for as long as it is
    shown, e.g. in a list or dict. Otherwise Python deletes it and the picture goes blank.
  - Never do slow work directly in a click handler: the window freezes until it is done. Use
    self.after(...) (do it a little later, on the main thread) or the worker threads.
  - Run run_tests.bat after a change; it takes a few minutes and checks the important parts.
"""
import os
import sys

# The app's code is in the fogroulette folder next to this file (also when Python is started
# in a mode that does not look next to the script by itself).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fogroulette  # noqa: E402,F401  (checks first that Pillow is installed)
# Everything is re-exported here, so tools and tests can keep using fog_roulette.<name>.
from fogroulette import config, theme, graphics, images, sound, widgets, app, characters, saves, state  # noqa: E402,F401
from fogroulette.config import *  # noqa: F401,F403
from fogroulette.version import VERSION  # noqa: E402,F401
from fogroulette.theme import *  # noqa: F401,F403
from fogroulette.graphics import *  # noqa: F401,F403
from fogroulette.images import *  # noqa: F401,F403
from fogroulette.sound import *  # noqa: F401,F403
from fogroulette.widgets import *  # noqa: F401,F403
from fogroulette.app import FogRoulette  # noqa: E402
from fogroulette.config import log_error  # noqa: E402
from fogroulette.graphics import export_icon  # noqa: E402
from fogroulette.instance import SingleInstance  # noqa: E402


def main():
    """Starts the app and runs it until the window is closed."""
    def excepthook(kind, value, tb):           # a problem that stops the app still leaves a trace
        """Writes an error that ends the app into the problem log, then shows it as usual."""
        log_error("The app stopped with an error", value)
        sys.__excepthook__(kind, value, tb)
    sys.excepthook = excepthook
    # Only one copy at a time (instance.py). A second start asks the running copy to come to
    # the front and quits at once, before any window is built.
    lock = SingleInstance()
    if not lock.acquire():
        lock.signal_other()
        return
    try:
        window = FogRoulette()                 # builds everything (see "WHAT HAPPENS WHEN ...")
        window.instance = lock
        window.watch_instance()                # answers later starts by showing this window
        window.mainloop()                      # waits for clicks and keys until the window closes
        del window                             # window objects are cleaned up on this thread
        import gc
        gc.collect()
    finally:
        lock.release()                         # (restart_app already did this; no harm twice)


# Runs only when this file is started directly (not when the tests import it).
if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--export-icon":   # used by build_exe.bat
        print("Icon of the .exe file:", export_icon(sys.argv[2]))
        raise SystemExit(0)
    main()
