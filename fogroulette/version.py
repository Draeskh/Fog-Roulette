"""Fog Roulette - The version number of the app, and nothing else.

This is the only place where the version is written. Everything that shows or needs it reads
it from here: the main window and Settings > About (app.py, settings.py) and build_exe.bat
(the name of the zip to share). It is a Python file, not a text file, so it is always part
of the built program and can't get lost.

It is raised with every change: the last number by 1 for each delivered change (0.0.1,
0.0.2, ...); the owner says when a higher number goes up (the numbers after it go to 0):
a "major" bump raises the middle number (0.0.22 -> 0.1.0); the first number only changes
when the owner names it specifically.
"""
VERSION = "0.1.15"
