"""Fog Roulette - The character grid: pictures (made in worker threads), drawing, mouse.

WHAT THIS FILE DOES
The right half of the main window is a scrollable grid of character cards. This file holds
everything about that grid: making the small pictures, drawing the cards, the hover outline,
the selection glow, clicks, the right-click menu and the mouse wheel. It also has a few
methods that refresh the left side (big portrait, progress, buttons), because those are
always refreshed together with the grid.

MAIN PARTS (in the order they appear)
1. Grid pictures ("thumbs"): get_pool, start_thumbs, pump_thumbs, cancel_thumbs, ...
   They are made in parallel worker threads and handed over to the window bit by bit.
2. Zip files and the disk cache: release_files_soon, release_files, tidy_cache.
3. Big portrait pictures: make_tile, get_tile (a small memory cache of PhotoImages).
4. Refreshing the window: refresh_all, update_progress, show_character, update_buttons.
5. Grid geometry and drawing: cell_size, card_size, cell_xy, draw_grid, set_highlight, ...
6. Mouse: hover, mouse wheel (with touchpads), click, double-click, right-click menu.
7. The search box: search_filter, on_search_change, apply_search, clear_search. The grid
   shows self.grid_names = the characters in play that match the search, in the order chosen
   in the sort menu (open_sort_menu, set_sort, sort_names); every click and
   card position uses that list, while Roll and the progress use all of self.characters.

HOW IT CONNECTS
GridMixin is a "mixin": a class that is never used on its own. The main window class
FogRoulette (app.py) inherits from it and from several other mixins, so all their methods end
up on one object. That is why the methods here use `self.store`, `self.characters`,
`self.save_state()` and so on, which are created or defined in other files (app.py, state.py,
locations.py, lists.py, game.py, dialogs.py). The pictures themselves are made by images.py
(build_thumb_pair, tile_from_base, the ImageStore that reads folders and zips) and graphics.py
(rounded cards, glows, name plates). app.py binds the mouse events to the methods here.

IMPORTANT IDEAS FOR NEWCOMERS
- Only the main thread may touch tkinter (the window, canvases, PhotoImages). tkinter is not
  thread-safe: using it from another thread can crash or freeze the app at random. So the
  worker threads only make plain Pillow images, and the main thread turns them into
  PhotoImages.
- A PhotoImage is a picture that tkinter can show. tkinter does NOT keep a Python reference to
  it: if the last Python variable that points to it goes away, the picture disappears from
  the screen (it turns blank). That is why pictures are kept in lists and dicts such as
  self.thumbs, self.tiles and self.grid_refs.
- self.after(ms, func) asks tkinter to call func once, ms milliseconds later, from the main
  thread. It returns an id that after_cancel(id) can use to cancel it. after_idle(func) runs
  func as soon as the window has nothing else to do. Long work is split into small pieces
  with after(), so the window stays responsive in between.
- A ThreadPoolExecutor is a small team of worker threads. pool.submit(func, args) hands it a
  job and returns a "future": an object that later holds the job's result (future.done(),
  future.result()).
- px(n) (theme.py) scales a size in pixels by the Windows display scaling, so the layout
  looks the same at 100 % and at 150 %.
"""
import collections
import concurrent.futures
import itertools
import math
import os
import time
import tkinter as tk
import tkinter.font as tkfont
from PIL import ImageTk
from .config import DISABLED_TEXT, SORT_MODES
from .resources import TYPE_ONE
from .theme import ACCENT, ACCENT2, BORDER, CARD, CARD_DONE, DIM, GOLD, GREEN, GREEN_DARK, GRID_SIZES, GRID_TWO_LINE, MUTED, SURFACE, TEXT, font, mix, px
from . import theme
from .animations import lose_ticks
from .graphics import PLATE, RISK, alt_button_img, check_badge, glow_img, nameplate_img, rounded_img
from .images import BASE_PX, build_thumb_pair, file_digits, tidy_cache, tile_from_base
from .widgets import fit_text


