r"""Fog Roulette - The save files: every run of every list, match by match.

WHAT THIS FILE IS FOR
A "run" is one playthrough of a list: it begins with the first Won! or Lost! and lasts until
Reset. Each run has a save file with everything about it: the matches played, which
characters are completed (ticked off) and how many lives are lost. The list's own file
(state.py) only says which characters belong to the list and which are excluded.

SavesMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its methods
run with `self` being the main window.

THE FILES
In the folder "saves" of the app folder (SAVES_DIR in config.py), one subfolder per list and
one file per run, named by when the run began:
    saves\<list name> (<list id>)\<date> <time> (<run id>).json
    e.g. saves\Killers (l8ba521)\2026-12-22 11-52 (r3fa9c2).json
    {"version": 1, "id": <run id>, "list": <list id>, "list_name": <its name>,
     "status": "current" for the run the list shows now, "past" once it was reset,
     "result": None while it goes on, then "won", "lost" or "reset" (given up),
     "start", "end": seconds since 1970 (end is None while it goes on),
     "running_since": the list's run_start (see config.new_list_data),
     "completed": [ids of the completed characters], "total": characters in play,
     "lost": lives lost, "lives": lives at the start (None when Lives were off),
     "matches": [{"char": <character id>, "name": <name shown then>,
                  "result": "won" or "lost", "t": <when>}, ...] oldest first}
A run that was won or lost stays "current" until Reset, because the list still shows it.

SAVES AND STATISTICS
The Statistics (history.py) are a log that can be switched off, reset and cleaned up. The
saves are the game itself, so they are always written. Past runs are only stored for now;
past_runs() reads them for features to come.

IN MEMORY
Each list's dict (config.new_list_data) holds "completed", "lost" and "run_start", plus "run":
None before the first match, else {"id", "start", "end", "result", "total", "lives",
"matches"} with the meanings above.

MAIN PARTS (in the order they appear)
1. During the game: open_run, add_match, remove_match, close_run.
2. The files: run_data, save_runs, read_current_runs, past_runs, restore_saves,
   delete_saves, replace_char_in_saves.
"""
import json
import os
import random
import time
from .config import (SAVES_DIR, id_file_path, id_files, id_folder, id_folders, id_of_file, log_error,
                     write_json_safely)

MATCHES_MAX = 5000       # a run keeps at most this many matches (the oldest are dropped)


