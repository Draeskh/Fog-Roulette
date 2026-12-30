"""Fog Roulette - Moving the rows of a list by hand, with the mouse.

WHAT THIS FILE IS FOR
RowDrag makes the rows of a box movable: press a row, pull it up or down, let go. The Lists card in
Settings uses it (refresh_lists_card in lists.py). It knows nothing about lists: a row is a frame
with a key, and at the end RowDrag hands over the keys in their new order.

HOW IT WORKS
- The rows are put at their positions with place, one below the other (set_rows). So moving a row
  is only another y. They are never hidden, packed again or rebuilt for it, because Windows shows
  that as a flash of the whole list.
- A press alone does nothing yet. Only when the mouse has moved START pixels it is a drag; let go
  before that, it was a click (on_click).
- While dragging, tick runs every 16 ms (about 60 times a second): the row follows the mouse, the
  others slide to make room, and near the edge of the page the page scrolls.
- glide lets every row slide from where it is to its place in the order: after a drag, and when
  the order changes in another way (reorder).

All rows have to be equally high.
"""
import time
import tkinter as tk

from .theme import ACCENT2, px

START = 5                # how far (screen pixels, scaled) the mouse moves before a press is a drag
GLIDE = 0.22             # seconds the rows take to their new places


class RowDrag:
    """Movable rows in one box. After the rows were (re)built: bind for each, then set_rows."""

    def __init__(self, box, canvas, on_click, on_move):
        """box: the frame with the rows. canvas: the scrolling page it is on.

        on_click(key): a row was clicked, not moved. on_move(keys): a row was let go; keys is the
        order now. It must not rebuild the rows.
        """
        self.box, self.canvas, self.on_click, self.on_move = box, canvas, on_click, on_move
        self.rows = {}                       # key -> the row's frame, in the order shown
        self.places = {}                     # key -> its y in the box now
        self.key = None                      # the row that was pressed
        self.border = None                   # the colour of its border before the drag
        self.dragging = False
        self.press_y = self.mouse_y = self.grip = 0      # on the screen; grip: mouse to row top
        self.top = self.pitch = 0            # y of the first row, and from one row to the next
        self.job, self.ticks = None, 0

    def set_rows(self, rows):
        """Shows newly built rows ({key: frame}, in order) and gives the box the height for them.
        A movement that was going on ends."""
        self.stop()
        self.key, self.dragging, self.rows, self.places = None, False, dict(rows), {}
        self.box.update_idletasks()          # now the rows know their height
        self.top = px(3)
        self.pitch = max([f.winfo_reqheight() for f in self.rows.values()], default=0) + 2 * px(3)
        self.box.configure(height=len(self.rows) * self.pitch)
        for i, (key, f) in enumerate(self.rows.items()):
            self.places[key] = self.top + i * self.pitch
            f.place(x=0, y=self.places[key], relwidth=1)

    def bind(self, key, *widgets):
        """Lets the mouse take hold of the row at these widgets (the frame and what is in it)."""
        for w in widgets:
            w.bind("<Button-1>", lambda e: self.press(key, e.y_root))
            w.bind("<B1-Motion>", lambda e: self.motion(e.y_root))
            w.bind("<ButtonRelease-1>", lambda e: self.release())

    # ---------- The mouse ----------
    def press(self, key, y):
        """The mouse button went down on a row. y: on the screen."""
        self.stop()                          # still gliding from the last time: hold it where it is
        self.key, self.press_y, self.mouse_y = key, y, y
        self.grip = y - self.box.winfo_rooty() - self.places[key]

    def motion(self, y):
        """The mouse moved with the button held down."""
        self.mouse_y = y
        if self.key is None or self.dragging or abs(y - self.press_y) < px(START) or len(self.rows) < 2:
            return
        self.dragging = True
        row = self.rows[self.key]
        tk.Misc.lift(row)                    # above the others, with a bright border
        self.border = row.cget("highlightbackground")
        row.configure(highlightbackground=ACCENT2)
        self.tick()

    def release(self):
        """The mouse button was let go: the end of a drag, or a click."""
        key, dragging = self.key, self.dragging
        self.key, self.dragging = None, False
        if not dragging:
            if key is not None:
                self.on_click(key)
                self.glide()                 # what press stopped goes on
            return
        self.stop()
        self.follow_mouse(key)               # the last movement counts as well
        self.rows[key].configure(highlightbackground=self.border)
        self.on_move(list(self.rows))
        self.glide()                         # the rest of the way

    # ---------- Moving the rows ----------
    def stop(self):
        """Stops the movement; the rows stay where they are."""
        if self.job is not None:
            self.box.after_cancel(self.job)
        self.job = None

    def reorder(self, keys):
        """Shows the same rows in another order: they slide to their new places."""
        self.rows = {k: self.rows[k] for k in keys}
        if not self.dragging:                # (a drag brings them there anyway)
            self.glide()

    def move_to(self, key, y):
        """Puts a row at y."""
        self.places[key] = y
        self.rows[key].place_configure(y=round(y))

    def follow_mouse(self, key):
        """The dragged row goes to the mouse, and to the position in the order it lies over."""
        last = self.top + (len(self.rows) - 1) * self.pitch
        y = self.mouse_y - self.box.winfo_rooty() - self.grip
        self.move_to(key, min(max(y, self.top), last))
        keys = [k for k in self.rows if k != key]
        keys.insert(round((self.places[key] - self.top) / self.pitch), key)
        self.rows = {k: self.rows[k] for k in keys}

    def tick(self):
        """One step of a drag, every 16 ms until the mouse button is let go."""
        self.ticks += 1
        try:
            if self.ticks % 3 == 0:
                self.scroll_page()
            self.follow_mouse(self.key)
            for i, key in enumerate(self.rows):
                if key != self.key:          # a good part of the way each time: fast, then gentle
                    goal = self.top + i * self.pitch
                    self.move_to(key, self.places[key] + (goal - self.places[key]) * .3)
            self.job = self.box.after(16, self.tick)
        except tk.TclError:                  # the window was closed
            self.job = None

    def scroll_page(self):
        """Scrolls the page while the mouse is near its upper or lower edge (or beyond)."""
        if self.canvas.yview() == (0.0, 1.0):
            return                           # everything is visible
        top = self.canvas.winfo_rooty()
        if self.mouse_y < top + px(30):
            self.canvas.yview_scroll(-1, "units")
        elif self.mouse_y > top + self.canvas.winfo_height() - px(30):
            self.canvas.yview_scroll(1, "units")

    def glide(self):
        """Lets every row slide from where it is to its place in the order."""
        self.stop()
        start, goals = time.monotonic(), {k: self.top + i * self.pitch for i, k in enumerate(self.rows)}
        moves = [(k, self.places[k], goal) for k, goal in goals.items() if self.places[k] != goal]

        def step():
            """One picture of it."""
            t = min(1.0, (time.monotonic() - start) / GLIDE)
            self.job = None
            try:
                for key, a, b in moves:
                    # It slows down at the end, where it is exactly the goal.
                    self.move_to(key, b if t == 1 else a + (b - a) * (1 - (1 - t) ** 3))
                if t < 1 and moves:
                    self.job = self.box.after(16, step)
            except tk.TclError:              # the window was closed
                pass
        step()
