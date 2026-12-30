r"""Fog Roulette - The history: every game (Won! / Lost!), optional rolls, and finished runs.

WHAT THIS FILE IS FOR
Every click on Won! or Lost! writes one "game" into the history: which character, on which
list, won or lost, and when. This happens whether Lives and Completion Progress are on or
off. With "Rolling History" switched on (Settings > Statistics), every roll result is written
too. Next to the games, the history keeps the finished "runs" (see end_run in roulette.py: a
run is won when every character is completed, lost when the last life is gone, or reset).
The Statistics button next to Excluded opens the Statistics window, which shows all of it.
(In the code it is still called "the history"; the user sees "Statistics" and, for
recording Won!/Lost!, "Match History".)

HistoryMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its
methods run with `self` being the main window and use methods of the other pieces (for
example self.ask from dialogs.py, self.make_tile from grid.py, self.shown_name from
locations.py).

WHERE IT IS SAVED
In the subfolder "statistics" of the app folder (STATS_DIR in config.py), one subfolder per
gamemode with one file per list: statistics\<gamemode>\<list name> (<list id>).json, e.g.
"statistics\Roulette\All Characters (main).json" (id_file_path in config.py). Not in state.json: the history can grow to thousands of entries, and state.json
is written after every click, so it should stay small. One file per list also means a click only rewrites the history of the list
being played, and resetting a list's history simply deletes its file. Each file is written
the same safe way as state.json (write_json_safely) and holds
{"version": 2, "mode": <gamemode key>, "lid": ..., "list": <its name>, "games": [...],
"runs": [...]}, oldest first.
In memory, self.games and self.runs hold the entries of all gamemodes and lists together. The
Statistics window only shows those of the open gamemode (self.mode, gamemodes.py).
A backup file (state.py) carries the whole history along.

ONE GAME ENTRY (a dict, made by log_game)
    mode    key of the gamemode it was played in (gamemodes.py)
    lid     id of the list it was played on (each list has its own history)
    list    the list's name at that time (still readable after the list is deleted)
    char    the character's permanent id (characters.py), e.g. "c3fa9c21b"
    name    the name shown at that time (an alternate style may have its own name, and
            a location tag is added when two locations have a character of that name)
    result  "won", "lost" or "rolled"
    t       when it happened, in seconds since 1970 (time.time())
A run entry is described in end_run (roulette.py).

MAIN PARTS (in the order they appear)
1. Storing: load_history, apply_history, save_history, log_game, unlog_game,
   delete_history_entry (right-click "Delete Entry"), offer_delete_history (asked when a
   list is removed), clear_list_history.
2. Numbers: history_games / history_runs (the entries a view shows), history_stats (won, lost, win rate,
   streaks), character_stats.
3. The Statistics window: open_history, its parts (list filter, the three views Games /
   Characters / Runs), refresh_history_window, export_history (CSV file), reset_history.
4. The settings: set_history_enabled, set_roll_history.

TKINTER IDEAS USED HERE
- A PhotoImage must be kept alive by a reference or it turns blank: the row pictures stay
  in self.history_tile_cache while the window is open.
- The window is "modal" (make_modal in dialogs.py): the main window waits while it is open.
"""
import csv
import os
import time
import tkinter as tk
from tkinter import filedialog, ttk
from PIL import ImageTk
from .config import (HISTORY_MAX, STATS_DIR, good_time, id_file_path, id_files, id_of_file, log_error,
                     newest_id_files, read_json_file, write_json_safely)
from .images import sort_key
from .theme import (ACCENT, BG, BORDER, CARD, DIM, GOLD, GREEN_DARK, LIFE_DARK, MUTED,
                    SURFACE, TEXT, font, mix, px)
from .widgets import RoundButton, fit_text

GAMES_MAX = 20000      # each list keeps at most this many games (the oldest are dropped)
GAMES_SHOWN = 300      # the Games view lists at most this many of the newest games
HISTORY_VIEWS = [("games", "Games"), ("chars", "Characters"), ("runs", "Runs")]
# How the Characters view can be sorted: key -> the text on the sort button
CHAR_SORTS = [("games", "Most Played"), ("rate", "Best Win Rate"), ("name", "Name")]
# The coloured tag of each result: (text, background colour)
RESULT_TAGS = {"won": ("Won", GREEN_DARK), "lost": ("Lost", LIFE_DARK),
               "rolled": ("Rolled", mix(ACCENT, CARD, .35)), "reset": ("Reset", BORDER)}


