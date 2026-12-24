"""Runs all Fog Roulette tests and shows a summary.

Each test file runs in its own Python process, so they cannot influence each other. Nothing
touches your real progress: everything happens in temporary folders that are removed again.
The full output of the last run is written to tests\\last_run.txt.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    if len(sys.argv) > 1:                                    # e.g. run_all.py saving lists
        files = [f for f in files if any(a in os.path.basename(f) for a in sys.argv[1:])]
    log, failed, total = [], [], 0
    start = time.time()
    # Every temporary folder of this run starts with this name (helpers.py reads it), so
    # leftovers can be cleaned up without touching another test run going on at the same time.
    run = f"fogroulette_test_{os.getpid()}_"
    env = dict(os.environ, FOGROULETTE_TEST_RUN=run)
    print(f"Fog Roulette Tests ({len(files)} files)\n")
    for path in files:
        name = os.path.basename(path)[5:-3]
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable, path], capture_output=True, text=True,
                               timeout=900, cwd=HERE, env=env)
            out, code = (p.stdout or "") + (p.stderr or ""), p.returncode
        except subprocess.TimeoutExpired as err:
            out, code = f"{err}\n(stopped after 15 minutes)", -1
        # helpers.py removes its folder itself; this only catches one left by a crash.
        for leftover in glob.glob(os.path.join(tempfile.gettempdir(), run + "*")):
            shutil.rmtree(leftover, ignore_errors=True)
        ran = re.search(r"Ran (\d+) tests?", out)
        count = int(ran.group(1)) if ran else 0
        total += count
        ok = code == 0
        print(f"  {'PASS' if ok else 'FAIL'}  {name:<12} {count:>2} tests  {time.time() - t0:5.1f} s")
        if not ok:
            failed.append(name)
            lines = [l for l in out.splitlines() if l.strip()]
            for line in lines[-12:]:
                print("        " + line)
        log.append(f"===== {name} (exit {code}) =====\n{out}")
    with open(os.path.join(HERE, "last_run.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log))
    print(f"\n{total} tests in {time.time() - start:.0f} s: "
          + ("everything passed." if not failed else f"FAILED in {', '.join(failed)}."))
    if failed:
        print("The details are in tests\\last_run.txt")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
