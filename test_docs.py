"""The descriptions in the code: they must not get lost when the code changes.

This test reads the source files (it does not start the app) and checks that
- every file starts with an overview,
- every class, function and method - also the small helpers inside functions - has a
  description (a docstring: the text in triple quotes right below the `def` or `class` line),
- the code map at the top of fog_roulette.py names every file of the fogroulette folder, and
  names no file that does not exist (any more).

It cannot check whether a description is still accurate - only that it is there. When it fails,
the message says which file and line need a description.
"""
import ast
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "fogroulette")
FILES = [os.path.join(ROOT, "fog_roulette.py")] + sorted(glob.glob(os.path.join(PACKAGE, "*.py")))


def parse(path):
    with open(path, "r", encoding="utf-8") as f:
        return ast.parse(f.read(), path)


def short(path):
    return os.path.relpath(path, ROOT)


class Descriptions(unittest.TestCase):
    def test_every_file_starts_with_an_overview(self):
        missing = []
        for path in FILES:
            doc = ast.get_docstring(parse(path)) or ""
            if len([line for line in doc.splitlines() if line.strip()]) < 3:
                missing.append(short(path))
        self.assertEqual(missing, [], "these files need an overview at the top (a docstring of "
                                      "a few lines saying what the file is for)")

    def test_every_class_and_function_is_described(self):
        missing = []
        for path in FILES:
            for node in ast.walk(parse(path)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    doc = (ast.get_docstring(node) or "").strip()
                    if len(doc) < 10:
                        missing.append(f"{short(path)}, line {node.lineno}: {node.name}")
        self.assertEqual(missing, [], "these need a description (a docstring right below the "
                                      "def/class line saying what it does and when it is used)")

    def test_the_code_map_lists_every_file(self):
        guide = ast.get_docstring(parse(os.path.join(ROOT, "fog_roulette.py"))) or ""
        names = {os.path.basename(p) for p in glob.glob(os.path.join(PACKAGE, "*.py"))}
        names.discard("__init__.py")
        not_in_map = sorted(n for n in names if not re.search(rf"\b{re.escape(n)}\b", guide))
        self.assertEqual(not_in_map, [], "add these files to the MAP OF THE CODE at the top of "
                                         "fog_roulette.py")
        mentioned = set(re.findall(r"\b([a-z_]+\.py)\b", guide))
        gone = sorted(n for n in mentioned
                      if not os.path.exists(os.path.join(PACKAGE, n))
                      and not os.path.exists(os.path.join(ROOT, n)))
        self.assertEqual(gone, [], "the guide in fog_roulette.py names files that do not exist")


if __name__ == "__main__":
    unittest.main(verbosity=2)
