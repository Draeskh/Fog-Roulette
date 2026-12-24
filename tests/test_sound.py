"""Sound effects (every sound is made correctly, groups, files; nothing is heard), and the
resources and sounds folders: built-in zips and default sounds, disabling locations."""
import os
import shutil
import time
import unittest

import helpers  # noqa: F401  (sets up the temporary folders first)
from helpers import cp


class Sounds(unittest.TestCase):
    def test_every_sound(self):
        fx = cp.SoundFx()
        first_samples = set()
        for kind in cp.SoundFx.SPECS:
            left, right, peak, loud = fx._base(kind, 0)
            seconds = len(left) / cp.SR
            self.assertTrue(0.03 < seconds < 2.5, f"{kind}: {seconds:.2f} s")  # incl. echo
            self.assertGreater(peak, 0.05, f"{kind} is silent")
            self.assertLess(max(abs(v) for v in left[-40:]), 0.01 * peak + 1e-3, f"{kind} ends with a click")
            first_samples.add(tuple(round(v, 4) for v in left[:400]))
        self.assertEqual(len(first_samples), len(cp.SoundFx.SPECS), "two sounds are the same")

    def test_sound_files_and_volume(self):
        fx = cp.SoundFx()
        quiet = fx._path("land", 0, 30)
        self.assertTrue(os.path.isfile(quiet))
        quiet_peak = max(cp.read_wav(quiet)[2])
        loud = fx._path("land", 0, 100)
        self.assertTrue(os.path.isfile(loud))
        self.assertNotEqual(quiet, loud)
        self.assertLess(quiet_peak, max(cp.read_wav(loud)[2]))
        self.assertFalse(os.path.exists(quiet), "only the newest volume step is kept")

    def test_warm_up_prepares_everything(self):
        fx = cp.SoundFx()
        if not fx.available:                     # only Windows plays sounds; nothing to prepare
            fx.warmup()
            self.assertTrue(fx.ready.is_set())
            return
        fx.warmup()
        self.assertTrue(fx.ready.wait(60))
        self.assertGreaterEqual(len(fx.base), len(cp.SoundFx.SPECS))


def play(fx, *args, **kwargs):
    """Plays and waits until the background thread is done (sounds are prepared there)."""
    fx.play(*args, **kwargs)
    fx.wait_idle()


class FakeWinsound:
    """Stands in for winsound (Windows only): remembers which files were played."""
    SND_FILENAME, SND_ASYNC, SND_NODEFAULT = 1, 2, 4

    def __init__(self):
        self.played = []

    def PlaySound(self, path, flags):
        self.played.append(os.path.basename(path))


class Groups(unittest.TestCase):
    """Sound groups, single sounds switched off, previews and the volumes."""

    def setUp(self):
        self.fx = cp.SoundFx()
        self.ws = self.fx.winsound = FakeWinsound()

    def test_every_event_has_a_group_and_a_recipe(self):
        groups = {g for g, _ in cp.SOUND_GROUPS}
        for event, (group, name, kind) in cp.SOUND_EVENTS.items():
            self.assertIn(group, groups, event)
            self.assertIn(kind, cp.SoundFx.SPECS, event)
            self.assertTrue(name)
        used = {k for *_x, k in cp.SOUND_EVENTS.values()}
        self.assertEqual(used, set(cp.SoundFx.SPECS), "every recipe is used by an event")

    def test_switches(self):
        fx = self.fx
        play(fx, "won")
        self.assertEqual(len(self.ws.played), 1)
        fx.muted.add("won")
        play(fx, "won")
        play(fx, "lost")                                   # same group, still on
        self.assertEqual(len(self.ws.played), 2)
        fx.group_on["results"] = False
        play(fx, "lost")
        self.assertEqual(len(self.ws.played), 2, "the whole group is off")
        play(fx, "won", preview=True)                      # the play button in Settings
        self.assertEqual(len(self.ws.played), 3)
        fx.enabled = False
        play(fx, "exclude")
        self.assertEqual(len(self.ws.played), 3)

    def test_group_volume_is_a_share_of_the_main_volume(self):
        fx = self.fx
        fx.volume, fx.group_volume["rolling"] = 80, 50
        self.assertEqual(fx.event_volume("roll_tick"), 40)
        play(fx, "roll_tick", 3)
        self.assertEqual(self.ws.played, ["tick_3_40.wav"])
        fx.group_volume["rolling"] = 0
        play(fx, "roll_result")
        self.assertEqual(len(self.ws.played), 1, "a group at 0 % is silent")
        fx.muted.add("won")
        fx.reset_settings()
        self.assertEqual((fx.group_volume["rolling"], fx.muted), (100, set()))


