"""The app font (Roboto Bold by default, changeable), restarting, and the one-copy lock."""
import os
import subprocess
import sys
import tkinter.font as tkfont
import unittest

import helpers as h

theme = h.cp.theme


class Fonts(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo"])

    def tearDown(self):
        if getattr(self, "app", None) is not None:
            h.close(self.app)

    def test_bundled_roboto_files_are_there(self):
        names = os.listdir(theme.FONTS_DIR)
        for f in ("Roboto-Regular.ttf", "Roboto-Bold.ttf", "LICENSE-Roboto.txt"):
            self.assertIn(f, names)

    def test_default_is_roboto_bold(self):
        h.write_state(folders=[self.pics])
        self.app = h.start()
        self.assertEqual(theme.font(12), ("Roboto", -theme.px(12), "bold"))
        f = tkfont.Font(font=self.app.headline_label.cget("font"))
        self.assertEqual(f.actual("weight"), "bold")
        self.app.save_state()
        self.assertEqual(h.read_state()["font_family"], "Roboto")
        self.assertTrue(h.read_state()["font_bold"])

    def test_saved_font_is_used_at_start(self):
        h.write_state(folders=[self.pics], font_family="Arial", font_bold=False)
        self.app = h.start()
        self.assertEqual(theme.font(12), ("Arial", -theme.px(12), "normal"))
        self.assertEqual(theme.font(12, True)[2], "bold", "titles stay bold")

    def test_changing_the_font_needs_a_restart(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start()
        app.settings_tab = "appearance"
        app.open_settings()
        h.pump(app, 5)
        self.assertIn("Roboto", app.font_buttons)
        self.assertEqual(app.font_note.cget("text"), "", "nothing to restart yet")
        app.set_font_bold(False)
        self.assertEqual(theme.FONT_BOLD, True, "this run keeps its font")
        self.assertIn("Restart", app.font_note.cget("text"))
        self.assertTrue(app.font_restart.winfo_manager(), "Restart now button shown")
        self.assertEqual(app.font_bold_toggle.text, "Off")
        self.assertFalse(h.read_state()["font_bold"])
        app.set_font_bold(True)                       # back to what this run uses
        self.assertEqual(app.font_note.cget("text"), "")
        self.assertFalse(app.font_restart.winfo_manager(), "button hidden again")

    def test_restart_now_saves_releases_the_lock_and_starts_a_new_copy(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start()
        lock = h.cp.SingleInstance(os.path.join(h.TMP, "lock1"))
        self.assertTrue(lock.acquire())
        app.instance = lock
        started = []
        app.spawn_process = lambda cmd, env: started.append((cmd, env))
        app.set_font_family("Arial")
        app.restart_app()
        self.app = None                                  # restart_app closed the window
        self.assertEqual(len(started), 1)
        cmd, env = started[0]
        self.assertTrue(cmd[-1].endswith("fog_roulette.py"), cmd)
        self.assertEqual(env.get("PYINSTALLER_RESET_ENVIRONMENT"), "1")
        self.assertFalse(lock.held, "the new copy must be able to take the lock")
        self.assertEqual(h.read_state()["font_family"], "Arial")


class OneCopy(unittest.TestCase):
    """instance.py: the second start finds the lock taken and asks the first to show itself."""

    CHILD = ("import sys; sys.path.insert(0, sys.argv[1]);"
             "from fogroulette.instance import SingleInstance as S;"
             "s = S(sys.argv[2]); ok = s.acquire();"
             "print('first' if ok else ('signalled' if s.signal_other() else 'failed'))")

    def run_second_copy(self, folder):
        out = subprocess.run([sys.executable, "-c", self.CHILD, h.ROOT, folder],
                             capture_output=True, text=True, timeout=60)
        return out.stdout.strip()

    def test_second_start_is_refused_and_signals(self):
        folder = os.path.join(h.TMP, "lock2")
        first = h.cp.SingleInstance(folder)
        self.assertTrue(first.acquire())
        self.assertFalse(first.check_signal(), "no request yet")
        self.assertEqual(self.run_second_copy(folder), "signalled")
        self.assertTrue(first.check_signal(), "the request arrived")
        self.assertFalse(first.check_signal(), "and is answered only once")
        first.release()
        self.assertEqual(self.run_second_copy(folder), "first", "free again after release")

    def test_running_window_comes_to_the_front_on_request(self):
        folder = os.path.join(h.TMP, "lock3")
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", ["Alpha"])])
        app = h.start()
        try:
            lock = h.cp.SingleInstance(folder)
            self.assertTrue(lock.acquire())
            app.instance = lock
            shown = []
            app.bring_to_front = lambda: shown.append(1)
            app.watch_instance()
            self.assertEqual(self.run_second_copy(folder), "signalled")
            h.wait_until(app, lambda: shown, timeout=5)
            self.assertEqual(shown, [1])
            lock.release()
        finally:
            h.close(app)


if __name__ == "__main__":
    unittest.main()
