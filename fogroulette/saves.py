r"""Fog Roulette - The save files: every run of every list, match by match.

WHAT THIS FILE IS FOR
A "run" is one playthrough of a list in one gamemode: it begins with the first Won! or Lost! and lasts until
Reset. Each run has a save file with everything about it: the matches played, which
characters are completed (ticked off) and how many lives are lost. The list's own file
(state.py) only says which characters belong to the list and which are excluded.

SavesMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its methods
run with `self` being the main window.

THE FILES
In the folder "saves" of the app folder (SAVES_DIR in config.py): a subfolder per gamemode, in
it one per list, and in that one file per run, named by the list, the gamemode and when the run
began:
    saves\<gamemode>\<list name> (<list id>)\<list name>_<gamemode> <date> <time> (<run id>).json
    e.g. saves\Roulette\Killers (l8ba521)\Killers_Roulette 2026-12-22 11-52 (r3fa9c2).json
    {"version": 1, "id": <run id>, "mode": <gamemode key>, "list": <list id>,
     "list_name": <its name>,
     "status": "current" for the run the list shows now, "past" once it was reset,
     "result": None while it goes on, then "won", "lost" or "reset" (given up),
     "start", "end": seconds since 1970 (end is None while it goes on),
     "running_since": the list's run_start (see config.new_progress),
     "completed": [ids of the completed characters], "total": characters in play,
     "wins": {<character id>: <wins so far>}, "wins_needed": <to complete one>
             (both only in gamemodes that count wins, matchpoint.py),
     "check": the checkpoints, see config.new_check (only in Checkpoint Roulette),
     "lost": lives lost, "lives": lives at the start (None when Lives were off),
     "matches": [{"char": <character id>, "name": <name shown then>,
                  "result": "won" or "lost", "t": <when>}, ...] oldest first}
A run that was won or lost stays "current" until Reset, because the list still shows it.

SAVES AND STATISTICS
The Statistics (history.py) are a log that can be switched off, reset and cleaned up. The
saves are the game itself, so they are always written. Past runs are only stored for now;
past_runs() reads them for features to come.

IN MEMORY
The progress of a list in a gamemode (config.new_progress; mode.progress(lid) in gamemodes.py)
holds "completed", "wins", "check", "lost" and "run_start", plus "run":
None before the first match, else {"id", "start", "end", "result", "total", "lives",
"matches"} with the meanings above.

MAIN PARTS (in the order they appear)
1. During the game: open_run, add_match, remove_match, close_run.
2. The files: run_data, save_runs, read_current_runs, past_runs, restore_saves,
   delete_saves, replace_char_in_saves.
"""
import copy
import json
import os
import random
import time
from .config import (SAVES_DIR, checked_check, good_time, id_file_path, id_files, id_folder, id_folders, id_of_file, log_error,
                     read_json_file, safe_name, swap_in_check, write_json_safely)

MATCHES_MAX = 5000       # a run keeps at most this many matches (the oldest are dropped)