class HistoryMixin:
    """Part of the FogRoulette window class: recording and showing the history."""

    # ---------- 1. Storing ----------
    def load_history(self):
        """Reads every history file of every gamemode at start-up (called by load_state in state.py).

        A missing folder is normal (first start, or the history was never used). A damaged
        file is reported in the problem log and renamed (".damaged"), so it is never
        overwritten by an empty history.
        """
        games, runs = [], []
        for i, mode in enumerate(self.modes.values()):
            self.loading_step(0.16 + 0.01 * i, f"Reading statistics\u2026  {i + 1} / {len(self.modes)}"
                                               f"  \u00b7  {mode.name}")
            for path in newest_id_files(self.stats_folder(mode))[0]:
                data = self.read_history_file(mode, path)
                games += data["games"]
                runs += data["runs"]
        if games or runs:
            self.apply_history({"games": games, "runs": runs})

    def read_history_file(self, mode, path):
        """The entries of one history file: {"games": [...], "runs": [...]}. A file that is there
        but cannot be read now (locked) is remembered in self.history_unread."""
        data = read_json_file(path, f"The history file {os.path.basename(path)}")
        key = (mode.key, id_of_file(path))
        if data is None and os.path.exists(path):
            self.history_unread[key] = path
        else:
            self.history_unread.pop(key, None)
        return {k: [dict(e, mode=mode.key) for e in (data or {}).get(k) or [] if isinstance(e, dict)]
                if isinstance((data or {}).get(k), list) else [] for k in ("games", "runs")}

    def history_readable(self, mode, lid):
        """False while the history file of list lid could not be read since the start: writing it
        would replace everything in it. Tries to read it again first."""
        path = self.history_unread.get((mode.key, lid))
        if path is None:
            return True
        data = self.read_history_file(mode, path)
        if (mode.key, lid) in self.history_unread:
            return False
        self.apply_history({"games": data["games"] + self.games, "runs": data["runs"] + self.runs})
        return True

    def apply_history(self, data):
        """Takes over a history dict ({"games": [...], "runs": [...]}) from the history files
        or a backup, oldest first. Entries that do not look right are skipped (a file may be old or
        edited), entries without a gamemode are from before there were several (Roulette), and
        each list keeps at most GAMES_MAX games and HISTORY_MAX runs."""
        def usable(entries, results, when):
            """The entries that look right, in time order (they can come from several files)."""
            keys = list(self.modes)              # (a list: "in" works with any value from a file)
            good = [dict(e, mode=e.get("mode", "roulette")) for e in entries
                    if isinstance(e, dict) and e.get("mode", "roulette") in keys
                    and e.get("result") in results and isinstance(e.get("lid"), str)
                    and good_time(e.get(when)) is not None]
            return sorted(good, key=lambda e: e[when])
        if not isinstance(data, dict):
            return
        games, runs = data.get("games"), data.get("runs")
        if isinstance(games, list):
            self.games = self.cap_per_list([g for g in usable(games, ("won", "lost", "rolled"), "t")
                                            if isinstance(g.get("char"), str)], GAMES_MAX)
        if isinstance(runs, list):
            for r in runs:
                if isinstance(r, dict) and good_time(r.get("start")) is None:
                    r["start"] = r.get("end")
            self.runs = self.cap_per_list(usable(runs, ("won", "lost", "reset"), "end"), HISTORY_MAX)

    @staticmethod
    def cap_per_list(entries, limit):
        """entries (oldest first) with only the newest `limit` entries of each list in each
        gamemode kept."""
        count, keep = {}, []
        for e in reversed(entries):                     # newest first
            key = (e.get("mode"), e.get("lid"))
            n = count[key] = count.get(key, 0) + 1
            if n <= limit:
                keep.append(e)
        keep.reverse()
        return keep

    def history_data(self):
        """The whole history in one dict (put into backup files by state.py)."""
        return {"version": 2, "games": list(self.games), "runs": list(self.runs)}

    def history_name(self, lid):
        """The list name used for lid's history file: its current name, or the name stored in
        its newest entry when the list was deleted."""
        if lid in self.lists:
            return self.lists[lid]["name"]
        for e in reversed(self.games + self.runs):
            if e.get("lid") == lid:
                return str(e.get("list", ""))
        return ""

    @staticmethod
    def stats_folder(mode):
        """The folder with the history files of a gamemode: statistics\\<its name>."""
        return os.path.join(STATS_DIR, mode.name)

    def save_history(self, lid=None, mode=None):
        """Writes the history files: of list lid (None = every list) in the gamemode with the key
        mode (None = all of them), e.g. after a restore or a rename. A list without any entries
        has no file (an old one is deleted), and after a rename the file with the old name is
        removed. Failures only go to the problem log: the game itself must never stop
        because of the history."""
        for m in self.modes.values():
            if mode not in (None, m.key):
                continue
            folder = self.stats_folder(m)
            lids = {lid} if lid is not None else (
                {e.get("lid") for e in self.games + self.runs if e["mode"] == m.key}
                | {id_of_file(p) for p in id_files(folder)} - {None})
            for one in lids:
                if not self.history_readable(m, one):
                    continue                     # (its entries stay in memory until it works)
                games = self.history_games(one, mode=m.key)
                runs = self.history_runs(one, m.key)
                try:
                    keep = None
                    if games or runs:
                        os.makedirs(folder, exist_ok=True)
                        name = self.history_name(one)
                        keep = id_file_path(folder, one, name)
                        write_json_safely(keep, {"version": 2, "mode": m.key, "lid": one, "list": name,
                                                 "games": games, "runs": runs}, indent=None)
                    # Older files of this list (another name, or none left at all) go away.
                    for path in id_files(folder, one):
                        if keep is None or os.path.normcase(path) != os.path.normcase(keep):
                            os.remove(path)
                except (OSError, ValueError) as err:
                    log_error(f"Saving the history of \u201c{one}\u201d failed", err)

    def log_game(self, result, name):
        """Writes one game ("won", "lost") or roll ("rolled") of character name on the open
        list in the open gamemode into the history and saves it. Does nothing while the history is switched off.
        Returns the new entry (or None), so the caller can take exactly this one back."""
        if not self.history_enabled or name is None:
            return None
        entry = {"mode": self.mode.key, "lid": self.mode.list_id, "list": self.mode.play_list["name"], "char": name,
                 "name": self.label_name(name), "result": result, "t": time.time()}
        self.games.append(entry)
        if len(self.history_games(entry["lid"])) > GAMES_MAX:
            self.games = self.cap_per_list(self.games, GAMES_MAX)   # drop this list's oldest
        self.save_history(entry["lid"], entry["mode"])   # only this list's file is written
        self.refresh_history_window()
        return entry

    def unlog_game(self, entry):
        """Takes back one entry made by log_game (Undo, Undo Won). Safe if it is gone already
        (for example after the list's history was reset)."""
        if entry is None:
            return
        for i in range(len(self.games) - 1, -1, -1):  # newest first: usually the last one
            if self.games[i] is entry:
                del self.games[i]
                self.save_history(entry.get("lid"), entry["mode"])
                self.refresh_history_window()
                return

    def delete_history_entry(self, entry):
        """Deletes one game or run from the history ("Delete Entry" in the Statistics window's
        right-click menu), e.g. a Lost! clicked by mistake after the Undo bar was gone. Only
        the history changes: completed marks and lives stay as they are. Saves that list's
        file and redraws the window."""
        for pool in (self.games, self.runs):
            for i in range(len(pool) - 1, -1, -1):
                if pool[i] is entry:
                    del pool[i]
                    self.save_history(entry.get("lid"), entry["mode"])
                    self.refresh_history_window()
                    return

    def offer_delete_history(self, lid, name):
        """After a list was removed: if it has a history, asks whether to delete that too.

        Called by delete_list (lists.py) and remove_location (locations.py) once the list is
        gone. All gamemodes count. The save files of its past runs (saves.py) go or stay with it.
        Kept, the history stays visible in the Statistics window as "<name> (deleted)".
        """
        if lid is None or lid in self.lists:
            return
        games = sum(1 for g in self.games if g.get("lid") == lid)
        runs = sum(1 for r in self.runs if r.get("lid") == lid)
        if not games and not runs:
            self.delete_saves(lid)                   # nothing to ask about
            return
        if self.ask("Delete Its Statistics Too?",
                    f"The list \u201c{name}\u201d has a history ({games} game"
                    f"{'s' if games != 1 else ''}, {runs} finished run{'s' if runs != 1 else ''}).\n"
                    "Delete it as well, with the saved runs? If you keep it, it stays in the Statistics window as "
                    f"\u201c{name} (deleted)\u201d.",
                    ok="Delete Statistics", cancel="Keep It", danger=True):
            self.clear_list_history(lid)
            self.delete_saves(lid)

    def clear_list_history(self, lid, mode=None):
        """Deletes the games and runs of one list (the other lists keep theirs) in the gamemode
        with the key mode (None = all of them), and saves."""
        def stays(e):
            """True for the entries that are not deleted."""
            return e.get("lid") != lid or mode not in (None, e["mode"])
        self.games = [g for g in self.games if stays(g)]
        self.runs = [r for r in self.runs if stays(r)]
        self.save_history(lid, mode)                 # no entries left: its file is deleted

    # ---------- 2. Numbers ----------
    def history_games(self, lid=None, results=("won", "lost", "rolled"), mode=None):
        """The games of list lid (None = all lists) with one of the given results, oldest
        first. mode: a gamemode's key (None = the open one)."""
        mode = mode or self.mode.key
        return [g for g in self.games if g["mode"] == mode
                and (lid is None or g.get("lid") == lid) and g["result"] in results]

    def history_runs(self, lid=None, mode=None):
        """The finished runs of list lid (None = all lists), oldest first. mode: a gamemode's key
        (None = the open one)."""
        mode = mode or self.mode.key
        return [r for r in self.runs
                if r["mode"] == mode and (lid is None or r.get("lid") == lid)]

    @staticmethod
    def history_stats(games):
        """Counts for the numbers at the top of the Statistics window.

        games: entries oldest first (rolls are ignored). Returns a dict: won, lost, played,
        rate (win rate in percent, None without games), streak (wins in a row up to now)
        and best (the longest run of wins in a row ever).
        """
        won = lost = streak = best = 0
        for g in games:
            if g["result"] == "won":
                won += 1
                streak += 1
                best = max(best, streak)
            elif g["result"] == "lost":
                lost += 1
                streak = 0                          # a loss ends the streak
        played = won + lost
        return {"won": won, "lost": lost, "played": played, "streak": streak, "best": best,
                "rate": round(100 * won / played) if played else None}

    def character_stats(self, games, sort="games"):
        """One row per character for the Characters view: (char, name, won, lost, rolled,
        rate), sorted by sort ("games": most played first, "rate": best win rate first,
        "name": by name)."""
        rows = {}
        for g in games:
            r = rows.setdefault(g["char"], {"won": 0, "lost": 0, "rolled": 0,
                                            "name": g.get("name") or self.label_name(g["char"])})
            r[g["result"]] += 1
            r["name"] = g.get("name") or r["name"]       # the newest name wins
        out = []
        for char, r in rows.items():
            played = r["won"] + r["lost"]
            rate = round(100 * r["won"] / played) if played else None
            out.append((char, r["name"], r["won"], r["lost"], r["rolled"], rate))
        if sort == "rate":
            # Characters without games (only rolled) go last; ties: more games first.
            out.sort(key=lambda t: (t[5] is None, -(t[5] or 0), -(t[2] + t[3]), t[1].lower()))
        elif sort == "name":
            out.sort(key=lambda t: sort_key(self.char_file(t[0])))   # by number
        else:
            out.sort(key=lambda t: (-(t[2] + t[3]), -t[4], sort_key(self.char_file(t[0]))))
        return out

    # ---------- 3. The Statistics window ----------
    def open_history(self):
        """Opens the Statistics window (the Statistics button next to Excluded). It shows the
        open gamemode; its name is next to the title.

        Layout from top to bottom: title, a note while the history is switched off, the list
        filter and the view buttons, the numbers (games, won, lost, win rate, streaks), a
        scrolling area with the open view, and a footer with Export, Reset and Close. The
        filter starts on the open list. The content is filled by refresh_history_window.
        """
        if self.rolling:
            return
        if self.history_win is not None and self.history_win.winfo_exists():
            self.history_win.lift()
            self.history_win.focus_force()
            return
        self.history_filter = self.mode.list_id
        self.history_tile_cache = {}
        win = tk.Toplevel(self)
        self.history_win = win
        win.title("Statistics")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self)
        self.frame_dialog(win, "Statistics", win.destroy)

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        tk.Frame(body, bg=BG, width=px(600), height=1).pack()   # only sets the width
        title = tk.Frame(body, bg=BG)
        title.pack(fill="x")
        tk.Label(title, text="Statistics", bg=BG, fg=TEXT, font=font(20, True)).pack(side="left")
        tk.Label(title, text=self.mode.name, bg=BG, fg=MUTED, font=font(13, True)).pack(
            side="left", padx=(px(12), 0), pady=(px(6), 0))
        # Shown only while the history is switched off (refresh_history_window).
        self.history_off_note = tk.Label(body, text="", bg=BG, fg=GOLD, font=font(11),
                                         justify="left", wraplength=px(600))
        self.history_off_note.pack(anchor="w")

        top = tk.Frame(body, bg=BG)
        top.pack(fill="x", pady=(px(10), px(12)))
        self.history_filter_button = RoundButton(top, "", self.open_history_filter_menu,
                                                 "neutral", width=px(250), height=px(40), size=12)
        self.history_filter_button.pack(side="left")
        self.history_view_buttons = {}
        for key, label in reversed(HISTORY_VIEWS):         # packed from the right
            btn = RoundButton(top, label, lambda k=key: self.show_history_view(k), "neutral",
                              width=px(108), height=px(40), size=11)
            btn.pack(side="right", padx=(px(6), 0))
            self.history_view_buttons[key] = btn

        # The numbers: five small boxes side by side, filled by refresh_history_window.
        stats = tk.Frame(body, bg=BG)
        stats.pack(fill="x", pady=(0, px(12)))
        self.history_stat_labels = {}
        for col, (key, caption) in enumerate((("played", "Games"), ("won", "Won"),
                                              ("lost", "Lost"), ("rate", "Win Rate"),
                                              ("streak", "Win Streak"))):
            stats.columnconfigure(col, weight=1, uniform="stat")
            box = tk.Frame(stats, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
            box.grid(row=0, column=col, sticky="nsew",
                     padx=(0 if col == 0 else px(4), 0 if col == 4 else px(4)))
            value = tk.Label(box, text="", bg=SURFACE, fg=TEXT, font=font(18, True))
            value.pack(pady=(px(8), 0))
            tk.Label(box, text=caption, bg=SURFACE, fg=MUTED, font=font(10)).pack(pady=(0, px(2)))
            sub = tk.Label(box, text="", bg=SURFACE, fg=DIM, font=font(9))
            sub.pack(pady=(0, px(6)))
            self.history_stat_labels[key] = (value, sub)

        # Scrolling area with a fixed height (same pattern as the Excluded window).
        holder = tk.Frame(body, bg=BG, height=px(380))
        holder.pack(fill="x")
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        sb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview,
                           style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(sb)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window(0, 0, window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.history_canvas, self.history_inner = canvas, inner
        self.register_scroll(canvas)                 # the mouse wheel scrolls this list (grid.py)

        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(px(16), 0))
        self.history_export_button = RoundButton(footer, "Export CSV\u2026", self.export_history,
                                                 "neutral", width=px(140), height=px(40), size=12)
        self.history_export_button.pack(side="left")
        self.history_reset_button = RoundButton(footer, "Reset Statistics", self.reset_history,
                                                "danger", width=px(150), height=px(40), size=12)
        self.history_reset_button.pack(side="left", padx=(px(10), 0))
        RoundButton(footer, "Close", win.destroy, "neutral", width=px(110), height=px(40),
                    size=12).pack(side="right")

        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Destroy>", lambda e: e.widget is win and self.forget_history_widgets())
        self.refresh_history_window()
        self.enable_dark_titlebar(win)
        self.center_window(win)
        self.make_modal(win)

    def forget_history_widgets(self):
        """Called when the Statistics window closes: forgets it, so refresh_history_window knows
        there is nothing to update."""
        self.history_win = None
        self.history_tile_cache = {}

    def history_list_name(self, lid):
        """The name of list lid for the filter: its current name, or the name stored in the
        history plus "(deleted)" when the list no longer exists."""
        if lid in self.lists:
            return self.lists[lid]["name"]
        return f"{self.history_name(lid) or 'List'} (deleted)"

    def open_history_filter_menu(self):
        """The list filter: "All Lists", then every list this gamemode can use (or
        has a history of), then lists that were deleted but
        still have history. Pops up below the filter button."""
        def entry(lid, name):
            """The row of one list (lid None: all lists)."""
            return (name, lambda: self.set_history_filter(lid), lid == self.history_filter, "")
        gone = []
        for e in self.history_games() + self.history_runs():
            if e.get("lid") not in self.lists and e.get("lid") not in gone:
                gone.append(e.get("lid"))
        entries = [entry(None, "All Lists"), None]
        entries += [entry(lid, self.lists[lid]["name"]) for lid in self.lists_in_order()
                    if self.list_usable(lid) or any(e.get("lid") == lid for e in self.history_games())]
        if gone:
            entries += [None] + [entry(lid, self.history_list_name(lid)) for lid in gone]
        self.open_dropdown(self.history_filter_button, entries)

    def set_history_filter(self, lid):
        """Shows the history of list lid (None = all lists)."""
        self.history_filter = lid
        self.refresh_history_window()

    def show_history_view(self, key):
        """Switches the window to "games", "chars" or "runs"."""
        self.history_view = key
        self.refresh_history_window()

    def cycle_history_sort(self):
        """The sort button of the Characters view: goes to the next sort order."""
        keys = [k for k, _ in CHAR_SORTS]
        self.history_sort = keys[(keys.index(self.history_sort) + 1) % len(keys)]
        self.refresh_history_window()

    def history_tile(self, char, size=44):
        """A small rounded picture of a character for the rows, or None when its image is
        not there right now (a removed location). Cached per window in history_tile_cache."""
        key = (char, size)
        if key not in self.history_tile_cache:
            photo = None
            if char in self.sources:
                try:
                    photo = ImageTk.PhotoImage(self.make_tile(char, px(size), px(9)), master=self)
                except (tk.TclError, OSError, ValueError):
                    photo = None
            self.history_tile_cache[key] = photo
        return self.history_tile_cache[key]

    def refresh_history_window(self):
        """Fills the Statistics window for the current filter and view. Does nothing while it is
        closed. Called when it opens, when the filter, view or sort changes, and whenever an
        entry is added or taken back."""
        win = self.history_win
        try:
            if win is None or not win.winfo_exists():
                return
        except tk.TclError:
            return
        lid = self.history_filter
        if lid is not None and lid not in self.lists and not (
                self.history_games(lid) or self.history_runs(lid)):
            lid = self.history_filter = None            # the list is gone with its history
        name = "All Lists" if lid is None else self.history_list_name(lid)
        self.history_filter_button.set_text(fit_text(name, self.f_list, px(250) - px(64)) + "  \u25be")
        self.history_off_note.configure(
            text="" if self.history_enabled else
            "Match History is switched off in Settings > Statistics, so nothing new is recorded.")
        for key, btn in self.history_view_buttons.items():
            btn.set_kind("primary" if key == self.history_view else "neutral")
        # The numbers always count won and lost games of the filtered list(s).
        played = self.history_games(lid, ("won", "lost"))
        st = self.history_stats(played)
        rolled = len(self.history_games(lid, ("rolled",)))
        values = {"played": (str(st["played"]), f"{rolled} rolled" if rolled else ""),
                  "won": (str(st["won"]), ""), "lost": (str(st["lost"]), ""),
                  "rate": ("\u2013" if st["rate"] is None else f"{st['rate']}%", ""),
                  "streak": (str(st["streak"]), f"best {st['best']}")}
        for key, (value, sub) in self.history_stat_labels.items():
            value.configure(text=values[key][0])
            sub.configure(text=values[key][1])
        for child in self.history_inner.winfo_children():
            child.destroy()
        if self.history_view == "chars":
            self.fill_history_characters(lid)
        elif self.history_view == "runs":
            self.fill_history_runs(lid)
        else:
            self.fill_history_games(lid)
        self.history_canvas.yview_moveto(0)
        has_any = lid is not None and (self.history_games(lid) or self.history_runs(lid))
        self.history_reset_button.set_enabled(bool(has_any))
        self.history_export_button.set_enabled(bool(self.history_games(lid)))

    def history_empty(self, text):
        """The grey text shown in an empty view."""
        tk.Label(self.history_inner, text=text, bg=BG, fg=MUTED, font=font(12),
                 justify="center").pack(fill="x", pady=px(70))

    def history_row(self, char, title, detail, tag, entry=None):
        """One row: the character's picture, a title, a grey detail line and a coloured tag
        on the right (tag: a key of RESULT_TAGS, or None). entry: the game or run the row
        shows; then a right-click on the row offers "Delete Entry"."""
        row = tk.Frame(self.history_inner, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        row.pack(fill="x", pady=px(3), padx=(0, px(4)))
        if entry is not None:
            # After the row's parts are made: bind the right-click on the row and all of them.
            self.after_idle(lambda: self.bind_history_menu(row, entry))
        photo = self.history_tile(char) if char else None
        if photo is not None:
            tk.Label(row, image=photo, bg=CARD).pack(side="left", padx=(px(8), 0), pady=px(6))
        else:                                             # no picture: keep the text aligned
            tk.Frame(row, bg=CARD, width=px(52) if char else px(0), height=px(44)).pack(side="left")
        if tag is not None:
            text, colour = RESULT_TAGS[tag]
            tk.Label(row, text=text, bg=colour, fg=TEXT, font=font(10, True), width=7,
                     pady=px(3)).pack(side="right", padx=px(12))
        texts = tk.Frame(row, bg=CARD)
        texts.pack(side="left", fill="x", expand=True, padx=px(10), pady=px(6))
        tk.Label(texts, text=title, bg=CARD, fg=TEXT, font=font(12, True), anchor="w").pack(fill="x")
        tk.Label(texts, text=detail, bg=CARD, fg=MUTED, font=font(10), anchor="w",
                 justify="left", wraplength=px(380)).pack(fill="x")

    def bind_history_menu(self, row, entry):
        """Right-click (Button-3) anywhere on a row opens its menu with "Delete Entry"."""
        def popup(event):
            """Shows the menu where the mouse was right-clicked."""
            menu = self.make_menu()
            menu.add_command(label="Delete Entry", command=lambda: self.delete_history_entry(entry))
            self.popup_menu(menu, event.x_root, event.y_root)
        todo = [row]
        while todo:
            w = todo.pop()
            try:
                w.bind("<Button-3>", popup)
            except tk.TclError:
                return                                    # the row was redrawn meanwhile
            todo.extend(w.winfo_children())

    def fill_history_games(self, lid):
        """The Games view: every Won!, Lost! (and roll), newest first."""
        games = self.history_games(lid)
        if not games:
            self.history_empty("No games yet.\n\nPress Won! or Lost! after a game and it shows up here.")
            return
        for g in reversed(games[-GAMES_SHOWN:]):
            when = time.strftime("%d %b %Y, %H:%M", time.localtime(g["t"]))
            detail = when if lid is not None else f"{g.get('list', '')}  \u00b7  {when}"
            self.history_row(g["char"], g.get("name") or self.label_name(g["char"]), detail,
                             g["result"], entry=g)
        if len(games) > GAMES_SHOWN:
            tk.Label(self.history_inner, text=f"Showing the newest {GAMES_SHOWN} of {len(games)} "
                                              "entries. Export them all as a CSV file.",
                     bg=BG, fg=DIM, font=font(10)).pack(anchor="w", pady=(px(6), 0))

    def fill_history_characters(self, lid):
        """The Characters view: wins, losses and win rate per character."""
        rows = self.character_stats(self.history_games(lid), self.history_sort)
        if not rows:
            self.history_empty("No games yet.")
            return
        # The sort button, as the first row of the scrolling area (so the window keeps its size).
        sort_row = tk.Frame(self.history_inner, bg=BG)
        sort_row.pack(fill="x", pady=(0, px(6)), padx=(0, px(4)))
        RoundButton(sort_row, dict(CHAR_SORTS)[self.history_sort], self.cycle_history_sort,
                    "neutral", width=px(170), height=px(32), size=10).pack(side="right")
        tk.Label(sort_row, text="Sorted By", bg=BG, fg=MUTED, font=font(10)).pack(
            side="right", padx=(0, px(8)))
        for char, name, won, lost, rolled, rate in rows:
            parts = [f"{won} won", f"{lost} lost"]
            if rolled:
                parts.append(f"rolled {rolled}\u00d7")
            title = name + ("" if rate is None else f"   {rate}%")
            self.history_row(char, title, "  \u00b7  ".join(parts), None)

    def fill_history_runs(self, lid):
        """The Runs view: finished runs (won, lost, reset), newest first."""
        runs = self.history_runs(lid)
        if not runs:
            self.history_empty("No finished runs yet.\n\nA run ends when every character is "
                               "completed,\nthe last life is lost, or the progress is reset.")
            return
        for r in reversed(runs):
            parts = [f"{r.get('done', 0)} / {r.get('total', 0)} completed"]
            if r.get("lives"):
                parts.append(f"{r.get('lost', 0)} / {r['lives']} lives lost")
            if "checkpoints" in r:               # Checkpoint Roulette
                n, back = r["checkpoints"], r.get("reopened", 0)
                parts.append(f"{n} checkpoint" + ("" if n == 1 else "s"))
                parts.append(f"{back} character" + ("" if back == 1 else "s") + " lost")
            parts.append(self.history_when(r))
            self.history_row(None, str(r.get("list", "")), "  \u00b7  ".join(parts), r["result"],
                             entry=r)

    @staticmethod
    def history_when(entry):
        """ "21 Dec 2026, 18:40 (2 h 5 min)": when a run ended and how long it took."""
        end = entry.get("end", 0)
        text = time.strftime("%d %b %Y, %H:%M", time.localtime(end))
        mins = max(0, int((end - entry.get("start", end)) // 60))
        if mins >= 60 * 24:
            took = f"{mins // (60 * 24)} d {mins // 60 % 24} h"
        elif mins >= 60:
            took = f"{mins // 60} h {mins % 60} min"
        else:
            took = f"{mins} min"
        return f"{text} ({took})"

    def export_history(self):
        """Export CSV...: saves the games of the current filter as a CSV file for Excel.

        Semicolons separate the columns and the file starts with a byte order mark
        ("utf-8-sig"): that is what Excel with German settings expects, so umlauts and the
        columns come out right on a double-click.
        """
        games = self.history_games(self.history_filter)
        if not games:
            return
        self.native_dialog_open = True
        try:
            path = filedialog.asksaveasfilename(
                parent=self.history_win, title="Export the Statistics",
                defaultextension=".csv", initialfile="Fog Roulette statistics.csv",
                filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")])
        finally:
            self.native_dialog_open = False
            self.reclaim_modal(self.history_win)
        if not path:
            return
        try:
            self.write_history_csv(path, games, self.mode.name)
        except OSError as err:
            log_error("Exporting the history failed", err)
            self.ask("Export Failed", f"The file could not be written:\n{err}")

    @staticmethod
    def write_history_csv(path, games, mode_name):
        """Writes games to a CSV file: Date; Time; Gamemode; List; Character; Result."""
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Date", "Time", "Gamemode", "List", "Character", "Result"])
            for g in games:
                t = time.localtime(g["t"])
                w.writerow([time.strftime("%Y-%m-%d", t), time.strftime("%H:%M", t),
                            mode_name, g.get("list", ""), g.get("name") or g["char"],
                            RESULT_TAGS[g["result"]][0]])

    def reset_history(self):
        """Reset Statistics: deletes the open gamemode's history of the list chosen in the
        filter, after asking.
        Only one list at a time (the button is greyed out for "All Lists")."""
        lid = self.history_filter
        if lid is None:
            return
        name = self.history_list_name(lid)
        if not self.ask("Reset Statistics",
                        f"Delete all games and runs recorded on \u201c{name}\u201d in {self.mode.name}?\n"
                        "Your progress and everything else recorded stay as they are.",
                        ok="Delete", cancel="Cancel", danger=True):
            return
        self.clear_list_history(lid, self.mode.key)
        self.refresh_history_window()

    # ---------- 4. The settings (Settings > Statistics) ----------
    def set_history_enabled(self, on):
        """Switches recording on or off. The recorded history is kept either way."""
        self.history_enabled = bool(on)
        self.save_state()
        self.update_history_card()
        self.update_buttons()

    def set_roll_history(self, on):
        """Switches recording of every roll result on or off."""
        self.roll_history = bool(on)
        self.save_state()
        self.update_history_card()