class SavesMixin:
    """Part of the FogRoulette window class: the runs and their save files."""

    # ---------- 1. During the game ----------
    def open_run(self, lid, start=None):
        """The "run" dict of list lid; a new run is begun when there is none. start: when it
        began (None = now)."""
        lst = self.lists[lid]
        if lst["run"] is None:
            lst["run"] = {"id": f"r{random.randrange(16 ** 8):08x}", "start": start or time.time(),
                          "end": None, "result": None, "total": None, "lives": None, "matches": []}
        return lst["run"]

    def add_match(self, result, name):
        """Adds a match ("won" or "lost") of character name to the open list's run. Called by
        mark_completed and lose_life (game.py), which save afterwards. Returns the match, so
        Undo can take back exactly this one."""
        run = self.open_run(self.active_list)
        match = {"char": name, "name": self.label_name(name), "result": result, "t": time.time()}
        run["matches"].append(match)
        del run["matches"][:-MATCHES_MAX]
        run["total"] = len(self.characters)
        run["lives"] = self.lives_max if self.lives_enabled else None
        return match

    def remove_match(self, lid, match=None, char=None):
        """Takes a match of list lid's run back: this one (match), or the newest win of
        character char (Undo Won, which can come long after the match)."""
        run = self.lists[lid]["run"] if lid in self.lists else None
        if run is None:
            return
        for i in range(len(run["matches"]) - 1, -1, -1):
            m = run["matches"][i]
            if m is match or (match is None and m["char"] == char and m["result"] == "won"):
                del run["matches"][i]
                return

    def close_run(self, lid):
        """Ends the run of list lid for good (Reset): its file becomes a past run, and the
        next match begins a new one. Called by reset_run (game.py) before the completed
        characters and lives are cleared. A failure only goes to the problem log."""
        run = self.lists[lid]["run"]
        if run is None:
            return
        run["result"], run["end"] = run["result"] or "reset", run["end"] or time.time()
        try:
            path = self.run_path(lid, run)
            write_json_safely(path, self.run_data(lid, "past"))
            old = self.saves_written.pop(lid, None)
            if old and os.path.normcase(old[0]) != os.path.normcase(path) and os.path.exists(old[0]):
                os.remove(old[0])
        except (OSError, ValueError) as err:
            log_error("Saving a finished run failed", err)
        self.lists[lid]["run"] = None

    # ---------- 2. The files ----------
    def run_path(self, lid, run):
        """The save file of a run (makes the list's subfolder when needed)."""
        folder = id_folder(SAVES_DIR, lid, self.lists[lid]["name"])
        began = time.strftime("%Y-%m-%d %H-%M", time.localtime(run["start"]))
        return id_file_path(folder, run["id"], began)

    def run_data(self, lid, status="current"):
        """The run of list lid as plain data for its save file (see the module text)."""
        lst = self.lists[lid]
        run = lst["run"]
        return {"version": 1, "id": run["id"], "list": lid, "list_name": lst["name"],
                "status": status, "result": run["result"], "start": run["start"], "end": run["end"],
                "running_since": lst["run_start"] if status == "current" else None,
                "completed": sorted(lst["completed"]), "total": run["total"],
                "lost": lst["lost"], "lives": run["lives"], "matches": run["matches"]}

    def save_runs(self):
        """Writes the save file of every list whose run changed. Called by save_state
        (state.py), before the list files. self.saves_written remembers each list's file path
        and text, so a click writes one small file. A run that Undo made empty again loses its
        file. Raises OSError/ValueError like save_state expects."""
        folders = id_folders(SAVES_DIR)
        for lid, lst in self.lists.items():
            if lid in folders:
                id_folder(SAVES_DIR, lid, lst["name"])       # follows a renamed list
            if lst["run"] is None and (lst["completed"] or lst["lost"]):
                self.open_run(lid, lst["run_start"])         # progress from before the saves
            run, old = lst["run"], self.saves_written.get(lid)
            if run and not (run["matches"] or lst["completed"] or lst["lost"]):
                run = lst["run"] = None                      # everything was undone
            if run is None:
                if old:
                    self.remove_run_file(lid)
                continue
            data, path = self.run_data(lid), self.run_path(lid, run)
            text = json.dumps(data, sort_keys=True)
            if old != (path, text):
                write_json_safely(path, data)
                self.saves_written[lid] = (path, text)

    def remove_run_file(self, lid):
        """Deletes the file of list lid's current run (and its subfolder when that is empty
        now)."""
        path = self.saves_written.pop(lid, ("",))[0]
        try:
            if path and os.path.exists(path):
                os.remove(path)
            os.rmdir(os.path.dirname(path))          # only works when it is empty
        except OSError:
            pass

    @staticmethod
    def read_run_file(path):
        """One save file as a dict, or None. A damaged file is kept as ".damaged" and reported
        in the problem log."""
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if (not isinstance(data, dict) or data.get("id") != id_of_file(path)
                    or not isinstance(data.get("start"), (int, float))
                    or not isinstance(data.get("matches"), list)):
                raise ValueError("not a save file")
            return data
        except (OSError, ValueError) as err:
            log_error(f"The save file {os.path.basename(path)} could not be read", err)
            if isinstance(err, ValueError):
                try:
                    os.replace(path, path + ".damaged")
                except OSError:
                    pass
            return None

    def read_current_runs(self):
        """{list id: progress} of every list's current run, read at start-up. progress has the
        form load_lists (state.py) understands: "completed", "lost", "run_start" and "run"."""
        runs = {}
        for lid, folder in id_folders(SAVES_DIR).items():
            for path in id_files(folder):            # by name = by date: the newest wins
                data = self.read_run_file(path)
                if data and data.get("status") == "current":
                    runs[lid] = {"completed": data.get("completed"), "lost": data.get("lost"),
                                 "run_start": data.get("running_since"), "run": data}
                    self.saves_written[lid] = (path, json.dumps(data, sort_keys=True))
        return runs

    @staticmethod
    def checked_run(data):
        """The "run" dict for a list, made from saved data (a save file or a backup); None
        when it does not look right."""
        if not isinstance(data, dict) or not isinstance(data.get("id"), str) \
                or not isinstance(data.get("start"), (int, float)):
            return None
        matches = data.get("matches")
        return {"id": data["id"], "start": data["start"],
                "end": data["end"] if isinstance(data.get("end"), (int, float)) else None,
                "result": data["result"] if data.get("result") in ("won", "lost") else None,
                "total": data.get("total"), "lives": data.get("lives"),
                "matches": [dict(m) for m in (matches if isinstance(matches, list) else [])
                            if isinstance(m, dict) and m.get("result") in ("won", "lost")
                            and isinstance(m.get("char"), str)]}

    def past_runs(self, lid=None):
        """The saved data of every past run of list lid (None = all lists), oldest first."""
        folders = id_folders(SAVES_DIR)
        found = [self.read_run_file(p) for one, folder in folders.items() if lid in (None, one)
                 for p in id_files(folder)]
        return sorted((d for d in found if d and d.get("status") == "past"), key=lambda d: d["start"])

    def restore_saves(self, past):
        """Replaces every save file with those of a backup (apply_backup in state.py). past:
        its past runs; the current runs come with the lists and are written by save_runs."""
        for lid in id_folders(SAVES_DIR):
            self.delete_saves(lid)
        self.saves_written = {}
        for data in past if isinstance(past, list) else []:
            if self.checked_run(data) is None or not isinstance(data.get("list"), str):
                continue
            try:
                folder = id_folder(SAVES_DIR, data["list"], data.get("list_name") or "")
                began = time.strftime("%Y-%m-%d %H-%M", time.localtime(data["start"]))
                write_json_safely(id_file_path(folder, data["id"], began), data)
            except (OSError, ValueError, OverflowError) as err:
                log_error("A past run from the backup could not be written", err)

    def delete_saves(self, lid):
        """Deletes every save file of list lid."""
        folder = id_folders(SAVES_DIR).get(lid)
        self.saves_written.pop(lid, None)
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
            for m in lst["run"]["matches"] if lst["run"] else []:
                if m["char"] == old:
                    m["char"] = new
        for folder in id_folders(SAVES_DIR).values():
            for path in id_files(folder):
                data = self.read_run_file(path)
                if not data or data.get("status") != "past" or old not in json.dumps(data):
                    continue
                data["completed"] = [new if c == old else c for c in data.get("completed") or []]
                for m in data["matches"]:
                    if isinstance(m, dict) and m.get("char") == old:
                        m["char"] = new
                try:
                    write_json_safely(path, data)
                except (OSError, ValueError) as err:
                    log_error("Updating a past run failed", err)
