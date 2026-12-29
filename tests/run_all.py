"""Runs all Fog Roulette tests and shows a summary.

Every test class runs in its own Python process, so they cannot influence each other, and several
of them run at the same time. Tests that need the keyboard focus or the mouse grab of Windows run
one after the other at the end, because only one window can have them. A test that fails while
others are running gets a second try alone; only that one counts, so a busy PC is no failure.

Nothing touches your real progress: everything happens in temporary folders that are removed
again. The full output of the last run is written to tests\\last_run.txt.

    run_tests.bat                 all tests
    run_tests.bat saving lists    only the files with these words in their name
    run_tests.bat --one           one after the other, as before (slow, but the calmest)
"""
import ast
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# Words in the code of a test class that say: it needs the focus, the grab or real key presses.
ALONE = ("focus_force", "focus_get", "grab_current", "<Escape>", "<Return>", "event_generate")
TIMEOUT = 900            # seconds for one class
# On Linux every class gets a virtual screen of its own when xvfb-run is there: two Tk programs
# that ask for the focus on one X screen can crash. Then nothing has to run alone.
OWN_SCREEN = [] if os.name == "nt" or not shutil.which("xvfb-run") else [
    "xvfb-run", "-a", "-s", "-screen 0 1920x1200x24"]


def test_classes(path):
    """The test classes of a file: [(name, number of tests, does it have to run alone?)]."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    found = []
    for node in ast.parse(text).body:
        if isinstance(node, ast.ClassDef):
            count = sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test_") for n in node.body)
            if count:
                code = ast.get_source_segment(text, node)
                # A helper function of the file outside the class counts as well (test_scrolling.py)
                rest = "\n".join(ast.get_source_segment(text, n) for n in ast.parse(text).body
                                 if isinstance(n, ast.FunctionDef))
                found.append((node.name, count, any(w in code or w in rest for w in ALONE)))
    return found


def run_class(path, cls, number, run):
    """Runs one test class. Returns (output, exit code, seconds). number makes the name of its
    temporary folders its own, so leftovers of a crash can be removed."""
    start, prefix = time.time(), f"{run}{number}_"
    try:
        p = subprocess.run([*OWN_SCREEN, sys.executable, path, cls], capture_output=True, text=True, timeout=TIMEOUT,
                           cwd=HERE, env=dict(os.environ, FOGROULETTE_TEST_RUN=prefix))
        out, code = (p.stdout or "") + (p.stderr or ""), p.returncode
    except subprocess.TimeoutExpired as err:
        out, code = f"{err}\n(stopped after {TIMEOUT // 60} minutes)", -1
    # helpers.py removes its folder itself; this only catches one left by a crash.
    for leftover in glob.glob(os.path.join(tempfile.gettempdir(), prefix + "*")):
        shutil.rmtree(leftover, ignore_errors=True)
    return out, code, time.time() - start


def main():
    """Runs the tests and writes the summary; the exit code is 0 when everything passed."""
    words = [a for a in sys.argv[1:] if not a.startswith("--")]
    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    if words:
        files = [f for f in files if any(a in os.path.basename(f) for a in words)]
    jobs = [(path, cls, count, alone) for path in files for cls, count, alone in test_classes(path)]
    # Half of the processor's threads (3 to 8): the tests mostly wait, but the app uses several itself.
    workers = 1 if "--one" in sys.argv else max(3, min(8, (os.cpu_count() or 2) // 2))
    together = [j for j in jobs if OWN_SCREEN or not j[3]] if workers > 1 else []
    alone = [j for j in jobs if j not in together]
    together.sort(key=lambda j: -j[2])                       # the longest first: no long wait at the end
    run, start, results, again = f"fogroulette_test_{os.getpid()}_", time.time(), {}, []
    print(f"Fog Roulette Tests ({sum(j[2] for j in jobs)} tests in {len(files)} files, "
          + (f"{workers} at a time)\n" if workers > 1 else "one at a time)\n"))

    def note(job, result, second=""):
        """Keeps a result and prints its line."""
        results[job[:2]] = result
        name = f"{os.path.basename(job[0])[5:-3]} / {job[1]}"
        print(f"  {'PASS' if result[1] == 0 else 'FAIL'}  {name:<30} {job[2]:>2} tests  {result[2]:6.1f} s{second}",
              flush=True)

    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        waiting = {pool.submit(run_class, j[0], j[1], i, run): j for i, j in enumerate(together)}
        for done in concurrent.futures.as_completed(waiting):
            job, result = waiting[done], done.result()
            if result[1] == 0:
                note(job, result)
            else:
                again.append((job, result))
    for i, job in enumerate(alone, len(together)):
        note(job, run_class(job[0], job[1], i, run))
    for i, (job, first) in enumerate(again, len(jobs)):
        out, code, seconds = run_class(job[0], job[1], i, run)
        # The first try stays in the log: it says what a busy PC (or a real mistake) did to it.
        out = f"{first[0]}\n--- the second try, alone (only this one counts) ---\n{out}"
        note(job, (out, code, seconds), "  (second try, alone)")

    failed, log, total = [], [], 0
    for path in files:                                       # in the order of the files
        name = os.path.basename(path)[5:-3]
        for cls, _count, _alone in test_classes(path):
            out, code, _seconds = results[path, cls]
            ran = re.findall(r"Ran (\d+) tests?", out)
            total += int(ran[-1]) if ran else 0
            log.append(f"===== {name} / {cls} (exit {code}) =====\n{out}")
            if code:
                failed.append(f"{name} / {cls}")
                print(f"\n{name} / {cls}:")
                for line in [x for x in out.splitlines() if x.strip()][-12:]:
                    print("        " + line)
    end = (f"{total} tests in {time.time() - start:.0f} s: "
           + ("everything passed." if not failed else f"FAILED in {', '.join(failed)}."))
    if again:
        names = ", ".join(f"{os.path.basename(j[0])[5:-3]} / {j[1]}" for j, _first in again)
        end += f"\nA second try was needed for: {names}."
    with open(os.path.join(HERE, "last_run.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + f"\n{end}\n")
    print("\n" + end)
    if failed:
        print("The details are in tests\\last_run.txt")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