class SavesMixin:
    """Part of the FogRoulette window class: the runs and their save files.

    In these methods mode is a gamemode object (gamemodes.py) and lid a list id.
    """

    # ---------- 1. During the game ----------
    def open_run(self, mode, lid, start=None):
        """The "run" dict of list lid in mode; a new run is begun when there is none. start:
        when it began (None = now)."""
        prog = mode.progress(lid)
        if prog["run"] is None:
            prog["run"] = {"id": f"r{random.randrange(16 ** 8):08x}", "start": start or time.time(),
                           "end": None, "result": None, "total": None, "lives": None, "matches": []}
        return prog["run"]

    def add_match(self, mode, result, name):
        """Adds a match ("won" or "lost") of character name to the open list's run. Called by
        the gamemode (roulette.py: mark_completed and lose_life), which saves afterwards.
        Returns the match, so Undo can take back exactly this one."""
        run = self.open_run(mode, self.active_list)
        if run["result"] == "won":           # played on, because there are open characters again
            run["result"] = run["end"] = None
        match = {"char": name, "name": self.label_name(name), "result": result, "t": time.time()}
        run["matches"].append(match)
        del run["matches"][:-MATCHES_MAX]
        run["total"] = len(self.characters)
        run["lives"] = mode.run_lives()
        return match

    @staticmethod
    def remove_match(mode, lid, match=None, char=None):
        """Takes a match of list lid's run back: this one (match), or the newest win of
        character char (Undo Won, which can come long after the match)."""
        prog = mode.progress(lid)
        run = prog["run"] if prog else None
        if run is None:
            return
        for i in range(len(run["matches"]) - 1, -1, -1):
            m = run["matches"][i]
            if m is match or (match is None and m["char"] == char and m["result"] == "won"):
                del run["matches"][i]
                return

    def close_run(self, mode, lid):
        """Ends the run of list lid for good (Reset): its file becomes a past run, and the
        next match begins a new one. Called by reset_run (roulette.py) before the completed
        characters and lives are cleared. A failure goes to the problem log and is tried again
        with the next save: the file would still say that this run is going on."""
        prog = mode.progress(lid)
        run = prog["run"]
        if run is None:
            return
        run["result"], run["end"] = run["result"] or "reset", run["end"] or time.time()
        data = copy.deepcopy(self.run_data(mode, lid, "past"))
        try:
            self.write_run(mode, lid, data)
        except (OSError, ValueError, ArithmeticError) as err:
            log_error("Saving a finished run failed", err)
            self.runs_waiting.append((mode, lid, data))      # save_runs tries it again
        self.saves_written.pop((mode.key, lid), None)
        prog["run"] = None

    # ---------- 2. The files ----------
    @staticmethod
    def saves_folder(mode):
        """The folder with the save files of a gamemode: saves\\<its name>."""
        return os.path.join(SAVES_DIR, mode.name)

    def run_path(self, mode, data):
        """The save file for a run's data (makes the list's subfolder when needed)."""
        folder = id_folder(self.saves_folder(mode), data["list"], data.get("list_name") or "")
        began = time.strftime("%Y-%m-%d %H-%M", time.localtime(data["start"]))
        # The list name is cut, so the date always fits (safe_name allows 60 characters).
        name = safe_name(data.get("list_name") or "List")[:20].strip()
        return id_file_path(folder, data["id"], f"{name}_{mode.name} {began}")

    def write_run(self, mode, lid, data):
        """Writes a run's data into its file and returns the path. The file under an older
        name (the list was renamed) is removed."""
        path = self.run_path(mode, data)
        write_json_safely(path, data)
        for old in id_files(os.path.dirname(path), data["id"]):
            if os.path.normcase(old) != os.path.normcase(path):
                os.remove(old)
        return path

    def run_data(self, mode, lid, status="current"):
        """The run of list lid as plain data for its save file (see the module text)."""
        prog = mode.progress(lid)
        run = prog["run"]
        data = {"version": 1, "id": run["id"], "mode": mode.key, "list": lid,
                "list_name": self.lists[lid]["name"],
                "status": status, "result": run["result"], "start": run["start"], "end": run["end"],
                "running_since": prog["run_start"] if status == "current" else None,
                "completed": sorted(prog["completed"]), "total": run["total"],
                "lost": prog["lost"], "lives": run["lives"], "matches": run["matches"]}
        if mode.wins_needed or prog["wins"]:
            data.update(wins=dict(prog["wins"]), wins_needed=mode.wins_needed)
        if mode.checkpoints:
            data["check"] = prog["check"]
        return data

    def save_runs(self):
        """Writes the save file of every run that changed, of all lists and gamemodes. Called by
        save_state (state.py), before the list files. self.saves_written remembers each file's
        path and text, so a click writes one small file. A run that Undo made empty again loses
        its file. Raises OSError/ValueError like save_state expects."""
        while self.runs_waiting:                 # (raises when it fails again; then it stays in here)
            mode, lid, data = self.runs_waiting[0]
            if lid in self.lists:
                self.write_run(mode, lid, data)
            del self.runs_waiting[0]
        for mode in self.modes.values():
            folders = id_folders(self.saves_folder(mode))
            for lid, lst in self.lists.items():
                if lid in folders:
                    id_folder(self.saves_folder(mode), lid, lst["name"])  # follows a renamed list
                prog, key = mode.progress(lid), (mode.key, lid)
                if prog["run"] is None and (prog["completed"] or prog["wins"] or prog["lost"]):
                    self.open_run(mode, lid, prog["run_start"])  # progress from before the saves
                run, old = prog["run"], self.saves_written.get(key)
                if run and not (run["matches"] or prog["completed"] or prog["wins"] or prog["lost"]):
                    run = prog["run"] = prog["run_start"] = None      # everything was undone
                if run is None:
                    if old:
                        self.remove_run_file(mode, lid)
                    continue
                data = self.run_data(mode, lid)
                text = json.dumps(data, sort_keys=True)          # (the list's name is in it too)
                if old is None or old[1] != text:
                    self.saves_written[key] = (self.write_run(mode, lid, data), text)

    def remove_run_file(self, mode, lid):
        """Deletes the file of list lid's current run (and its subfolder when that is empty
        now)."""
        path = self.saves_written.pop((mode.key, lid), ("",))[0]
        folder = id_folders(self.saves_folder(mode)).get(lid)
        try:
            # Looked up by its id: the list (and so the folder) may have a new name by now.
            for p in id_files(folder, id_of_file(path)) if folder and path else ():
                os.remove(p)
            if folder:
                os.rmdir(folder)                     # only works when it is empty
        except OSError:
            pass

    @staticmethod
    def read_run_file(path):
        """One save file as a dict, or None. A damaged file is kept as ".damaged" and reported
        in the problem log."""
        data = read_json_file(path, f"The save file {os.path.basename(path)}",
                              lambda d: d.get("id") == id_of_file(path)
                              and isinstance(d.get("matches"), list))
        if data is not None and good_time(data.get("start")) is None:
            # A strange start (edited by hand) must not cost the progress: another guess.
            data["start"] = good_time(data.get("running_since")) or time.time()
        return data

    def read_current_runs(self):
        """{(gamemode key, list id): progress} of every current run, read at start-up. progress
        has the form load_lists (state.py) understands: "completed", "wins", "lost", "check",
        "run_start" and "run". There should be one per list; older ones become past runs."""
        runs = {}
        for i, mode in enumerate(self.modes.values()):
            self.loading_step(0.13 + 0.01 * i, f"Reading save files\u2026  {i + 1} / {len(self.modes)}"
                                               f"  \u00b7  {mode.name}")
            for lid, folder in id_folders(self.saves_folder(mode)).items():
                found = [(d["start"], p, d) for p in id_files(folder)
                         for d in [self.read_run_file(p)] if d and d.get("status") == "current"]
                if found:                            # normally exactly one; else the newest
                    found.sort(key=lambda f: f[0])
                    _, path, data = found.pop()
                    for _start, old_path, old in found:      # left behind by a crash: they are over
                        old.update(status="past", result=old.get("result") or "reset",
                                   end=good_time(old.get("end")) or time.time(), running_since=None)
                        try:
                            write_json_safely(old_path, old)
                        except (OSError, ValueError) as err:
                            log_error("An older save file could not be updated", err)
                    key = (mode.key, lid)
                    runs[key] = {"completed": data.get("completed"), "wins": data.get("wins"), "lost": data.get("lost"),
                                 "check": data.get("check"),
                                 "run_start": data.get("running_since"), "run": data}
                    self.saves_written[key] = (path, json.dumps(data, sort_keys=True))
        return runs

    @staticmethod
    def checked_run(data):
        """The "run" dict for a list, made from saved data (a save file or a backup); None
        when it does not look right."""
        if not isinstance(data, dict) or not isinstance(data.get("id"), str) \
                or good_time(data.get("start")) is None:
            return None
        matches = data.get("matches")
        return {"id": data["id"], "start": data["start"],
                "end": good_time(data.get("end")),
                "result": data["result"] if data.get("result") in ("won", "lost") else None,
                "total": data.get("total"), "lives": data.get("lives"),
                "matches": [dict(m) for m in (matches if isinstance(matches, list) else [])
                            if isinstance(m, dict) and m.get("result") in ("won", "lost")
                            and isinstance(m.get("char"), str)]}

    def past_runs(self, lid=None, mode=None):
        """The saved data of every past run of list lid (None = all lists) in a gamemode (None =
        all), oldest first."""
        found = []
        for m in [mode] if mode else self.modes.values():
            for one, folder in id_folders(self.saves_folder(m)).items():
                if lid in (None, one):
                    found += [dict(d, mode=m.key) for d in map(self.read_run_file, id_files(folder)) if d]
        return sorted((d for d in found if d.get("status") == "past"), key=lambda d: d["start"])

    def restore_saves(self, past):
        """Replaces every save file with those of a backup (apply_backup in state.py). past:
        its past runs; the current runs come with the lists and are written by save_runs."""
        for mode in self.modes.values():
            for lid in id_folders(self.saves_folder(mode)):
                self.delete_saves(lid)
        self.saves_written = {}
        for data in past if isinstance(past, list) else []:
            if self.checked_run(data) is None or not isinstance(data.get("list"), str):
                continue
            mode = self.modes.get(data.get("mode", "roulette"))    # (none: before the gamemodes)
            if mode is None:
                continue
            try:
                write_json_safely(self.run_path(mode, data), data)
            except (OSError, ValueError, OverflowError) as err:
                log_error("A past run from the backup could not be written", err)

    def delete_saves(self, lid):
        """Deletes every save file of list lid, in all gamemodes."""
        for mode in self.modes.values():
            folder = id_folders(self.saves_folder(mode)).get(lid)
            self.saves_written.pop((mode.key, lid), None)
            if folder:
                try:
                    for path in id_files(folder):
                        os.remove(path)
                    os.rmdir(folder)
                except OSError as err:
                    log_error("Deleting the save files of a list failed", err)

    def replace_char_in_saves(self, old, new):
        """Puts character id new wherever old is used in the matches: in the current runs (in
        memory; the next save writes them) and in the files of the past runs. Called when an
        image is linked to its character (replace_char_everywhere in characters.py)."""
        for lst in self.lists.values():
            for prog in lst["progress"].values():
                for m in prog["run"]["matches"] if prog["run"] else []:
                    if m["char"] == old:
                        m["char"] = new
        for mode in self.modes.values():
            for folder in id_folders(self.saves_folder(mode)).values():
                for path in id_files(folder):
                    data = self.read_run_file(path)
                    if not data or data.get("status") != "past" or old not in json.dumps(data):
                        continue
                    done = data.get("completed")
                    data["completed"] = list(dict.fromkeys(new if c == old else c for c in (
                        done if isinstance(done, list) else []) if isinstance(c, str)))
                    wins = data.get("wins")
                    if isinstance(wins, dict) and old in wins:       # the wins of both together
                        both = [n for n in (wins.pop(old), wins.get(new)) if isinstance(n, int)]
                        wins[new] = sum(both)
                    if isinstance(data.get("check"), dict):
                        data["check"] = checked_check(data["check"], set(data["completed"]) | {old})
                        swap_in_check(data["check"], old, new)
                        data["check"] = checked_check(data["check"], data["completed"])
                    for m in data["matches"]:
                        if isinstance(m, dict) and m.get("char") == old:
                            m["char"] = new
                    try:
                        write_json_safely(path, data)
                    except (OSError, ValueError) as err:
                        log_error("Updating a past run failed", err)
