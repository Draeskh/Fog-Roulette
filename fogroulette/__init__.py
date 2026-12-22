"""Fog Roulette - the app's code, split into modules. Start it with fog_roulette.py.

This file runs first, as soon as anything does `import fogroulette` (fog_roulette.py does
that). Python runs a package's __init__.py before any of its other modules.

Its only job is a friendly start-up check: the app cannot draw its pictures without the
Pillow library (imported as PIL). If Pillow is not installed, the user would normally only see
a crash with a long error text in a console window - and the packed .exe has no console at
all, so nothing would appear. Instead, this file shows a normal Windows message box that says
how to install Pillow, and then stops the program.

Ideas used here:
- tkinter is Python's built-in window toolkit. Every tkinter window needs one main "root"
  window (tk.Tk()). A message box also needs one, so a root is created and hidden at once.
- SystemExit(1) ends the program; the 1 tells Windows that it ended with a problem.
"""
import tkinter as tk

try:
    import PIL.Image  # noqa: F401  (only checks that Pillow is there)
except ImportError:
    from tkinter import messagebox
    # A message box needs a root window to belong to. withdraw() hides that empty root
    # window, so only the message box itself is seen.
    _root = tk.Tk()
    _root.withdraw()
    messagebox.showerror(
        "Pillow Missing",
        "This app needs the Pillow library to show images.\n\n"
        "Open a terminal and run:\n    pip install pillow")
    # Stop here: every other module imports Pillow and would fail anyway.
    raise SystemExit(1)
