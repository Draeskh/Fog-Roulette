Fog Roulette Tests
==================

Run them: double-click run_tests.bat (next to fog_roulette.py).
Or in a terminal, in the app folder:   python tests\run_all.py
Only some areas:                       python tests\run_all.py saving lists

What Happens
- Small app windows open and close by themselves. Please don't click into them.
- It takes a few minutes: several areas run at the same time. If something fails then, it gets a
  second try alone, and only that one counts. run_tests.bat --one runs them one after the other.
- Everything runs in temporary folders that are removed afterwards. Your own progress,
  settings, pictures and the resources folder are never read or changed.
- No sound is heard: sounds are made and "played" through a silent stand-in.

The Result
- Every area shows PASS or FAIL. If something fails, the details are in
  tests\last_run.txt; send that file along and the problem can be found quickly.

What Is Tested
- docs       every file, class and function has a description, and the code map at the
             top of fog_roulette.py lists every file
- names      the "01 The Trapper.png" file-name format (number 0 to 10000, sorted by value)
- saving     safe saving, the safety copy, backup & restore, the problem log, one file
             per list (renamed and removed with it, names may repeat), and the move of
             the old "history" folder and errors.log to "statistics" and "logs"
- loadout    Loadout Randomizer: rolling all or one part, locks, rerolls, repetition, its three lists, matches and
             Undo; perks and add-ons that belong to a character (lists and subfolders)
- locations  folders, zips, the resources folder, rescan, alternate styles,
             progress kept when a folder is empty or missing for a while
- resources  the resource file (fog_roulette.json): what it can say and get wrong, in folders and
             zips, locations without one, the types of lists, the Create / Edit window,
             the types a gamemode shows, resource types of your own
- saves      one save file per run with its matches (undo, reset, restart, backups,
             older progress), sound.json and the version file
- lists      own lists, per-list progress and excluded characters, sorting the lists and
             dragging them into another order
- game       rolling, completing, lives, the Game lost and Congratulations pop-ups
- animations every animation of the portrait, when they play, and the choice in Settings
- dropdown   the big menus of the drop-down buttons: size, mouse, keyboard, scrolling
- gamemodes  switching gamemodes: separate progress, settings, selected character and
             Statistics, the same lists and excluded characters, and saves and
             Statistics from before 0.1.6 becoming those of Roulette
- games      the drop-down with the games: which characters and lists it shows, Reset, restart
- matchpoint Matchpoint Roulette: wins per character, Losses Cost Wins, Completion
             Required, the trophy, changing Wins Needed during a run
- checkpoint Checkpoint Roulette: checkpoints, losses, the padlock, its options,
             Undo, the flags and falling ticks, the Statistics
- picking    rolling, in order or free picking, in every gamemode
- review     mistakes found in the code review of 0.1.25: rules, damaged and locked files, windows
- numbers    the number on the character cards: place in the grid, and file number
- window     headline, size presets, dialog placement, Enter on destructive buttons,
             the steps the loading window shows, the icon of the taskbar and of the .exe,
             and the desktop shortcut (in a folder of its own, never on your desktop)
- pictures   parallel loading, the picture cache, memory when resizing
- scrolling  the mouse wheel and touchpad scroll the area under the mouse (grid,
             Settings, Excluded), and a click gives that window the keyboard focus
- sound      every sound effect is made correctly, the sound groups, single sounds
             switched off, group volumes, WAV files instead of the app's sounds (all
             formats, bad files refused, backups), that the Sound tab is saved, and
             the built-in zips and default sounds next to your own folders, and
             disabling / enabling locations (nothing is heard)
- ids        permanent character and location ids: renumbered files keep their
             progress, the same name in two locations (tag) or twice in one (asked
             once), Relocate, backups, the clean start after older versions,
             characters without an image (placeholder, warning, auto-exclude, the
             Unmatched window), the tag options and the version / About, one file per
             character and location (converted from older versions, damaged or lost)
- fonts      Roboto Bold by default, the Font setting, Restart Now, and that only one
             copy of the app runs (a second start brings the first one forward)
- extras     the Undo bar, the search box, the sort menu, the history (Won!/Lost! per character and
             list, rolls, stats, streaks, reset per list, CSV, one file per list), finished
             runs, Relocate, and the window: the header row in a narrow window, menus and
             title bars that are cleaned up

Good moments to run them: after changing the code, and before building a new .exe.