class GridMixin:
    """Part of the FogRoulette window class: the character grid.

    Holds the grid pictures (made in worker threads), the drawing of the cards, the hover and
    selection highlights, and all mouse handling of the grid. See the module docstring for
    how the pieces fit together.
    """

    def thumb_params(self):
        """The look of a grid picture: (size, corner radius, open frame, completed frame).

        Each frame is (colour 1, colour 2, ring width, mat width) as tile_from_base in
        images.py expects it: a gradient ring in the two colours, then a dark mat, then the
        picture. "Open" uses the purple accent colours, "completed" the greens. The colours
        are mixed with the card colour so the frame is softer than the pure accent.
        Used by start_thumbs, rebuild_thumb and the placeholders in thumb_image, so all grid
        pictures share exactly the same look.
        """
        open_frame = (mix(ACCENT, CARD, .42), mix(ACCENT2, CARD, .42), px(2), px(3))
        done_frame = (mix(GREEN_DARK, CARD_DONE, .5), mix(GREEN, CARD_DONE, .6), px(2), px(3))
        # 100 px pictures with a 14 px corner radius (draw_grid leaves room for exactly 100)
        return px(100), px(14), open_frame, done_frame

    def get_pool(self):
        """The worker threads that prepare the grid pictures (created on first use).

        They only ever touch Pillow images (never anything of tkinter); the window itself is
        only used from the main thread. The same pool also runs the cache tidy-up.
        Returns the ThreadPoolExecutor.
        """
        if self.thumb_pool is None:
            # One core is left for the main thread (the window). At least 2 workers so slow
            # disks still overlap, at most 6 because more threads mostly fight over the disk
            # and over Python's global lock instead of being faster.
            workers = max(2, min(6, (os.cpu_count() or 4) - 1))
            self.thumb_pool = concurrent.futures.ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="pictures")
        return self.thumb_pool

    def cancel_thumbs(self):
        """Stops a running picture load: the pump timer and every job that has not started.

        Called before the locations are read again (scan_folder in locations.py) and when the
        window closes (destroy in app.py). Jobs that a worker is already running cannot be
        stopped; they finish, but their result is simply never collected.
        """
        if self.thumb_job is not None:
            try:
                self.after_cancel(self.thumb_job)
            except Exception:
                pass                          # the timer already ran or the window is closing
            self.thumb_job = None
        for _, _, fut in self.thumb_futures:
            fut.cancel()                      # only works for jobs that are still waiting
        self.thumb_futures.clear()
        self.thumb_total = self.thumb_done = 0

    def shutdown_pool(self):
        """Lets the worker threads end (called once, when the window is destroyed).

        wait=False: the window does not wait for running jobs, so closing is instant.
        cancel_futures=True: jobs that have not started are dropped.
        """
        pool, self.thumb_pool = self.thumb_pool, None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)

    def start_thumbs(self):
        """Starts making the grid pictures of all characters in the worker threads.

        Called at the end of scan_folder (locations.py), i.e. at start-up and after every
        rescan of the resource locations. The characters of the active list come first, so
        the visible grid fills up first; the others (excluded, or on other lists) follow,
        because the Excluded window and the list editor need them too. Each job runs
        build_thumb_pair (images.py), which returns two Pillow images: the normal picture and
        the dimmed "completed" one. pump_thumbs then collects the results.
        """
        playing = set(self.characters)
        order = list(self.characters) + [n for ids in self.resources.values() for n in ids if n not in playing]
        self.thumb_total, self.thumb_done = len(order), 0
        self.placeholders = None              # made again with the current sizes when needed
        self.update_loading_hint()
        if order:
            size, radius, open_frame, done_frame = self.thumb_params()
            pool = self.get_pool()
            # A deque (a list that is fast to remove from anywhere near the front) of
            # (name, picture source, future). The source is remembered so pump_thumbs can
            # tell whether the style of the character was changed while the job was running.
            self.thumb_futures = collections.deque(
                (name, self.current_source(name), pool.submit(build_thumb_pair, self.store, self.current_source(name), size,
                                   radius, open_frame, done_frame))
                for name in order)
            # 1 ms: start collecting almost at once, but only after the current code has ended
            self.thumb_job = self.after(1, self.pump_thumbs)

    def pump_thumbs(self):
        """Collects finished grid pictures and shows them; runs again and again via after().

        Takes the pictures the worker threads have finished (the visible characters come
        first), turns them into window images (PhotoImages) in small time slices and puts them
        into the grid. The pictures are made in parallel; pictures that were made before are
        read from the disk cache (see ImageStore.base in images.py).
        Each run works for at most 30 ms, so the window stays smooth while hundreds of
        pictures load. When everything is done, the zip files are unlocked and the disk cache
        is tidied up.
        """
        self.thumb_job = None
        t0 = time.perf_counter()
        got = False
        futures = self.thumb_futures
        while futures and time.perf_counter() - t0 < 0.03:     # a 30 ms slice, then a break
            # Look only at the first 24 jobs: they are the next ones in grid order and
            # searching the whole queue every time would be slow with many characters.
            # Finished jobs are taken in any order among those 24.
            pick = next((i for i, (_, _, f) in enumerate(itertools.islice(futures, 24)) if f.done()), None)
            if pick is None:
                break                          # nothing finished yet: wait for the workers
            name, src, fut = futures[pick]
            del futures[pick]
            try:
                pic_open, pic_done = fut.result()
            except Exception:
                pic_open = pic_done = None     # the job failed: made again below, on this thread
            if name in self.sources:
                if pic_open is not None and src == self.current_source(name):
                    # PhotoImage must be made here, on the main thread (never in a worker)
                    self.thumbs[name] = (ImageTk.PhotoImage(pic_open), ImageTk.PhotoImage(pic_done))
                else:
                    # failed, or the style was switched while the worker was busy: the
                    # picture is out of date, so it is made again right now
                    self.rebuild_thumb(name)
                self.apply_thumb(name)
            self.thumb_done += 1
            self.thumb_last = self.label_name(name)   # shown on the loading window
            got = True
        self.update_loading_hint()
        if futures:
            # Something arrived: come back quickly (4 ms). Nothing yet: wait a bit longer
            # (12 ms) so the main thread does not spin while the workers are still busy.
            self.thumb_job = self.after(4 if got else 12, self.pump_thumbs)
        else:
            self.store.release()                 # all pictures done: unlock the zip files
            self.after_idle(self.tidy_cache)

    def tidy_cache(self):
        """Removes old, unused preview files from the disk cache (once per run).

        Called by pump_thumbs after all pictures are ready. The real work is tidy_cache in
        images.py, which runs in a worker thread because it only touches files. Old unused
        previews are only removed when every location could be read, so nothing is thrown
        away just because a drive is not connected.
        """
        if self.cache_tidied:
            return
        self.cache_tidied = True
        # A copy: the workers may still add keys to store.used_keys while tidy_cache reads it
        used = set(self.store.used_keys)
        # loc_status holds an error text per location ("" when it was read fine). Disabled
        # locations and built-in zips that are gone do not count: they are not "unreadable
        # for a moment", so they must not keep old previews forever.
        readable = not any(err for key, err in self.loc_status.items()
                           if err and err != DISABLED_TEXT and not self.loc_map[key].missing)
        # Note: this calls the function tidy_cache from images.py (imported at the top), not
        # this method; inside the class, the bare name means the module-level function.
        self.get_pool().submit(tidy_cache, used, readable)

    def release_files_soon(self):
        """Unlocks the zip files 2 seconds after the last big picture was read.

        Called by make_tile after every read. Each call restarts the 2-second timer, so
        during a roll (many reads quickly after each other) the zips stay open, and they are
        closed only once things are quiet. Windows locks a file while it is open, so without
        this a zip could not be replaced or deleted while the app is running.
        """
        if self.release_job:
            self.after_cancel(self.release_job)
        self.release_job = self.after(2000, self.release_files)

    def release_files(self):
        """Closes the open zip files (the timer of release_files_soon ends here).

        They are opened again automatically the next time a picture is needed.
        """
        self.release_job = None
        if not self.thumb_futures:               # never while worker threads are reading
            self.store.release()

    def wait_thumbs(self, timeout=30):
        """Waits until all grid pictures are ready (used by the tests, not by the app).

        Keeps the window working (self.update() handles pending events and after() timers,
        which is what lets pump_thumbs run) until all pictures are in and, once start-up has
        reached its last stage (stage 4), the main window has been revealed. Gives up after
        `timeout` seconds.
        """
        end = time.time() + timeout
        while ((self.thumb_done < self.thumb_total or (self.stage >= 4 and not self.revealed))
               and time.time() < end):
            self.update()
            time.sleep(0.01)
        self.update()

    def thumb_image(self, name, done):
        """The grid picture of a character as a PhotoImage.

        done=True gives the dimmed "completed" version. While the real picture is still being
        made, an empty frame (a placeholder) of the same size is returned instead.
        """
        pair = self.thumbs.get(name)
        if pair:
            return pair[1 if done else 0]
        if not getattr(self, "placeholders", None):          # not ready yet: an empty frame
            size, radius, open_frame, done_frame = self.thumb_params()
            # tile_from_base with None draws the frame and the card colour, but no picture
            self.placeholders = (
                ImageTk.PhotoImage(tile_from_base(None, size, radius, False, open_frame)),
                ImageTk.PhotoImage(tile_from_base(None, size, radius, True, done_frame)))
        return self.placeholders[1 if done else 0]

    def apply_thumb(self, name):
        """Puts the current grid picture of a character into its card (if it is in the grid).

        Called when a picture has arrived, so only that one canvas item changes and the
        whole grid does not have to be drawn again.
        """
        item = self.thumb_items.get(name)
        if item is not None:
            self.grid_canvas.itemconfig(item, image=self.thumb_image(name, self.is_done(name)))

    def rebuild_thumb(self, name):
        """Makes the grid pictures of one character right now, on the main thread.

        Used when a worker's picture failed or is out of date (pump_thumbs) and when the user
        switches a character's style (set_style in locations.py). Slower than the workers,
        but it is only ever one picture at a time.
        """
        size, radius, open_frame, done_frame = self.thumb_params()
        pic_open, pic_done = build_thumb_pair(self.store, self.current_source(name), size, radius,
                                              open_frame, done_frame)
        self.thumbs[name] = (ImageTk.PhotoImage(pic_open), ImageTk.PhotoImage(pic_done))

    def update_loading_hint(self):
        """The small text above the grid: loading progress while pictures load, then tips.

        Called by start_thumbs and on every pump_thumbs run. Does nothing if the label does
        not exist (yet). The text is only set when it really changed, to avoid needless
        redraws.
        """
        label = getattr(self, "hint_label", None)
        if label is None:
            return
        if self.thumb_done < self.thumb_total:
            text = f"Loading images\u2026  {self.thumb_done} / {self.thumb_total}"   # \u2026 = ...
        else:
            text = self.mode.hint_text()
        if label.cget("text") != text:
            label.config(text=text)
            self.fit_hint()

    def fit_list_name(self):
        """Puts the open list's name on the list button, cut with "..." to fit the button's
        current width (fit_header may narrow it); px(64) leaves room for the padding and the
        arrow. \u25be is a small down arrow."""
        width = int(self.list_button.cget("width")) - px(64)
        self.list_button.set_text(fit_text(self.cur_list["name"], self.f_list, width) + "  \u25be")

    def fit_header(self):
        """Keeps the header row above the grid (list button, Excluded, Statistics, search
        box) in one piece when the window gets narrow.

        Step 1: the three buttons give up to a quarter of their width (the list name is cut to
        fit, fit_list_name). Step 2: if even that is not enough, the search box moves down into
        the tip row (the tip shows next to it only if it still fits) and the buttons get as
        much width as there is, up to their full width. It moves back as soon as there is
        room again. The box is measured with its x button, so typing never changes the
        layout. Called when the header changes size.
        """
        head = getattr(self, "head_row", None)
        if head is None:
            return
        try:
            width = head.winfo_width()
            if width <= 1:                       # not laid out yet
                return
            gaps = px(10) * (len(self.header_widths) - 1)
            buttons = sum(w for _, w in self.header_widths)
            search = self.search_box.winfo_reqwidth() + px(12)
            if not self.search_clear.winfo_manager():          # room for the x button too
                search += self.search_clear.winfo_reqwidth() + px(6)
            # How much of their full width the buttons may use next to the search box.
            share = min(1.0, (width - gaps - search) / buttons)
            in_tip = share < 0.75
            if in_tip:
                share = min(1.0, (width - gaps) / buttons)
            changed = False
            for btn, full in self.header_widths:
                new = int(full * share)
                if int(btn.cget("width")) != new:
                    btn.configure(width=new)
                    changed = True
            if changed:
                self.fit_list_name()
            if in_tip != self.search_in_tip:
                self.search_in_tip = in_tip
                box, row = self.search_box, self.tip_row
                box.pack_forget()
                self.hint_label.pack_forget()    # fit_hint puts it back (left of the box)
                if in_tip:
                    box.pack(in_=row, side="right", ipady=px(3))
                else:
                    box.pack(in_=head, side="right", padx=(px(12), 0), ipady=px(3))
                # The box was created before the tip row, so it would be drawn under it;
                # lift() puts it on top again.
                box.lift()
                self.fit_hint()
        except tk.TclError:
            pass

    def fit_hint(self):
        """Shows the small tip (or "Loading images...") left of the three-dots button only
        when it fits completely - next to the search box when fit_header moved the box into
        this row; otherwise hides it, because a cut-off tip looks broken. Called when the row
        changes size and when the tip's text changes."""
        label = getattr(self, "hint_label", None)
        if label is None:
            return
        try:
            row = label.master
            if row.winfo_width() <= 1:                # not laid out yet
                return
            need = label.winfo_reqwidth() + self.sort_button.winfo_reqwidth() + px(8)
            if getattr(self, "search_in_tip", False):          # shares the row with the box
                need += self.search_box.winfo_reqwidth() + px(12)
            if need <= row.winfo_width():
                if not label.winfo_manager():
                    gap = px(12) if getattr(self, "search_in_tip", False) else 0
                    label.pack(side="right", padx=(0, gap))
            elif label.winfo_manager():
                label.pack_forget()
        except tk.TclError:
            pass

    def open_sort_menu(self):
        """The menu of the three-dots button above the grid: how the characters are sorted
        (SORT_MODES in config.py), Reverse Order, and whether the cards show
        the file number as well. The current choice has a check mark."""
        if self.rolling:
            return
        menu = self.make_menu()
        for mode, label in SORT_MODES:
            # Without the completion progress nothing counts as completed.
            off = mode == "open" and not self.mode.tracks
            # The spaces line up the labels of entries without a check mark.
            menu.add_command(label=("\u2713   " if mode == self.sort_by else "       ") + label,
                             state="disabled" if off else "normal",
                             command=lambda m=mode: self.set_sort(m))
        menu.add_separator()
        menu.add_command(label=("\u2713   " if self.sort_reverse else "       ") + "Reverse Order",
                         command=lambda: self.set_sort(self.sort_by, not self.sort_reverse))
        menu.add_separator()
        menu.add_command(label=("\u2713   " if self.file_numbers else "       ") + "File Numbers on Cards",
                         command=lambda: self.set_file_numbers(not self.file_numbers))
        # The button is at the window's right edge, so the menu opens to the left: its width
        # is the longest entry plus Windows' own margins (a guess; it need not be exact).
        btn, fnt = self.sort_button, tkfont.Font(font=font(12))
        labels = [label for _, label in SORT_MODES] + ["File Numbers on Cards"]
        width = max(fnt.measure("       " + label) for label in labels) + px(36)
        self.popup_menu(menu, btn.winfo_rootx() + btn.winfo_width() - width,
                        btn.winfo_rooty() + btn.winfo_height())

    def play_order(self):
        """All characters in play in the order of the grid, without the search. The numbers on
        the cards count it, and In Order (picking.py) plays it."""
        return self.sort_names(self.characters)

    def set_file_numbers(self, on):
        """Shows the file numbers on the cards, or not (sort menu, Settings > Resources). Saves
        and redraws."""
        self.file_numbers = bool(on)
        self.save_state()
        self.refresh_all()
        self.update_numbers_card()

    def set_skip_zeroes(self, on):
        """Shows the file numbers without the zeroes in front, or as written (Settings >
        Characters). Saves and redraws."""
        self.skip_zeroes = bool(on)
        self.save_state()
        self.refresh_all()
        self.update_numbers_card()

    def shown_digits(self, name):
        """The file number of a character as its card shows it: as written in the file name
        ("01"), or with Skip Input Zeroes without the zeroes in front ("1"; "00" is "0"). "" for
        a file without a number."""
        digits = file_digits((self.char_entry(name) or {}).get("file", ""))
        return (digits.lstrip("0") or "0") if digits and self.skip_zeroes else digits

    def draw_number(self, x, y, number, done, side):
        """Draws a small number on a card, for draw_grid. (x, y): the corner it sits in. side:
        "sw" (lower left: the place in the grid) or "se" (lower right: the file number)."""
        c = self.grid_canvas
        nw = max(px(22), self.f_tag.measure(number) + px(12))
        pill = rounded_img(nw, px(20), px(7), PLATE, BORDER, 1)
        self.grid_refs.append(pill)
        c.create_image(x, y, image=pill, anchor=side)
        c.create_text(x + (nw / 2 if side == "sw" else -nw / 2), y - px(10), text=number,
                      tags="number" if side == "sw" else "file_number",
                      fill=DIM if done else MUTED, font=font(9, True))

    def set_sort(self, mode, reverse=None):
        """Sorts the grid another way (from the sort menu), saves the choice and redraws. The
        numbers on the cards change with it, and so does the order in which In Order plays.
        reverse: None keeps Reverse Order as it is."""
        self.sort_by = mode
        if reverse is not None:
            self.sort_reverse = reverse
        self.save_state()
        self.refresh_all()
        self.mode.follow_order()

    def sort_names(self, names):
        """The character ids in the order chosen in the sort menu.

        names come in the usual order (by number, see scan_folder in locations.py). Python's
        sort keeps that order between equal ones, so e.g. two characters of one location stay
        sorted by number.
        """
        if self.sort_by == "name":
            names = sorted(names, key=lambda c: self.shown_name(c).lower())
        elif self.sort_by == "location":         # in the order of the locations in Settings
            place = {loc.id: i for i, loc in enumerate(self.loc_map.values())}
            names = sorted(names, key=lambda c: place.get(self.char_loc.get(c), 0))
        elif self.sort_by == "open":
            names = sorted(names, key=self.is_done)          # False (not completed) first
        elif self.sort_by == "newest":
            names = sorted(names, key=lambda c: -((self.char_entry(c) or {}).get("created") or 0))
        return list(reversed(names)) if self.sort_reverse else list(names)

    def make_tile(self, name, size, radius, dim=False, frame=None, fast=False):
        """A square, rounded picture of a character as a Pillow image (not yet a PhotoImage).

        size, radius: in pixels. dim: the faded "completed" look. frame: an optional picture
        frame, see thumb_params. fast=True always uses the small cached preview, even for big
        sizes (used while rolling, where speed matters more than sharpness).
        Used for the big portrait (get_tile) and by lists.py for the small pictures in the
        list editor and the Excluded window. If the image cannot be read, an empty tile is
        returned instead of an error. Each call restarts the "close the zips" timer.
        """
        src = self.current_source(name)
        try:
            # BASE_PX (256) is the size of the preview cached on disk. Up to that size the
            # preview is sharp enough and much faster than opening the original.
            if size <= BASE_PX or fast:
                base = self.store.base(src)
            else:                                    # bigger than the cached preview: the original
                with self.store.full(src) as im:
                    base = im.convert("RGBA")
        except Exception:
            base = None                          # unreadable file: an empty card is shown
        self.release_files_soon()
        return tile_from_base(base, size, radius, dim, frame)

    def get_tile(self, name, size):
        """The big portrait picture of a character as a PhotoImage, `size` pixels square.

        Called by PortraitView.redraw (portrait.py) every time the portrait is drawn, which
        during a roll is many times a second. Recently used pictures are kept in self.tiles,
        so flipping back to a character is instant.
        """
        if self.tile_size != size:
            # The portrait changed size (window resized): all kept pictures are the wrong size
            self.tiles.clear()
            self.tile_size = size
        fast = self.rolling                      # while rolling: the quick cached preview
        # The key includes `fast`, so the sharp picture is made again after the roll ends
        key = (name, fast)
        tile = self.tiles.pop(key, None)
        if tile is None:
            tile = ImageTk.PhotoImage(self.make_tile(name, size, px(15), fast=fast))
        # Python dicts keep the order in which keys were added. Taking the key out and putting
        # it back moves it to the end, so the dict works as a "least recently used" list:
        # the first key is always the one that was not needed for the longest time.
        self.tiles[key] = tile                   # (newest last)
        while len(self.tiles) > 48:              # keep memory in check with many characters
            self.tiles.pop(next(iter(self.tiles)))   # drop the oldest
        return tile

    def refresh_all(self, redraw_grid=True):
        """Brings the whole main window up to date after a change.

        Updates the progress panel, the big portrait and all buttons, and (unless
        redraw_grid=False) draws the grid again. Called from many places after the state
        changed (completed, reset, list switched, style changed, rescan, ...). Callers pass
        redraw_grid=False when the grid itself did not change, because drawing it again with
        hundreds of cards takes a noticeable moment.
        """
        self.update_progress()
        self.show_character(self.shown)
        self.update_buttons()
        if redraw_grid:
            self.draw_grid()

    # ---------- The search box above the grid ----------
    def search_filter(self, names):
        """The characters whose shown name (with its location tag) or original name contains
        the search text, ignoring upper/lower case. All of them while the search box is empty."""
        var = self.search_var
        q = var.get().strip().lower() if var is not None else ""
        if not q:
            return list(names)
        return [n for n in names
                if q in self.label_name(n).lower() or q in self.base_name(n).lower()]

    def on_search_change(self, *_):
        """The search text changed (each key): redraw the grid a moment later.

        Waits 120 ms after the last key ("debouncing"), so fast typing redraws once.
        Also shows or hides the placeholder text and the clear (x) button.
        """
        empty = not self.search_var.get()
        try:
            if empty and self.focus_get() is not self.search_entry:
                self.search_hint.place(x=px(30), rely=0.5, anchor="w")
            else:
                self.search_hint.place_forget()
            if empty:
                self.search_clear.pack_forget()
            else:
                self.search_clear.pack(side="right", padx=(0, px(6)))
        except (tk.TclError, KeyError):
            pass
        if self.search_var.get().strip().lower() == self.search_last:
            return                               # only the focus changed: no redraw needed
        if self.search_job is not None:
            self.after_cancel(self.search_job)
        self.search_job = self.after(120, self.apply_search)

    def apply_search(self):
        """Redraws the grid for the current search text (see on_search_change)."""
        self.search_job = None
        self.search_last = self.search_var.get().strip().lower()
        self.draw_grid()

    def clear_search(self, event=None):
        """Empties the search box (the x button, Esc in the box, and a new roll).
        Returns "break" so Esc does nothing else."""
        if self.search_var is not None and self.search_var.get():
            self.search_var.set("")
            if self.search_job is not None:
                self.after_cancel(self.search_job)
            self.apply_search()                  # at once, not 120 ms later
        return "break"

    def update_progress(self):
        """Brings the bars of the open gamemode up to date (Roulette: the completion bar)."""
        self.mode.update_progress()

    def show_character(self, name):
        """Shows `name` in the big portrait (None shows the empty "Ready?" card).

        Picks the mode and the two frame colours: grey when empty, green when completed,
        the purple accents when not completed. While rolling the colours are kept as they
        are, because the roll animation (game.py) changes them on every step.
        The colours are stored in self.theme, which set_highlight also uses for the glow
        around the selected grid card, so both always match.
        """
        if name is None:
            mode, colors = "empty", (BORDER, BORDER)
        elif self.rolling:
            mode, colors = "rolling", self.theme
        elif self.is_done(name):
            mode, colors = "done", (GREEN_DARK, GREEN)
        else:
            mode, colors = "open", (ACCENT, ACCENT2)
        self.theme = colors
        self.portrait.show(name, mode, colors)

    def update_buttons(self):
        """Sets the text and the enabled/disabled state of every main-window button.

        Called after anything that can change them (roll start/end, completed, a life lost,
        list switched, settings changed...). While a roll is running almost everything is
        disabled, so the state cannot change under the animation. The buttons and bars under
        the portrait are updated by the open gamemode. Also refreshes the names on the gamemode
        and list buttons and the count on the Excluded button.
        """
        busy = self.rolling
        self.mode.update_buttons(busy)
        self.update_mode_button()
        self.update_game_button()
        self.settings_button.set_enabled(not busy)
        self.fit_list_name()
        self.list_button.set_enabled(not busy)
        # Only excluded characters whose image exists right now are counted
        # Excluded by hand on this list, plus those without an image excluded automatically.
        auto = sum(1 for f in self.in_game(self.list_members())
                   if self.is_auto_excluded(f) and f not in self.archived)
        self.archive_button.set_text(f"Excluded ({len(self.archived & set(self.all_files)) + auto})")
        self.archive_button.set_enabled(not busy)
        if self.history_button is not None:
            self.history_button.set_enabled(not busy)

    # Grid geometry
    # Every card sits in a "cell" of 132 x 162 px; the card is 10 px smaller in both
    # directions, which leaves the gap between cards. The first row starts 6 px from the top.
    # cell_xy, cell_at, ensure_visible and draw_grid all rely on these same numbers, so
    # change them together.
    # Extra card height for the row with the location tag under the name plate. Only used
    # while at least one card in the grid shows a tag (self.grid_tag_row, set by draw_grid),
    # so the cards keep their usual size when there are no tags.
    TAG_ROW = 20

    def cell_size(self):
        """(width, height) of one grid cell: a card plus the gap around it (taller while the
        grid shows location tags, see TAG_ROW)."""
        extra = self.TAG_ROW if getattr(self, "grid_tag_row", False) else 0
        return px(132), px(162 + extra)

    def card_size(self):
        """(width, height) of one card: the cell minus a 10 px gap."""
        cw, ch = self.cell_size()
        return cw - px(10), ch - px(10)

    def cell_xy(self, idx):
        """Top-left corner, in canvas coordinates, of the card number `idx` (0 = first)."""
        cw, ch = self.cell_size()
        row, col = divmod(idx, self.grid_cols)       # divmod gives (idx // cols, idx % cols)
        return self.grid_x0 + col * cw, px(6) + row * ch

    def draw_grid(self):
        """Draws the whole grid from scratch on the grid canvas.

        Called by refresh_all, after the window was resized (on_grid_configure), and once
        when the window is revealed. Everything is deleted and drawn again: the cards,
        pictures, name plates, check badges and style buttons. Also creates the hidden
        canvas items for the selection glow/frame and the hover outline, which set_highlight
        and set_hover later only move around. When there are no characters, a hint text
        is shown instead.
        """
        c = self.grid_canvas
        c.delete("all")
        self.grid_refs = []                      # PhotoImages of the grid (kept alive here)
        self.hover_name = None
        # The cards shown: the characters in play, narrowed down by the search box and in the
        # order of the sort menu. Worked
        # out first, because the card size depends on whether any of them shows a tag.
        self.grid_names = self.sort_names(self.search_filter(self.characters))
        tags = {n: self.location_tag(n) for n in self.grid_names}
        # Taken from all characters in play, not only the search results, so the cards keep
        # their height while you type.
        self.grid_tag_row = self.resource_tags or any(
            self.location_tag(n) or self.owner_tag(n) for n in self.characters)
        # winfo_width is 1 before the canvas is shown for the first time, so at least one
        # column's width is used
        width = max(c.winfo_width(), self.cell_size()[0] + px(6))
        self.last_grid_width = c.winfo_width()
        cw, ch = self.cell_size()
        self.glow_item = self.frame_item = self.hover_item = None
        self.thumb_items = {}                    # name -> canvas item of its picture
        if not self.grid_names:
            if self.characters:                  # only the search hides them
                text = f"No character matches \u201c{self.search_var.get().strip()}\u201d."
            elif self.all_files:
                text = "Everything is excluded.\nOpen Excluded to restore them."
            elif self.open_game:
                text = f"{self.game_names[self.open_game]} has nothing for this gamemode."
            else:
                text = "Your images will appear here.\nOpen Settings and add a resource location with your images."
            c.create_text(width / 2, px(160), fill=MUTED, font=font(13), justify="center",
                          width=width - px(60), text=text)
            c.configure(scrollregion=(0, 0, width, 1))      # nothing to scroll
            self.grid_height = 1
            return
        # As many columns as fit; the last card does not need the 10 px gap on its right
        self.grid_cols = max(1, (width - px(6)) // cw)
        # Center the grid horizontally
        self.grid_x0 = max(px(6), (width - (self.grid_cols * cw - px(10))) // 2)
        cardw, cardh = self.card_size()
        r = px(16)                               # corner radius of the cards
        # Created first, so it lies below all cards: the soft glow of the selected card
        self.glow_item = c.create_image(0, 0, state="hidden")
        # The card backgrounds, name plates and badge are the same for every card, so they
        # are made once here (graphics.py also caches them with lru_cache)
        card_normal = rounded_img(cardw, cardh, r, CARD, BORDER, 1)
        card_done = rounded_img(cardw, cardh, r, CARD_DONE, BORDER, 1)
        badge, badge_risk = check_badge(px(24), GREEN_DARK), check_badge(px(24), RISK)
        plate_w, plate_h = cardw - px(10), px(28)
        plate_open = nameplate_img(plate_w, plate_h, px(8), mix(ACCENT, PLATE, .15),
                                   mix(ACCENT2, PLATE, .15), px(2))
        plate_done = nameplate_img(plate_w, plate_h, px(8), mix(GREEN_DARK, PLATE, .5),
                                   mix(GREEN, PLATE, .6), px(2))
        text_w = plate_w - 2 * px(16)            # the rivets at both plate ends stay free
        # The cached pictures could be pushed out of graphics.py's caches later; keeping them
        # here guarantees they stay visible as long as this grid is shown
        self.grid_refs += [card_normal, card_done, badge, badge_risk, plate_open, plate_done]
        thumb = px(100)                          # must match the size in thumb_params
        # The place in the grid, with a dot ("1."); a search does not change it, so a card found keeps its number.
        numbers = {n: f"{i}." for i, n in enumerate(self.play_order(), 1)}
        for idx, name in enumerate(self.grid_names):
            x0, y0 = self.cell_xy(idx)
            x1 = x0 + cardw
            cx = x0 + cardw / 2
            done = self.is_done(name)
            c.create_image(x0, y0, image=card_done if done else card_normal, anchor="nw")
            # The picture 10 px below the card's top edge (create_image places the centre)
            self.thumb_items[name] = c.create_image(cx, y0 + px(10) + thumb / 2,
                                                    image=self.thumb_image(name, done))
            # Largest font size at which the name fits, or two lines (widgets.FitFonts)
            label, size = self.fit.fit(self.shown_name(name), text_w, GRID_SIZES,
                                       two_line=GRID_TWO_LINE)
            # Centre of the name plate, near the bottom (higher when a tag row follows).
            ply = y0 + cardh - px(20 + (self.TAG_ROW if self.grid_tag_row else 0))
            c.create_image(cx, ply, image=plate_done if done else plate_open)
            # 1 px higher than the plate centre: the plate's underline takes the bottom edge
            c.create_text(cx, ply - px(1), text=label, fill=MUTED if done else TEXT,
                          font=font(size), justify="center")
            # The numbers in the lower corners of the picture
            self.draw_number(x0 + px(6), y0 + px(10) + thumb, numbers[name], done, "sw")
            if self.file_numbers:
                digits = self.shown_digits(name)
                if digits:
                    self.draw_number(x1 - px(6), y0 + px(10) + thumb, digits, done, "se")
            if done:
                # Check mark, top left; orange: not behind a checkpoint yet (checkpoint.py)
                c.create_image(x0 + px(16), y0 + px(16),
                               image=badge_risk if self.mode.risk_shown(name) else badge)
            note = None if done else self.mode.card_badge(name)
            if note:                                 # e.g. "2/3" wins, in the same corner
                nw = self.f_tag.measure(note) + px(14)
                pill = rounded_img(nw, px(20), px(10), mix(ACCENT, SURFACE, .45), ACCENT2, 1)
                self.grid_refs.append(pill)
                c.create_image(x0 + px(6), y0 + px(6), image=pill, anchor="nw")
                c.create_text(x0 + px(6) + nw / 2, y0 + px(16), text=note, fill=TEXT, font=font(9, True))
            # The tags: small pills in their own row under the name plate, at the bottom of the
            # card. The resource type (Settings) and the location (characters.py decides when).
            pills, room = [], cardw - px(20)
            if self.resource_tags:
                text = fit_text(TYPE_ONE[self.char_type.get(name, "characters")], self.f_tag, room)
                pills.append((text, ACCENT2, self.f_tag.measure(text) + px(14)))
                room -= pills[0][2] + px(4)
            owner = self.owner_tag(name)
            if owner:                                    # who it belongs to (assign.py)
                text = fit_text(owner, self.f_tag, room - (px(14) if pills else 0))
                pills.append((text, GREEN, self.f_tag.measure(text) + px(14)))
                room -= pills[-1][2] + px(4)
            if tags[name] and (not owner or room > px(50)):
                text = fit_text(tags[name], self.f_tag, room - (px(14) if pills else 0))
                pills.append((text, GOLD, self.f_tag.measure(text) + px(14)))
            tx = cx - (sum(p[2] for p in pills) + px(4) * (len(pills) - 1)) / 2
            for text, color, tw in pills:
                pill = rounded_img(tw, px(18), px(9), mix(CARD, "#000000", .35), BORDER, 1)
                self.grid_refs.append(pill)
                ty = y0 + cardh - px(14)                 # centre of the tag row
                c.create_image(tx + tw / 2, ty, image=pill)
                c.create_text(tx + tw / 2, ty, text=text, fill=color, font=font(9, True))
                tx += tw + px(4)
            if self.alternates.get(name):                 # little styles button, top right
                # (alt_button_hit uses the same centre to detect clicks on it)
                c.create_image(x1 - px(16), y0 + px(16),
                               image=alt_button_img(px(26), bool(self.style_of(name))))
        # Created last, so they lie on top of all cards
        self.hover_item = c.create_image(0, 0, state="hidden", anchor="nw")
        self.frame_item = c.create_image(0, 0, state="hidden", anchor="nw")
        rows = math.ceil(len(self.grid_names) / self.grid_cols)
        self.grid_height = px(6) + rows * ch
        # scrollregion tells the canvas (and its scrollbar) how big the scrollable area is
        c.configure(scrollregion=(0, 0, width, self.grid_height))
        self.set_highlight(self.shown)

    def tick_spots(self, names):
        """Where the check marks of these characters are on the grid now, for drop_ticks."""
        names = set(names)
        return [(x + px(16), y + px(16)) for i, n in enumerate(self.grid_names) if n in names
                for x, y in [self.cell_xy(i)]]

    def drop_ticks(self, spots, safe=False):
        """The check marks leave their cards: a loss opened these characters again
        (checkpoint.py). How they do it is chosen in Settings > Appearance > Animations
        (Progress Lost). spots: from tick_spots, taken before the cards were redrawn. safe: they
        were green, not orange. A redraw of the grid in the meantime ends it."""
        if self.progress_animation == "off":
            return
        c = self.grid_canvas
        top, height = c.canvasy(0), c.winfo_height()
        badge = ImageTk.getimage(check_badge(px(24), GREEN_DARK if safe else RISK)).convert("RGBA")
        lose_ticks(c, self.progress_animation,
                   [(x, y) for x, y in spots if -px(30) < y - top < height + px(30)], badge, theme.SCALE)

    def set_highlight(self, name):
        """Marks `name` in the grid as selected: a glow behind it and a frame around it.

        Uses the colours in self.theme, so the highlight matches the big portrait. Called
        after a click, on every step of the roll animation (game.py) and at the end of
        draw_grid. Hides the highlight when the character is not in the grid. Also scrolls
        the grid so the card can be seen.
        """
        c = self.grid_canvas
        if self.glow_item is None:
            return                               # the grid is empty or not drawn yet
        if name not in self.grid_names:
            c.itemconfig(self.glow_item, state="hidden")
            c.itemconfig(self.frame_item, state="hidden")
            return
        idx = self.grid_names.index(name)
        x0, y0 = self.cell_xy(idx)
        cardw, cardh = self.card_size()
        c1 = self.theme[0]
        # glow_img returns (picture, padding); the padding is not needed because the glow
        # is placed by its centre
        glow, _ = glow_img(cardw, cardh, px(16), c1, px(16))
        frame = rounded_img(cardw, cardh, px(16), None, c1, px(3))   # fill None = only a ring
        self.highlight_refs = (glow, frame)      # replaces the previous ones (keeps them alive)
        c.itemconfig(self.glow_item, image=glow, state="normal")
        c.coords(self.glow_item, x0 + cardw / 2, y0 + cardh / 2)
        c.itemconfig(self.frame_item, image=frame, state="normal")
        c.coords(self.frame_item, x0, y0)
        self.ensure_visible(idx)

    def ensure_visible(self, idx):
        """Scrolls the grid so card number `idx` is fully visible (centred if it was not)."""
        _, ch = self.cell_size()
        top = px(6) + (idx // self.grid_cols) * ch
        view_top = self.grid_canvas.canvasy(0)       # canvas y shown at the top of the view
        view_h = self.grid_canvas.winfo_height()
        if self.grid_height <= view_h:
            return                                   # everything fits: nothing to scroll
        if top < view_top or top + ch > view_top + view_h:
            # yview_moveto wants a fraction (0..1) of the whole height, not pixels
            self.grid_canvas.yview_moveto(max(0, top - (view_h - ch) / 2) / self.grid_height)

    def cell_at(self, x, y):
        """Index of the card under the mouse at (x, y), or None (gap, margin, empty space).

        x, y are event coordinates, i.e. relative to the visible part of the canvas.
        canvasx/canvasy turn them into canvas coordinates, which take the scrolling into
        account.
        """
        if not self.grid_names:
            return None
        cw, ch = self.cell_size()
        cardw, cardh = self.card_size()
        cx = self.grid_canvas.canvasx(x) - self.grid_x0
        cy = self.grid_canvas.canvasy(y) - px(6)
        if cx < 0 or cy < 0:
            return None
        col, row = int(cx // cw), int(cy // ch)
        # Right of the last column, or in the gap between two cards: no card
        if col >= self.grid_cols or cx - col * cw > cardw or cy - row * ch > cardh:
            return None
        idx = row * self.grid_cols + col
        return idx if idx < len(self.grid_names) else None   # the last row may be half full

    def set_hover(self, name):
        """Shows a thin outline around the card under the mouse (None hides it).

        Called on every mouse movement over the grid (on_grid_motion), when the mouse leaves
        the grid (bound in app.py) and when a roll starts (game.py). Returns at once when the
        hovered card did not change, because mouse movements come very often. No outline
        while rolling.
        """
        if self.hover_item is None or name == self.hover_name:
            return
        self.hover_name = name
        c = self.grid_canvas
        if name is None or self.rolling:
            c.itemconfig(self.hover_item, state="hidden")
            return
        x0, y0 = self.cell_xy(self.grid_names.index(name))
        cardw, cardh = self.card_size()
        img = rounded_img(cardw, cardh, px(16), None, "#6a56d8", px(2))  # a soft purple ring
        self.hover_ref = img                     # replaces the previous one (keeps it alive)
        c.itemconfig(self.hover_item, image=img, state="normal")
        c.coords(self.hover_item, x0, y0)
        if self.frame_item is not None:
            # the selection frame stays above the hover outline, so it is never hidden by it
            c.tag_raise(self.frame_item)

    def on_grid_motion(self, event):
        """Mouse moved over the grid: update the hover outline."""
        idx = self.cell_at(event.x, event.y)
        self.set_hover(self.grid_names[idx] if idx is not None else None)

    def on_grid_configure(self, event):
        """The grid canvas changed size (tkinter's <Configure> event): redraw it soon.

        Only the width matters (it decides the number of columns); height changes are
        ignored. While the window edge is dragged this event comes many times a second, so
        the redraw waits until no new event came for 60 ms ("debouncing"): each new event
        cancels the waiting redraw and starts a new 60 ms wait.
        """
        if event.width == self.last_grid_width:
            return
        if self.redraw_job:
            self.after_cancel(self.redraw_job)
        self.redraw_job = self.after(60, self.draw_grid)

    def bind_wheel(self):
        """Connects the mouse wheel and the touchpad to scrolling, for the whole app.

        Called once by build_ui (app.py). Which window receives a wheel event depends on the
        Tk version that comes with Python: older Tk sends it to the window with the keyboard
        focus, newer Tk to the window under the mouse, and newer Tk sends touchpad scrolling
        as its own event (<TouchpadScroll>). So:
        - the handlers are bound with bind_all: they run whichever widget gets the event;
        - they do not trust that widget, but look up what is under the mouse (scroll_target);
        - the keyboard focus follows the mouse between the app's own windows (on_pointer_enter),
          for the Tk versions that send the wheel to the focus.
        Buttons 4 and 5 are how Linux reports the wheel; on Windows they never come.
        """
        self.bind_all("<MouseWheel>", self.on_mousewheel)
        for sequence, handler in (("<Button-4>", self.on_mousewheel),
                                  ("<Button-5>", self.on_mousewheel),
                                  ("<TouchpadScroll>", self.on_touchpad)):
            try:
                self.bind_all(sequence, handler)
            except tk.TclError:              # this Tk does not know the event (Tk 8.6: touchpad)
                pass
        self.bind_all("<Enter>", self.on_pointer_enter, add="+")
        self.bind_all("<ButtonPress>", self.on_any_press, add="+")

    def wheel_scrollbar(self, scrollbar):
        """Lets the wheel over a scrollbar scroll exactly once.

        Newer Tk versions scroll by themselves when the wheel turns over a scrollbar, and the
        app's own handler would scroll as well (twice as far). A binding on the scrollbar
        itself runs first; it scrolls and then returns "break", which stops Tk's own handling
        and the app-wide one for this event.
        """
        def wheel(event):
            """The wheel over this scrollbar: scroll once, then stop the event."""
            self.on_mousewheel(event)
            return "break"

        def touch(event):
            """Touchpad scrolling over this scrollbar: scroll once, then stop the event."""
            self.on_touchpad(event)
            return "break"
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            scrollbar.bind(sequence, wheel)
        try:
            scrollbar.bind("<TouchpadScroll>", touch)
        except tk.TclError:
            pass

    def on_pointer_enter(self, event):
        """The mouse entered a widget: the keyboard focus follows it to that window.

        This matters for Tk versions that send the mouse wheel to the window with the keyboard
        focus: without the focus, a window gets no wheel events at all. Borderless windows
        like the app's can lose Tk's focus (e.g. after switching programs), so it is given
        back here. Never taken from other programs: when Tk sees no focus in the app, it is
        only taken if Windows says the app is the active program (app_is_foreground). Nothing
        happens while the focus is already in that window, so typing is never interrupted.
        """
        try:
            top = event.widget.winfo_toplevel()
            focus = self.focus_get()
            if focus is not None and focus.winfo_toplevel() is top:
                return
            if focus is None:
                if self.app_is_foreground():
                    top.focus_force()            # the app is active, Tk just lost track of it
            else:
                top.focus_set()                  # from one of the app's windows to another
        except (KeyError, tk.TclError, AttributeError):
            pass                             # e.g. a menu: they handle the focus themselves

    def on_any_press(self, event):
        """A mouse button was pressed somewhere in the app: that window gets the keyboard focus.

        A click means the user is working in that window, so taking the focus is always
        right. Tk normally does this itself, but borderless windows do not always get it
        back - and without it, the mouse wheel and the Space/Enter keys do nothing.
        Text boxes take the focus themselves first, so this does nothing there.
        """
        try:
            top = event.widget.winfo_toplevel()
            focus = self.focus_get()
            if focus is None or focus.winfo_toplevel() is not top:
                top.focus_force()
            elif isinstance(focus, tk.Entry) and event.widget is not focus:
                # Clicking away from a text box (e.g. the search box) leaves it, so Space
                # and Enter work as shortcuts again instead of typing into the box.
                top.focus_set()
        except (KeyError, tk.TclError, AttributeError):
            pass

    @staticmethod
    def app_is_foreground():
        """Windows: True when the active window belongs to this program (this process).

        GetForegroundWindow gives the window the user works in; GetWindowThreadProcessId
        tells which process (program) it belongs to. None where it cannot be checked.
        """
        try:
            from ctypes import WinDLL, byref, c_ulong, c_void_p
            u = WinDLL("user32")
            u.GetForegroundWindow.restype = c_void_p
            u.GetWindowThreadProcessId.argtypes = [c_void_p, c_void_p]
            pid = c_ulong(0)
            u.GetWindowThreadProcessId(u.GetForegroundWindow(), byref(pid))
            return pid.value == os.getpid()
        except Exception:
            return None

    def wheel_units(self, event):
        """Scroll units for a wheel event. Touchpads and smooth-scrolling mice send many small
        steps (a notch is 120); they are added up so that they scroll too.

        Windows reports the wheel in event.delta: +120 per notch away from you (scroll up),
        -120 towards you. Dividing by 40 makes one notch 3 units; the minus sign turns "away
        from you" into scrolling up (negative units). Small touchpad steps (e.g. 30) are
        collected in self.wheel_rest until they add up to whole units, so nothing is lost
        (int() rounds towards zero, and the rest is kept for the next event). Linux reports
        the wheel as mouse buttons 4 (up) and 5 (down) instead, with no delta.
        """
        delta = event.delta
        if not delta and getattr(event, "num", None) in (4, 5):
            delta = 120 if event.num == 4 else -120
        return self.add_wheel_steps(-delta / 40.0)

    def add_wheel_steps(self, steps):
        """Adds scroll steps (may be fractions) and returns the whole units to scroll now."""
        self.wheel_rest = getattr(self, "wheel_rest", 0.0) + steps
        units = int(self.wheel_rest)
        self.wheel_rest -= units
        return units

    def on_mousewheel(self, event):
        """Mouse wheel anywhere in the app: scrolls what is under the mouse (see scroll_target)."""
        units = self.wheel_units(event)
        if units:
            self.scroll_under_mouse(units, event)

    def on_touchpad(self, event):
        """Touchpad scrolling (newer Tk versions send it as <TouchpadScroll>).

        The event packs the horizontal and vertical movement into one number; Tk's own
        tk::PreciseScrollDeltas unpacks it. Only the vertical part is used. Ten steps of
        movement make one scroll unit, so a normal swipe scrolls a comfortable distance.
        """
        try:
            dx, dy = (float(v) for v in
                      self.tk.splitlist(self.tk.call("tk::PreciseScrollDeltas", event.delta)))
        except (tk.TclError, ValueError):
            return
        units = self.add_wheel_steps(-dy / 10.0)
        if units:
            self.scroll_under_mouse(units, event)

    def scroll_under_mouse(self, units, event):
        """Scrolls the area found by scroll_target by `units` (negative = up)."""
        canvas = self.scroll_target(event)
        if canvas is not None:
            canvas.yview_scroll(units, "units")

    def scroll_target(self, event):
        """Which scrollable area a wheel event is for, or None when nothing should scroll.

        1. The window under the mouse is looked up from the screen position (winfo_containing)
           - not from the widget that got the event, which can be a different one.
        2. If that is one of the scrollable windows (every window that called register_scroll:
           Settings, Excluded, Statistics, Unmatched Characters, the list editor) or an open
           drop-down menu (DropDown in widgets.py),
           its list scrolls.
        3. While one of those windows is open, the main window cannot be used (they are
           modal), so the wheel scrolls that window wherever the mouse is.
        4. Otherwise the character grid scrolls (from anywhere over the main window).
        An area only scrolls when its content is taller than its view: yview() == (0.0, 1.0)
        means everything is already visible.
        """
        try:
            under = self.winfo_containing(event.x_root, event.y_root)
            top = under.winfo_toplevel() if under is not None else None
        except (KeyError, tk.TclError, AttributeError):
            top = None
        windows = []                               # open scrollable windows, newest first
        for canvas in reversed(self.scroll_areas):
            try:
                if canvas.winfo_exists():
                    windows.append((canvas.winfo_toplevel(), canvas))
            except tk.TclError:
                pass
        # Forget the areas of windows that were closed meanwhile.
        self.scroll_areas = [c for _w, c in reversed(windows)]

        def scrollable(canvas):
            """True when the canvas has more content than it shows."""
            try:
                return canvas.yview() != (0.0, 1.0)
            except tk.TclError:
                return False
        for win, canvas in windows:
            if top is win:
                return canvas if scrollable(canvas) else None
        if windows:
            canvas = windows[0][1]
            return canvas if scrollable(canvas) else None
        if self.grid_height > self.grid_canvas.winfo_height():
            return self.grid_canvas
        return None

    def register_scroll(self, canvas):
        """Every window with its own scrolling list MUST call this with that list's canvas.

        Only registered canvases get the mouse wheel and touchpad (see scroll_target):
        Windows often hands wheel events to another widget than the one under the mouse, so
        the app routes them itself, and an unregistered window would not scroll except by
        dragging its scrollbar. (That happened once to the Statistics window; the "scrolling"
        tests now check every scrolling window.) Also give the window's scrollbar
        wheel_scrollbar(sb). Closed windows are forgotten automatically.
        """
        if canvas not in self.scroll_areas:
            self.scroll_areas.append(canvas)

    def alt_button_hit(self, idx, event):
        """True when the click is on the little styles button of that card.

        The button is drawn by draw_grid, centred 16 px from the card's top-right corner and
        26 px wide. A click counts when it is within 14 px of that centre (a circle, checked
        with Pythagoras: dx^2 + dy^2 <= r^2), slightly more generous than the button itself.
        """
        name = self.grid_names[idx]
        if not self.alternates.get(name):
            return False                         # this character has no alternate styles
        x0, y0 = self.cell_xy(idx)
        cardw, _ = self.card_size()
        dx = self.grid_canvas.canvasx(event.x) - (x0 + cardw - px(16))
        dy = self.grid_canvas.canvasy(event.y) - (y0 + px(16))
        return dx * dx + dy * dy <= px(14) ** 2

    def on_grid_click(self, event):
        """Left click on the grid: show this character in the main portrait without rolling.

        A click on a card's styles button opens the style menu instead. The choice becomes
        the current character of the active list and is saved. Ignored while rolling and
        while the gamemode does not allow it (can_select).
        """
        if self.rolling:
            return
        idx = self.cell_at(event.x, event.y)
        if idx is None:
            return
        name = self.grid_names[idx]
        if self.alt_button_hit(idx, event):
            # x_root/y_root: the mouse position on the screen, where the menu should open
            self.open_style_menu(name, event.x_root, event.y_root)
            return
        if name == self.current:
            return
        if not self.mode.can_select(name):       # e.g. the padlock of Matchpoint Roulette
            self.mode.select_refused()
            return
        self.current = self.shown = name
        self.save_state()
        self.refresh_all(redraw_grid=False)      # the cards themselves did not change
        self.set_highlight(name)
        self.sound.play("select")
        self.animate("select", quick=True)

    def on_grid_double_click(self, event):
        """Double click on a card: Won! for it, or take the win back (toggle_completed).

        tkinter first sends the normal click for the first press (so on_grid_click has
        already selected the card), then this event for the second press. Double clicks on
        the styles button are ignored, so opening the style menu twice does not also mark
        the character.
        """
        if self.rolling:
            return
        idx = self.cell_at(event.x, event.y)
        if idx is None or self.alt_button_hit(idx, event):
            return
        self.mode.on_double_click(self.grid_names[idx])

    def on_grid_right_click(self, event):
        """Right click on a card: a menu with completed, exclude, style and list options.

        The "Add to List" submenu shows a tick in front of every custom list that already
        contains the character; choosing one adds or removes it (toggle_list_member in
        lists.py). Ignored while rolling.
        """
        if self.rolling:
            return
        idx = self.cell_at(event.x, event.y)
        if idx is None:
            return
        name = self.grid_names[idx]
        menu = self.make_menu()                  # a styled tk.Menu (dialogs.py)
        self.mode.add_card_entries(menu, name)   # e.g. Won!
        menu.add_command(label="Exclude Character (This List)",
                         command=lambda: self.archive_character(name))
        if self.alternates.get(name):
            menu.add_command(label="Switch Style\u2026",
                             command=lambda: self.open_style_menu(name, event.x_root, event.y_root))
        menu.add_separator()
        sub = self.make_menu(menu)                  # tick = the character is on that list
        # Custom lists only: the built-in "all characters" list has files = None (it simply
        # contains everything), so a character cannot be added to or removed from it.
        customs = [lid for lid in self.lists_in_order() if self.lists[lid]["files"] is not None]
        for lid in customs:
            member = name in self.lists[lid]["files"]
            # Spaces instead of a tick keep all list names lined up
            # `l=lid` stores the current lid in the lambda. Without it, every menu entry would
            # use the value lid has after the loop ended (the last list).
            sub.add_command(label=("\u2713   " if member else "       ") + self.lists[lid]["name"],
                            command=lambda l=lid: self.toggle_list_member(l, name))
        if customs:
            sub.add_separator()
        sub.add_command(label="       New List with This Character\u2026",
                        command=lambda: self.add_list_dialog(with_char=name))
        menu.add_cascade(label="Add to List", menu=sub)
        if self.cur_list["files"] is not None:   # only a custom list can lose a character
            menu.add_command(label="Remove from This List",
                             command=lambda: self.remove_from_list(self.active_list, name))
        self.popup_menu(menu, event.x_root, event.y_root)