def write_wav(path, seconds=0.2, width=2, channels=1, rate=22050):
    """A short test tone as a WAV file."""
    import math
    import wave
    n = int(seconds * rate)
    with wave.open(path, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            v = math.sin(2 * math.pi * 440 * i / rate) * 0.5
            if width == 1:
                sample = bytes([int(128 + v * 127)])
            else:
                sample = int(v * (2 ** (8 * width - 1) - 1)).to_bytes(width, "little", signed=True)
            frames += sample * channels
        w.writeframes(bytes(frames))
    return path


class Files(unittest.TestCase):
    """A WAV file of yours instead of a made-up sound."""

    def setUp(self):
        helpers.reset_data()
        self.fx = cp.SoundFx()
        self.ws = self.fx.winsound = FakeWinsound()
        self.dir = os.path.join(helpers.TMP, "my sounds")
        os.makedirs(self.dir, exist_ok=True)

    def test_choose_a_file_and_go_back(self):
        fx = self.fx
        src = write_wav(os.path.join(self.dir, "Ding.wav"))
        self.assertIsNone(fx.set_custom("won", src))
        self.assertEqual(fx.origin("won"), "file")
        self.assertTrue(os.path.isfile(fx.custom_path("won")), "a copy is kept")
        os.remove(src)                                         # the original may go away
        play(fx, "won")
        self.assertTrue(self.ws.played[-1].startswith("file_won_"), self.ws.played)
        fx.clear_custom("won")
        self.assertEqual(fx.origin("won"), "built-in")
        play(fx, "won")
        self.assertTrue(self.ws.played[-1].startswith("complete_"))

    def test_all_sample_widths_and_bad_files(self):
        for width in (1, 2, 3, 4):
            ch, rate, data = cp.read_wav(write_wav(os.path.join(self.dir, f"w{width}.wav"),
                                                    width=width, channels=2))
            self.assertEqual((ch, rate), (2, 22050))
            self.assertGreater(max(data), 10000, f"{width} bytes: the tone is there")
        fake = os.path.join(self.dir, "song.wav")
        with open(fake, "wb") as f:
            f.write(b"ID3 this is really an mp3")
        self.assertIn("WAV", self.fx.set_custom("lost", fake))
        long = write_wav(os.path.join(self.dir, "long.wav"), seconds=21, rate=8000)
        self.assertIn("longer", self.fx.set_custom("lost", long))
        self.assertEqual(self.fx.origin("lost"), "built-in")

    def test_app_sounds_folder_and_volume(self):
        fx = self.fx
        folder = os.environ["CP_SOUNDS_DIR"]
        os.makedirs(folder, exist_ok=True)
        write_wav(os.path.join(folder, "exclude.wav"))
        self.assertEqual(fx.origin("exclude"), "folder")
        fx.volume = 50
        play(fx, "exclude")
        quiet = max(cp.read_wav(os.path.join(fx.dir, self.ws.played[-1]))[2])
        fx.volume = 100
        play(fx, "exclude")
        loud = os.path.join(fx.dir, self.ws.played[-1])
        self.assertLess(quiet, max(cp.read_wav(loud)[2]))
        mine = write_wav(os.path.join(self.dir, "mine.wav"))
        fx.set_custom("exclude", mine)
        self.assertEqual(fx.origin("exclude"), "file", "your own file wins over the folder")

    def test_converting_a_long_file_never_blocks(self):
        fx = self.fx
        long = write_wav(os.path.join(self.dir, "long.wav"), seconds=12, channels=2, rate=44100)
        self.assertIsNone(fx.set_custom("won", long))
        start = time.time()
        fx.play("won")                                    # the file is not converted yet
        self.assertLess(time.time() - start, 0.05, "play() must return at once")
        fx.wait_idle(30)
        self.assertTrue(self.ws.played and self.ws.played[-1].startswith("file_won_"))
        start = time.time()
        fx.play("won")                                    # now it is ready: played directly
        self.assertLess(time.time() - start, 0.05)
        self.assertEqual(len(self.ws.played), 2)

    def test_only_the_newest_waiting_sound_plays(self):
        fx = self.fx
        fx.play("won")
        fx.play("lost")                                   # clicked right after
        fx.wait_idle()
        self.assertEqual(len(self.ws.played), 1)
        self.assertTrue(self.ws.played[0].startswith("lost_"), self.ws.played)

    def test_prepare_makes_everything_ahead(self):
        fx = self.fx
        fx.prepare()
        fx.wait_idle(60)
        fx.play("roll_tick", 7)
        fx.play("all_done")
        self.assertEqual(len(self.ws.played), 2, "ready, so played without waiting")

    def test_a_click_goes_before_files_made_ahead(self):
        fx = self.fx
        fx._start_worker = lambda: None                   # keep the thread away: only the queue
        fx.prepare()                                      # many jobs made ahead of time ...
        fx.play("lost")                                   # ... then a click
        first = fx.jobs.get_nowait()
        self.assertEqual(first[0], 0, "the sound you wait for is made first")
        self.assertEqual(first[3], fx.seq)

    def test_24_bit_keeps_the_top_bytes(self):
        a = cp.read_wav(write_wav(os.path.join(self.dir, "a16.wav"), width=2))[2]
        b = cp.read_wav(write_wav(os.path.join(self.dir, "a24.wav"), width=3))[2]
        self.assertEqual(len(a), len(b))
        self.assertLessEqual(max(abs(x - y) for x, y in zip(a, b)), 2)   # rounding only

    def test_damaged_file_and_low_sample_rate(self):
        path = write_wav(os.path.join(self.dir, "cut.wav"), width=2, channels=2)
        with open(path, "r+b") as f:                      # cut off in the middle of a frame
            f.truncate(os.path.getsize(path) - 3)
        ch, rate, data = cp.read_wav(path)
        self.assertEqual(len(data) % ch, 0, "only whole frames are kept")
        low = write_wav(os.path.join(self.dir, "low.wav"), rate=4000)
        self.assertIn("sample rate", self.fx.set_custom("lost", low))

    def test_a_changed_file_is_read_again_and_old_copies_go(self):
        fx = self.fx
        src = write_wav(os.path.join(self.dir, "Ding.wav"))
        self.assertIsNone(fx.set_custom("won", src))
        play(fx, "won")
        first = os.path.join(fx.dir, self.ws.played[-1])
        stamp = os.stat(fx.custom_path("won")).st_mtime_ns
        write_wav(fx.custom_path("won"), seconds=0.4)     # new content, same change time
        os.utime(fx.custom_path("won"), ns=(stamp, stamp))
        play(fx, "won")
        self.assertNotEqual(self.ws.played[-1], os.path.basename(first), "read again")
        self.assertFalse(os.path.exists(first), "the old copy was deleted")
        fx.volume = 30
        play(fx, "won")
        self.assertEqual(sum(1 for f in os.listdir(fx.dir) if f.startswith("file_won_")), 1,
                         "only one volume step is kept per sound")

    def test_kept_after_restart_and_in_backups(self):
        app = helpers.start()
        try:
            src = write_wav(os.path.join(self.dir, "Win sound.wav"))
            self.assertIsNone(app.sound.set_custom("won", src))
            app.save_state()
            data = app.backup_data()
            self.assertIn("won", data["custom_sounds"])
        finally:
            helpers.close(app)
        app = helpers.start()
        try:
            self.assertEqual(app.sound.custom, {"won": "Win sound.wav"})
            os.remove(app.sound.custom_path("won"))         # e.g. another PC
            app.apply_backup(data)
            self.assertTrue(os.path.isfile(app.sound.custom_path("won")), "restored")
            self.assertEqual(app.sound.custom, {"won": "Win sound.wav"})
        finally:
            helpers.close(app)


class SoundSettings(unittest.TestCase):
    """The Sound tab saves its choices and they come back after a restart."""

    def test_saved_and_loaded(self):
        helpers.reset_data()
        helpers.write_state()
        app = helpers.start()
        app.settings_tab = "sound"
        app.open_settings()
        helpers.pump(app, 5)
        self.assertEqual(set(app.sound_group_widgets), {g for g, _ in cp.SOUND_GROUPS})
        app.set_sound_group("actions", False)
        app.toggle_sound_event("roll_tick")
        app.on_group_volume("results", 35)
        app.on_group_volume_release("results")
        # "File..." -> a WAV file: the row says where the sound now comes from.
        import sys
        src = write_wav(os.path.join(helpers.TMP, "pick.wav"))
        sys.modules["fogroulette.settings"].filedialog.askopenfilename = lambda **k: src
        app.choose_sound_file("lost")
        origin = app.sound_group_widgets["results"]["events"]["lost"][1]
        self.assertEqual(origin.cget("text"), "Your file: pick.wav")
        app.ask.titles.clear()
        bad = os.path.join(helpers.TMP, "bad.wav")
        with open(bad, "wb") as f:
            f.write(b"nope")
        sys.modules["fogroulette.settings"].filedialog.askopenfilename = lambda **k: bad
        app.choose_sound_file("won")
        self.assertEqual(app.ask.titles, ["Sound File Not Used"])
        app.clear_sound_file("lost")
        self.assertEqual(origin.cget("text"), "")
        app.settings_win.destroy()
        helpers.pump(app, 3)
        helpers.close(app)
        app = helpers.start()
        try:
            self.assertFalse(app.sound.group_on["actions"])
            self.assertEqual(app.sound.muted, {"roll_tick"})
            self.assertEqual(app.sound.group_volume["results"], 35)
        finally:
            helpers.close(app)


def h_state():
    """The saved state.json."""
    return helpers.read_state()


class Folders(unittest.TestCase):
    """Built-in zips and default sounds are read from the program folder (_internal);
    your own folders in AppData come first; any location can be disabled."""

    def setUp(self):
        helpers.reset_data()
        for d in (cp.config.sounds_dir(), cp.config.resources_dir()):
            if os.path.isdir(d):
                for f in os.listdir(d):
                    os.remove(os.path.join(d, f))
        self.app_dir = os.path.join(helpers.TMP, "program folder")
        shutil.rmtree(self.app_dir, ignore_errors=True)
        self.res = os.path.join(self.app_dir, "resources")
        self.snd = os.path.join(self.app_dir, "sounds")
        os.makedirs(self.res)
        os.makedirs(self.snd)
        os.environ["CP_APP_FOLDER"] = self.app_dir

    def tearDown(self):
        os.environ.pop("CP_APP_FOLDER", None)

    def test_built_in_and_your_zips_are_separate_and_can_be_disabled(self):
        helpers.make_zip(os.path.join(self.res, "Pack.zip"), {"01 Packed.png": helpers.GREEN})
        helpers.make_zip(os.path.join(self.res, "Other.zip"), {"01 Other.png": helpers.RED})
        app = helpers.start()
        try:
            self.assertEqual(len(app.all_files), 2)
            self.assertEqual(os.listdir(cp.config.resources_dir()), [], "nothing is copied out")
            tags = {l.title: app.zip_origin(l) for l in app.builtin_locations()}
            self.assertEqual(tags, {"Pack": "Built-in", "Other": "Built-in"})
            # The same zip in your resources folder (as after a build): a second location.
            helpers.make_zip(os.path.join(cp.config.resources_dir(), "Pack.zip"),
                             {"01 Packed.png": helpers.GREEN})
            app.scan_folder()
            self.assertEqual(len(app.all_files), 3)
            packs = [c for c in app.all_files if app.base_name(c) == "Packed"]
            self.assertEqual(sorted(app.location_tag(c) for c in packs), ["Pack", "Pack (Built-in)"])
            # Disable the built-in one: it leaves play, its list is not offered, the tag goes.
            built_in = next(l for l in app.builtin_locations() if app.zip_origin(l) == "Built-in"
                            and l.title == "Pack")
            built_in = app.loc_map[built_in.key]
            own_list = next(l for l, d in app.lists.items() if d.get("folder") == built_in.id)
            app.switch_list(own_list)
            app.toggle_location(built_in.id)
            self.assertEqual(app.active_list, cp.MAIN_LIST, "its open list closes")
            self.assertEqual(len(app.all_files), 2)
            self.assertEqual(app.location_tag(packs[0]) if packs[0] in app.all_files
                             else app.location_tag(packs[1]), "", "no twin left: no tag")
            self.assertIn(built_in.id, h_state()["disabled_locations"])
            app.toggle_location(built_in.id)
            self.assertEqual(len(app.all_files), 3, "enabled again, progress kept")
        finally:
            helpers.close(app)

    def test_a_folder_can_be_disabled_too(self):
        pics = helpers.folder("Killers", ["Alpha", "Bravo"])
        helpers.write_state(folders=[pics])
        app = helpers.start()
        try:
            alpha = helpers.cid("01 Alpha.png")
            helpers.select(app, alpha)
            app.mode.mark_completed()
            lid = app.char_loc[alpha]
            app.toggle_location(lid)
            self.assertEqual(app.all_files, [])
            self.assertIn("Disabled", app.loc_status[pics])
            app.toggle_location(lid)
            self.assertTrue(app.is_done(alpha), "progress kept")
        finally:
            helpers.close(app)

    def test_disabled_folder_details(self):
        pics = helpers.folder("Killers", ["Alpha", "Bravo"])
        helpers.write_state(folders=[pics])
        app = helpers.start()
        try:
            alpha = helpers.cid("01 Alpha.png")
            lid = app.char_loc[alpha]
            own = next(l for l, d in app.lists.items() if d.get("folder") == lid)
            app.mode.progress(own)["current"] = alpha            # a pick on a list that is not open
            calls = []
            app.refresh_lists_card = lambda: calls.append("lists")
            app.toggle_location(lid)
            self.assertEqual(calls, ["lists"], "the Lists card is redrawn too")
            app.toggle_location(lid)
            self.assertEqual(app.mode.progress(own)["current"], alpha, "the pick survives disabling")
            app.toggle_location(lid)                     # disabled, then removed and added again
            app.ask.answer = True
            app.remove_location(pics)
            app.add_location(pics)
            self.assertNotIn(lid, app.disabled_locs, "added again: enabled")
            self.assertEqual(len(app.all_files), 2)
        finally:
            helpers.close(app)

    def test_broken_disabled_setting_does_not_lose_other_settings(self):
        helpers.write_state(disabled_locations=[{"x": 1}], roll_history=True,
                            sound_muted=[{"y": 2}, "won"])
        app = helpers.start()
        try:
            self.assertEqual(app.disabled_locs, set())
            self.assertTrue(app.roll_history, "settings after it are still read")
            self.assertEqual(app.sound.muted, {"won"})
        finally:
            helpers.close(app)

    def test_unreadable_sound_file_falls_back_to_the_made_up_sound(self):
        fx = cp.SoundFx()
        fx.winsound = FakeWinsound()
        os.makedirs(cp.config.sounds_dir(), exist_ok=True)
        with open(os.path.join(cp.config.sounds_dir(), "won.wav"), "wb") as f:
            f.write(b"RIFF this is not a real wav file")
        play(fx, "won")
        self.assertTrue(fx.winsound.played and fx.winsound.played[-1].startswith("complete_"),
                        fx.winsound.played)
        play(fx, "won")
        self.assertEqual(len(fx.bad_files), 1, "the bad file is remembered, not read again")

    def test_a_restore_makes_the_sounds_folder_match_the_backup(self):
        app = helpers.start()
        try:
            data = app.backup_data()
            self.assertEqual(data["custom_sounds"], {}, "written even when empty")
            os.makedirs(cp.config.sounds_dir(), exist_ok=True)
            write_wav(os.path.join(cp.config.sounds_dir(), "lost.wav"))   # added later
            app.apply_backup(data)
            self.assertFalse(os.path.exists(os.path.join(cp.config.sounds_dir(), "lost.wav")))
        finally:
            helpers.close(app)

    def test_sound_order_yours_then_default_then_made_up(self):
        fx = cp.SoundFx()
        self.assertEqual(fx.origin("won"), "built-in")
        write_wav(os.path.join(self.snd, "won.wav"))
        self.assertEqual(fx.origin("won"), "app", "the program's default sound")
        self.assertIsNone(fx.set_custom("won", write_wav(os.path.join(helpers.TMP, "Mine.wav"))))
        self.assertEqual(fx.origin("won"), "file", "yours wins")
        fx.clear_custom("won")
        self.assertEqual(fx.origin("won"), "app", "back to the default, not the made-up one")
        self.assertTrue(os.path.isfile(os.path.join(self.snd, "won.wav")), "never deleted")

    def test_open_folder_buttons(self):
        app = helpers.start()
        try:
            shown = []
            app.open_folder = lambda path, title: shown.append((path, title))
            app.open_resources_folder()
            app.open_sound_folder()
            self.assertEqual(shown, [(cp.config.resources_dir(), "Resources Folder"),
                                     (cp.config.sounds_dir(), "Sounds Folder")])
        finally:
            helpers.close(app)


if __name__ == "__main__":
    unittest.main(verbosity=2)
