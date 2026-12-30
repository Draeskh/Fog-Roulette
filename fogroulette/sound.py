"""Fog Roulette - Sound effects, made by the app itself or read from WAV files you choose.

What this file is responsible for
    Every sound the app makes. Each sound is calculated ("synthesized") in code from sine
    waves and random noise, saved as a small WAV file and played with winsound, a module that
    comes with Python on Windows only. On other systems the app stays silent. Any sound can be
    replaced by a WAV file (see part 5).

Main parts, in the order they appear
    1. Building blocks: _env (volume curve), _bell (FM bell tone), _sweep (pitch glide),
       _whoosh (filtered noise), _clack (metal on metal), _mix_into (adds one sound into another) and _stereo_room
       (turns mono into stereo with a short room echo).
    2. One recipe per effect: _tick, _land, _select, _complete, _partial, _exclude, _reset, _lives_on,
       _lives_off, _trophy_on, _trophy_off, _lock_on, _lock_off, _cost_on, _cost_off, _locked, _gamemode, _lost,
       _all_done, _game_over, _restore, _undo, _checkpoint, _progress_lost, _flag_on, _flag_off,
       _growing_on, _growing_off, _match_on, _match_off, _pick_roll, _pick_order, _pick_free.
       Each returns a list of samples.
    3. SOUND_GROUPS and SOUND_EVENTS: the sounds as the user sees them in Settings - named
       events ("won", "roll_tick", ...) in four groups, each event using one recipe.
    4. read_wav: reads a WAV file chosen by the user (any common PCM format).
    5. SoundFx: the class the window uses. It prepares the sounds, writes WAV files and plays
       them, respecting the main switch and volume, the groups and single muted sounds. Any
       sound can be replaced by a WAV file. The order: <event>.wav in your sounds folder
       (chosen in Settings or dropped in, config.sounds_dir), then the program's default
       sound of that name (built in by build_exe.bat, config.program_dir("sounds")), then
       the made-up sound. A file that can't be read falls back to the made-up sound.

How it connects to the other files
    app.py creates one SoundFx (self.sound) and calls warmup() at start; its loading screen
    waits for sound.ready. game.py and lists.py call play("roll_tick", n), play("won"),
    play("exclude"), ... at the right moments. settings.py (the Sound tab) changes the main
    switch and volume, the groups and muted sounds, and state.py saves and loads them.
    From config.py it uses APP_DIR (the sound cache), sounds_dir and program_dir.

Important ideas
    - Digital sound is a long list of numbers ("samples"), here 44100 per second (SR). Each
      number is the position of the speaker cone at that moment, between -1.0 and 1.0 while
      we calculate. A sine wave sin(2*pi*f*t) is a pure tone of f Hz (vibrations per second).
    - An envelope is a volume curve over time: a short rise (attack) and then a fade (decay).
      Multiplying a tone by it turns an endless beep into a "plink".
    - FM ("frequency modulation") synthesis: a second sine wave wobbles the first one. This
      adds overtones and gives a bell or electric-piano sound with very little code.
    - The calculation is plain Python and therefore slow (a fraction of a second per sound).
      So warmup() does it once in a background thread at start, and the results are kept in
      memory. Writing the WAV files (one per sound and volume step) and converting your own
      sound files also happens in a background thread (prepare, _work), so the window never
      freezes; play() only hands an already written file to winsound.
    - winsound.PlaySound with SND_ASYNC plays in the background and returns at once; starting
      a new sound stops the one that is playing. Only one sound can play at a time.
"""
import array
import itertools
import math
import os
import queue
import random
import shutil
import sys
import threading
import time
import wave
from .config import APP_DIR, program_dir, sounds_dir


# ---------- Sound synthesis ----------
SR = 44100   # sample rate of the generated sounds (CD quality, stereo)
# All sound functions below return a plain Python list of floats (one per sample, roughly
# -1.0 .. 1.0, mono). Times are in seconds; frequencies in Hz.


def _env(t, attack, decay):
    """Envelope (volume, 0..1) at time t: a straight rise over `attack` seconds, multiplied by
    an exponential fade. Bigger decay = shorter sound (the volume falls to about 37 % after
    1/decay seconds)."""
    return min(1.0, t / attack) * math.exp(-t * decay)


def _bell(freq, dur, ratio=2.0, index=1.5, idx_decay=9.0, decay=5.0, attack=0.004):
    """A soft FM 'electric piano / glass bell' tone: clean and warm instead of a plain beep.

    freq      pitch in Hz;  dur  length in seconds
    ratio     frequency of the modulator as a multiple of freq (2.0 = an octave higher gives a
              warm tone; 3.0 is used for brighter "sparkle")
    index     how strongly the modulator bends the tone: more = more overtones, brighter
    idx_decay how fast that brightness fades, so the note starts bright and ends as a pure
              sine, like a real bell
    decay, attack   the volume envelope (see _env)
    """
    out = []
    for i in range(int(dur * SR)):
        t = i / SR
        # The modulator: a fading sine at freq*ratio, added to the phase of the main tone.
        mod = index * math.exp(-t * idx_decay) * math.sin(2 * math.pi * freq * ratio * t)
        out.append(math.sin(2 * math.pi * freq * t + mod) * _env(t, attack, decay))
    return out


def _sweep(f0, f1, dur, decay, attack=0.004):
    """A smooth pitch glide from f0 to f1.

    The pitch changes exponentially (by the same musical interval per unit of time), which
    sounds even to the ear. A falling low sweep is used for "thumps" and heartbeats, a higher
    one for blips. A bit of the octave (18 %) is added to give it body.
    """
    out, phase = [], 0.0
    for i in range(int(dur * SR)):
        t = i / SR
        # The phase is added up step by step. With a changing frequency the simple formula
        # sin(2*pi*f*t) would jump and sound wrong; summing the small steps keeps it smooth.
        phase += 2 * math.pi * f0 * (f1 / f0) ** (t / dur) / SR
        out.append((math.sin(phase) + 0.18 * math.sin(2 * phase)) * _env(t, attack, decay))
    return out


def _whoosh(dur, f0, f1, decay, attack, seed):
    """Filtered noise whose brightness glides from f0 to f1: a soft 'swish'.

    White noise (random numbers) goes through a simple low-pass filter that lets through only
    frequencies below a limit; the limit glides from f0 to f1 Hz. seed makes the "random"
    noise the same every time, so the sound never changes between runs.
    """
    rng = random.Random(seed)
    n = int(dur * SR)
    out, y = [], 0.0
    for i in range(n):
        # One-pole low-pass filter: each step y moves a fraction `a` of the way towards the new
        # random value. The formula turns the cut-off frequency into that fraction.
        a = 1.0 - math.exp(-2 * math.pi * f0 * (f1 / f0) ** (i / n) / SR)
        y += a * (rng.uniform(-1.0, 1.0) - y)
        out.append(y * _env(i / SR, attack, decay))
    return out


def _clack(freq, dur, decay, seed, ring=0.35):
    """Metal hitting metal: a hard, short click, the building block of the padlock sounds.

    freq is the lowest tone in Hz (lower = a bigger, heavier part), decay how fast it dies
    away. A piece of metal vibrates at several pitches that do not fit together musically (the
    ratios below); that is what makes it sound like metal and not like a note. ring is how
    loud those higher tones are. A burst of bright noise (3 ms, seed as in _whoosh) is the hit.
    """
    out = []
    for i in range(int(dur * SR)):
        t = i / SR
        v = math.sin(2 * math.pi * freq * t)
        for n, ratio in enumerate((2.32, 4.25, 6.63), 1):
            # The higher a tone, the faster it fades.
            v += ring * math.sin(2 * math.pi * freq * ratio * t) * math.exp(-t * decay * 0.5 * n)
        out.append(v * _env(t, 0.0004, decay))
    rng, prev = random.Random(seed), 0.0
    n_hit = int(0.003 * SR)
    for i in range(min(n_hit, len(out))):
        v = rng.uniform(-1.0, 1.0)
        out[i] += (v - prev) * 0.7 * (1 - i / n_hit)      # high-passed noise, as in _tick
        prev = v
    return out


def _mix_into(dst, src, start, level=1.0):
    """Adds the samples of src into dst (in place), starting `start` seconds into dst, at
    volume `level`. Whatever would go past the end of dst is cut off."""
    s0 = int(start * SR)
    for i, v in enumerate(src):
        j = s0 + i
        if j >= len(dst):
            break
        dst[j] += v * level


def _stereo_room(x, tail, mix):
    """Mono -> stereo with a short, soft room tail (a different comb-filter set per ear).

    x is the mono sound; tail is how many seconds of echo are added at the end; mix is how
    loud the echoes are compared to the original. Returns (left, right) lists.

    A comb filter repeats the sound after a short delay, each repeat half as loud (the 0.5),
    which sounds like reflections in a small room. Three of them with delays of about
    30-50 ms are added together. The left and right ear get slightly different delays, so
    the echo sounds wide instead of coming from one point.
    """
    n = len(x) + int(tail * SR)
    chans = []
    for delays in ((0.029, 0.037, 0.047), (0.031, 0.041, 0.053)):    # left ear, right ear
        out = list(x) + [0.0] * (n - len(x))
        for d in delays:
            dl = int(d * SR)                     # delay in samples
            buf = [0.0] * n
            for i in range(n):
                s = x[i] if i < len(x) else 0.0
                # Feedback: the filter's own output from dl samples ago, at half volume.
                b = s + (buf[i - dl] * 0.5 if i >= dl else 0.0)
                buf[i] = b
                out[i] += mix * (b - s)           # only the echoes, the dry signal stays as it is
        chans.append(out)
    return chans[0], chans[1]


def _tick(idx):
    """Crisp glassy tick: a pitched 'tok' plus a tiny noise click.
    idx 0..11 = pitch 2000 -> 1010 Hz.

    game.py plays one tick per character shown while rolling; idx grows as the roll slows
    down, so the ticks get lower towards the end. 45 ms long.
    """
    f = 2000 - idx * 90
    out = []
    for i in range(int(0.045 * SR)):
        t = i / SR
        # 2.76 x the pitch is an "inharmonic" overtone (not a whole multiple), as in glass or
        # wood; it fades much faster than the main tone.
        body = (math.sin(2 * math.pi * f * t)
                + 0.3 * math.sin(2 * math.pi * f * 2.76 * t) * math.exp(-t * 80))
        # 0.6 ms attack: almost instant, but without the click of a hard start.
        out.append(body * min(1.0, t / 0.0006) * math.exp(-t * 85))
    rng, prev = random.Random(idx), 0.0
    n_click = int(0.0014 * SR)                    # 1.4 ms of noise
    for i in range(n_click):                      # high-passed noise burst = the crisp attack
        v = rng.uniform(-1.0, 1.0)
        # (v - prev): the difference of two neighbouring samples keeps only the highest
        # frequencies (a simple high-pass filter). It fades out linearly over the burst.
        out[i] += (v - prev) * 0.5 * (1 - i / n_click)
        prev = v
    return out


# The recipes below mix building blocks together. The frequencies are musical notes, for
# example 523.25 = C5, 659.25 = E5, 783.99 = G5, 1046.5 = C6, 1174.66 = D6, 2093.0 = C7,
# 196.0 = G3, 110.0 = A2. In each _mix_into call the last two numbers are the start time
# (seconds) and the volume.

def _land():
    """A character was picked: a bright rising four-note motif with sparkle and a soft thump."""
    out = [0.0] * int(1.3 * SR)
    # (frequency, start, length, volume, decay): C5 E5 G5 C6, a C major chord played upwards.
    for f, start, dur, level, dec in ((523.25, 0.0, 0.8, 0.55, 5.0), (659.25, 0.075, 0.8, 0.55, 5.0),
                                      (783.99, 0.15, 0.9, 0.6, 4.5), (1046.5, 0.24, 1.0, 0.9, 4.0)):
        _mix_into(out, _bell(f, dur, decay=dec), start, level)
    # Sparkle: a quiet, bright note two octaves up together with the last note.
    _mix_into(out, _bell(2093.0, 0.4, ratio=3.0, index=0.8, idx_decay=14.0, decay=11.0), 0.24, 0.22)
    # The soft thump at the start: a fast low falling sweep.
    _mix_into(out, _sweep(190, 95, 0.14, 26.0), 0.0, 0.5)
    return out


def _complete():
    """Completed: a quick two-note 'ding-ding' (G5 -> D6) with a soft pop at the press."""
    out = [0.0] * int(0.75 * SR)
    _mix_into(out, _bell(783.99, 0.6, index=1.3, idx_decay=10.0, decay=7.0), 0.0, 0.7)
    _mix_into(out, _bell(1174.66, 0.65, index=1.3, idx_decay=10.0, decay=6.0), 0.085, 0.95)
    _mix_into(out, _bell(2349.3, 0.2, ratio=3.0, index=0.7, idx_decay=18.0, decay=18.0), 0.085, 0.2)
    _mix_into(out, _sweep(260, 140, 0.08, 40.0), 0.0, 0.45)       # the "pop"
    return out


def _select():
    """A card was clicked: a very short, quiet glassy tap with a hint of air."""
    out = [0.0] * int(0.2 * SR)
    _mix_into(out, _bell(1174.66, 0.18, index=0.7, idx_decay=24.0, decay=24.0), 0.0, 0.6)     # D6
    _mix_into(out, _whoosh(0.12, 5000, 1500, 26.0, 0.01, 18), 0.0, 0.6)
    return out


def _partial():
    """A win that does not complete the character yet: only the first note of _complete (G5),
    softer and shorter, with a light pop. The second note comes with the win that completes it."""
    out = [0.0] * int(0.4 * SR)
    _mix_into(out, _bell(783.99, 0.35, index=1.0, idx_decay=14.0, decay=11.0), 0.0, 0.8)
    _mix_into(out, _sweep(240, 140, 0.07, 42.0), 0.0, 0.35)
    return out


def _exclude():
    """Exclude: a short, light 'swipe away': a falling blip over a soft swish."""
    out = [0.0] * int(0.26 * SR)
    # Filtered noise is quiet by nature, so it is made 1.6 times louder first.
    _mix_into(out, [v * 1.6 for v in _whoosh(0.2, 7000, 900, 14.0, 0.012, 1)], 0.0, 1.0)
    _mix_into(out, _sweep(700, 280, 0.2, 13.0, attack=0.006), 0.0, 0.8)
    return out


def _reset():
    """Reset: a longer 'wipe' (falling sweep + swish) that lands on a soft low note."""
    out = [0.0] * int(0.6 * SR)
    _mix_into(out, [v * 1.8 for v in _whoosh(0.5, 9000, 300, 5.5, 0.04, 2)], 0.0, 0.8)
    _mix_into(out, _sweep(1100, 150, 0.5, 4.2, attack=0.01), 0.0, 0.65)
    _mix_into(out, _bell(196.0, 0.22, index=1.0, idx_decay=8.0, decay=12.0), 0.38, 0.5)
    return out


def _lives_on():
    """Lives switched on: a warm 'lub-dub' heartbeat that ends on a soft bell."""
    out = [0.0] * int(0.8 * SR)
    # "lub": a low falling sweep plus a low bell (A2) for warmth.
    _mix_into(out, _sweep(165, 62, 0.16, 20.0, attack=0.004), 0.0, 0.95)
    _mix_into(out, _bell(110.0, 0.3, index=0.6, idx_decay=14.0, decay=9.0), 0.0, 0.5)
    # "dub": the same, a little lower and quieter, 0.19 s later.
    _mix_into(out, _sweep(150, 58, 0.16, 20.0, attack=0.004), 0.19, 0.75)
    _mix_into(out, _bell(98.0, 0.3, index=0.6, idx_decay=14.0, decay=9.0), 0.19, 0.4)
    _mix_into(out, _bell(523.25, 0.45, index=0.9, idx_decay=9.0, decay=7.0), 0.40, 0.5)
    return out


def _lives_off():
    """Lives switched off: one soft falling thud."""
    out = [0.0] * int(0.4 * SR)
    _mix_into(out, _sweep(150, 46, 0.26, 13.0, attack=0.005), 0.0, 0.9)
    _mix_into(out, _bell(196.0, 0.3, index=0.5, idx_decay=12.0, decay=11.0), 0.0, 0.35)
    return out


def _trophy_on():
    """Completion switched on: a bright rising arpeggio with a glint, like a small fanfare."""
    out = [0.0] * int(0.8 * SR)
    # (frequency, start, volume): C6 E6 G6 C7, an octave above the "land" motif.
    for f, start, level in ((1046.5, 0.0, 0.6), (1318.5, 0.07, 0.65), (1568.0, 0.14, 0.7),
                            (2093.0, 0.21, 0.9)):
        _mix_into(out, _bell(f, 0.55, index=1.2, idx_decay=9.0, decay=6.5), start, level)
    _mix_into(out, _bell(4186.0, 0.3, ratio=3.0, index=0.7, idx_decay=18.0, decay=16.0), 0.21, 0.2)
    _mix_into(out, _sweep(240, 130, 0.08, 40.0), 0.0, 0.4)
    return out


def _trophy_off():
    """Completion switched off: two quiet falling notes."""
    out = [0.0] * int(0.5 * SR)
    _mix_into(out, _bell(1568.0, 0.35, index=1.0, idx_decay=12.0, decay=10.0), 0.0, 0.5)
    _mix_into(out, _bell(1046.5, 0.4, index=1.0, idx_decay=12.0, decay=9.0), 0.08, 0.5)
    return out


def _lock_on():
    """Padlock closed: the shackle slides in with a small click and snaps shut with a firm,
    deeper clack."""
    out = [0.0] * int(0.34 * SR)
    _mix_into(out, _clack(1450.0, 0.05, 95.0, 11), 0.0, 0.45)
    _mix_into(out, _clack(620.0, 0.16, 38.0, 12), 0.085, 1.0)
    _mix_into(out, _sweep(210, 90, 0.10, 34.0, attack=0.002), 0.085, 0.6)     # its weight
    return out


def _lock_off():
    """Padlock opened: the lock gives with a dry click, and the shackle springs up with a
    lighter, higher ring."""
    out = [0.0] * int(0.36 * SR)
    _mix_into(out, _clack(760.0, 0.07, 70.0, 13), 0.0, 0.8)
    _mix_into(out, _clack(1850.0, 0.24, 20.0, 14, ring=0.25), 0.07, 0.6)
    return out


def _cost_on():
    """Losses Cost Wins switched on: a low drum tap and two notes that step down - now there is
    something to lose."""
    out = [0.0] * int(0.6 * SR)
    _mix_into(out, _sweep(150, 70, 0.16, 20.0, attack=0.002), 0.0, 0.8)
    _mix_into(out, _bell(523.25, 0.3, index=1.4, idx_decay=12.0, decay=11.0), 0.0, 0.6)      # C5
    _mix_into(out, _bell(392.0, 0.45, index=1.4, idx_decay=10.0, decay=8.0), 0.11, 0.75)     # G4
    return out


def _cost_off():
    """Losses Cost Wins switched off: the same two notes upwards, softer and without the drum."""
    out = [0.0] * int(0.55 * SR)
    _mix_into(out, _bell(392.0, 0.25, index=0.9, idx_decay=12.0, decay=12.0), 0.0, 0.55)     # G4
    _mix_into(out, _bell(523.25, 0.4, index=0.9, idx_decay=10.0, decay=9.0), 0.1, 0.65)      # C5
    return out


def _locked():
    """A click the padlock does not allow: two quick, dull rattles, like tugging at a lock."""
    out = [0.0] * int(0.24 * SR)
    _mix_into(out, _clack(430.0, 0.08, 60.0, 15, ring=0.5), 0.0, 0.8)
    _mix_into(out, _clack(390.0, 0.10, 52.0, 16, ring=0.5), 0.085, 0.9)
    return out


def _checkpoint():
    """A checkpoint is set: the rope and cloth of a flag being raised (a rising swish with two
    flaps), then an open, ringing chord."""
    out = [0.0] * int(1.5 * SR)
    _mix_into(out, [v * 1.7 for v in _whoosh(0.4, 700, 6500, 4.0, 0.12, 19)], 0.0, 0.7)
    _mix_into(out, _sweep(196, 392, 0.34, 4.0, attack=0.03), 0.02, 0.3)
    for start, seed in ((0.36, 20), (0.47, 21)):
        _mix_into(out, [v * 1.8 for v in _whoosh(0.09, 1800, 500, 30.0, 0.006, seed)], start, 0.7)
    for f, start, level in ((392.0, 0.30, 0.5), (587.33, 0.36, 0.55), (783.99, 0.42, 0.7),
                            (1174.66, 0.48, 0.6)):                        # G4 D5 G5 D6
        _mix_into(out, _bell(f, 1.0, index=1.2, idx_decay=8.0, decay=4.2), start, level)
    return out


def _progress_lost():
    """A loss opened completed characters again: the fail of _lost, and ticks that fall down one
    after the other and land with a thud."""
    out = [0.0] * int(1.1 * SR)
    _mix_into(out, _lost(), 0.0, 0.8)
    for i, f in enumerate((1318.5, 1108.7, 932.3, 784.0, 659.3)):
        _mix_into(out, _bell(f, 0.16, index=0.9, idx_decay=20.0, decay=22.0), 0.16 + 0.075 * i, 0.32)
    _mix_into(out, _sweep(130, 48, 0.3, 12.0, attack=0.003), 0.58, 0.9)
    return out


def _flag_on():
    """Own Checkpoints switched on: the cloth of a flag flaps twice, with a clear note."""
    out = [0.0] * int(0.55 * SR)
    for start, seed in ((0.0, 22), (0.1, 23)):
        _mix_into(out, [v * 1.8 for v in _whoosh(0.09, 1500, 4200, 28.0, 0.008, seed)], start, 0.9)
    _mix_into(out, _bell(783.99, 0.4, index=1.1, idx_decay=11.0, decay=8.5), 0.1, 0.7)       # G5
    return out


def _flag_off():
    """Own Checkpoints switched off: one softer flap and a lower note."""
    out = [0.0] * int(0.45 * SR)
    _mix_into(out, [v * 1.8 for v in _whoosh(0.12, 3000, 700, 20.0, 0.008, 24)], 0.0, 0.8)
    _mix_into(out, _bell(587.33, 0.35, index=0.8, idx_decay=12.0, decay=10.0), 0.05, 0.5)    # D5
    return out


def _growing_on():
    """Growing Distance switched on: three steps up, each one a little further away."""
    out = [0.0] * int(0.75 * SR)
    for f, start in ((523.25, 0.0), (659.25, 0.09), (880.0, 0.22)):
        _mix_into(out, _bell(f, 0.4, index=1.0, idx_decay=12.0, decay=9.0), start, 0.65)
    return out


def _growing_off():
    """Growing Distance switched off: the steps down again, even and quiet."""
    out = [0.0] * int(0.55 * SR)
    for f, start in ((880.0, 0.0), (659.25, 0.08), (523.25, 0.16)):
        _mix_into(out, _bell(f, 0.3, index=0.8, idx_decay=13.0, decay=11.0), start, 0.5)
    return out


def _match_on():
    """Matchpoint Required switched on: a racket hits a tennis ball, it bounces once, and a
    bright note."""
    out = [0.0] * int(0.6 * SR)
    _mix_into(out, _clack(420.0, 0.07, 60.0, 40, ring=0.35), 0.0, 1.0)
    _mix_into(out, _sweep(300, 150, 0.09, 30.0, attack=0.002), 0.0, 0.7)
    _mix_into(out, _clack(300.0, 0.05, 80.0, 41, ring=0.25), 0.2, 0.55)
    _mix_into(out, _bell(880.0, 0.35, index=0.9, idx_decay=12.0, decay=9.5), 0.2, 0.55)     # A5
    return out


def _match_off():
    """Matchpoint Required switched off: the ball bounces away, quieter and quicker each time."""
    out = [0.0] * int(0.55 * SR)
    for i, start in enumerate((0.0, 0.16, 0.27, 0.34)):
        _mix_into(out, _clack(320.0 - 14 * i, 0.05, 85.0, 42 + i, ring=0.25), start, 0.9 * 0.62 ** i)
        _mix_into(out, _sweep(210, 130, 0.05, 45.0, attack=0.002), start, 0.5 * 0.62 ** i)
    return out


def _pick_roll():
    """Rolling switched on: a die that hops over the table and comes to rest."""
    out = [0.0] * int(0.5 * SR)
    for i, (start, f) in enumerate(((0.0, 980.0), (0.09, 860.0), (0.16, 1020.0), (0.215, 900.0), (0.255, 940.0))):
        _mix_into(out, _clack(f, 0.05, 80.0, 30 + i, ring=0.18), start, 0.9 - 0.13 * i)
    return out


def _pick_order():
    """In Order switched on: two even steps and a slightly higher third one, like counting."""
    out = [0.0] * int(0.6 * SR)
    for f, start in ((659.25, 0.0), (659.25, 0.11), (783.99, 0.22)):
        _mix_into(out, _bell(f, 0.3, index=0.9, idx_decay=16.0, decay=13.0), start, 0.7)
        _mix_into(out, _clack(700.0, 0.03, 110.0, 36, ring=0.15), start, 0.3)
    return out


def _pick_free():
    """Free Picking switched on: a mouse click and a light, open note."""
    out = [0.0] * int(0.5 * SR)
    _mix_into(out, _clack(1600.0, 0.03, 130.0, 37, ring=0.2), 0.0, 0.7)
    _mix_into(out, _clack(1250.0, 0.03, 130.0, 38, ring=0.2), 0.07, 0.6)
    _mix_into(out, _bell(987.77, 0.4, index=0.8, idx_decay=12.0, decay=9.0), 0.07, 0.6)      # B5
    return out


def _gamemode():
    """Another gamemode: a soft swish, like turning a page, that ends on an open fifth."""
    out = [0.0] * int(0.7 * SR)
    _mix_into(out, [v * 1.6 for v in _whoosh(0.24, 1200, 6000, 9.0, 0.05, 17)], 0.0, 0.6)
    _mix_into(out, _bell(587.33, 0.45, index=1.0, idx_decay=10.0, decay=7.5), 0.09, 0.6)     # D5
    _mix_into(out, _bell(880.0, 0.5, index=1.0, idx_decay=10.0, decay=6.5), 0.16, 0.7)       # A5
    return out


def _lost():
    """Lost!: a short low "fail": two falling notes (G4 -> E-flat 4) over a soft thud."""
    out = [0.0] * int(0.7 * SR)
    _mix_into(out, _sweep(170, 70, 0.2, 14.0, attack=0.004), 0.0, 0.7)
    _mix_into(out, _bell(392.0, 0.4, index=0.9, idx_decay=10.0, decay=8.0), 0.0, 0.6)
    _mix_into(out, _bell(311.1, 0.5, index=0.9, idx_decay=10.0, decay=6.5), 0.13, 0.7)
    return out


def _all_done():
    """Congratulations pop-up (every character completed): a small fanfare that climbs and
    ends on a full, shimmering C major chord."""
    out = [0.0] * int(1.8 * SR)
    for f, start, level in ((523.25, 0.0, 0.5), (659.25, 0.09, 0.55), (783.99, 0.18, 0.6),
                            (1046.5, 0.27, 0.7)):
        _mix_into(out, _bell(f, 0.5, index=1.1, idx_decay=9.0, decay=6.0), start, level)
    for f, level in ((523.25, 0.45), (659.25, 0.45), (783.99, 0.45), (1046.5, 0.6), (1318.5, 0.4)):
        _mix_into(out, _bell(f, 1.3, index=1.0, idx_decay=4.0, decay=2.6), 0.42, level)
    _mix_into(out, _bell(2093.0, 0.6, ratio=3.0, index=0.8, idx_decay=10.0, decay=6.0), 0.42, 0.25)
    _mix_into(out, _sweep(200, 100, 0.16, 22.0), 0.42, 0.45)        # a soft "boom" under it
    return out


def _game_over():
    """Game lost pop-up: a dark, slow sting - a low minor chord that sinks a little."""
    out = [0.0] * int(1.5 * SR)
    _mix_into(out, [v * 1.5 for v in _whoosh(0.9, 2500, 200, 3.0, 0.05, 3)], 0.0, 0.6)
    for f, level in ((110.0, 0.7), (130.81, 0.55), (164.81, 0.5)):    # A2 C3 E3 = A minor
        _mix_into(out, _bell(f, 1.2, index=0.8, idx_decay=5.0, decay=2.8), 0.05, level)
    _mix_into(out, _sweep(220, 98, 0.9, 3.5, attack=0.02), 0.05, 0.35)
    return out


def _restore():
    """Restore from Excluded: the Exclude "swipe" the other way round - a rising blip."""
    out = [0.0] * int(0.26 * SR)
    _mix_into(out, [v * 1.6 for v in _whoosh(0.2, 900, 7000, 14.0, 0.012, 4)], 0.0, 0.9)
    _mix_into(out, _sweep(300, 720, 0.2, 13.0, attack=0.006), 0.0, 0.8)
    return out


def _undo():
    """Undo: a quick, soft "rewind" - two short notes going up."""
    out = [0.0] * int(0.3 * SR)
    _mix_into(out, _bell(880.0, 0.15, index=0.8, idx_decay=16.0, decay=16.0), 0.0, 0.55)
    _mix_into(out, _bell(1174.66, 0.2, index=0.8, idx_decay=16.0, decay=14.0), 0.06, 0.6)
    return out


# ---------- What the user sees: groups and named sounds ----------
# The Settings window lists the sounds in these groups. Each group can be switched off and
# has its own volume (a share of the main volume); each sound in it can be muted on its own.
# (key, title shown in Settings)
SOUND_GROUPS = [("rolling", "Rolling"), ("results", "Results"), ("actions", "Actions"),
                ("shortcuts", "Shortcuts")]
# Every sound the app plays: event name -> (group, name shown in Settings, recipe in SPECS).
# The rest of the app plays sounds by these event names (play("won"), ...). Two events may
# use the same recipe (tick); muting one event never mutes the other.
SOUND_EVENTS = {
    "roll_tick": ("rolling", "Roll Ticks", "tick"),
    "roll_result": ("rolling", "Roll Result", "land"),
    "won": ("results", "Won!", "complete"),
    "partial_win": ("results", "Partial Win", "partial"),     # not completed yet
    "lost": ("results", "Lost!", "lost"),
    "checkpoint": ("results", "Checkpoint", "checkpoint"),
    "progress_lost": ("results", "Progress Lost", "progress_lost"),   # back to the checkpoint
    "all_done": ("results", "Congratulations", "all_done"),
    "game_lost": ("results", "Game Lost", "game_over"),
    "select": ("actions", "Select Character", "select"),      # a click on a card
    "exclude": ("actions", "Exclude", "exclude"),
    "restore": ("actions", "Restore", "restore"),
    "reset": ("actions", "Reset", "reset"),
    "undo": ("actions", "Undo", "undo"),
    "lives_on": ("shortcuts", "Lives On", "lives_on"),
    "lives_off": ("shortcuts", "Lives Off", "lives_off"),
    "trophy_on": ("shortcuts", "Completion On", "trophy_on"),
    "trophy_off": ("shortcuts", "Completion Off", "trophy_off"),
    "lock_on": ("shortcuts", "Padlock On", "lock_on"),
    "lock_off": ("shortcuts", "Padlock Off", "lock_off"),
    "cost_on": ("shortcuts", "Losses Cost Wins On", "cost_on"),
    "cost_off": ("shortcuts", "Losses Cost Wins Off", "cost_off"),
    "flag_on": ("shortcuts", "Own Checkpoints On", "flag_on"),
    "flag_off": ("shortcuts", "Own Checkpoints Off", "flag_off"),
    "growing_on": ("shortcuts", "Growing Distance On", "growing_on"),
    "growing_off": ("shortcuts", "Growing Distance Off", "growing_off"),
    "match_on": ("shortcuts", "Matchpoint Required On", "match_on"),
    "match_off": ("shortcuts", "Matchpoint Required Off", "match_off"),
    "pick_roll": ("shortcuts", "Rolling", "pick_roll"),
    "pick_order": ("shortcuts", "In Order", "pick_order"),
    "pick_free": ("shortcuts", "Free Picking", "pick_free"),
    # The repetition buttons of Loadout Randomizer; they sound like the three above.
    "repeat_none": ("shortcuts", "No Repetition", "pick_order"),
    "repeat_reroll": ("shortcuts", "Reroll Allowed", "pick_roll"),
    "repeat_free": ("shortcuts", "Repetition Allowed", "pick_free"),
    "list_moved": ("actions", "Move a List", "pick_order"),   # let go after dragging; the In Order sound
    "locked": ("actions", "Character Locked", "locked"),
    "gamemode": ("actions", "Switch Gamemode", "gamemode"),
    "game": ("actions", "Switch Game", "gamemode"),
}


# ---------- Sound files instead of the made-up sounds ----------
FILE_MAX_SECONDS = 20     # longer files are refused (a sound effect, not a song)


def read_wav(path):
    """Reads a WAV file and returns (channels, sample rate, samples as array("h")), the
    samples converted to 16 bits whatever the file used (8, 16, 24 or 32 bits).

    winsound can only play WAV files, and only "PCM" ones (plain sample numbers). Anything
    else - an MP3 renamed to .wav, a 32-bit float WAV, a broken file - raises ValueError
    with a short reason for the user. Also refuses files longer than FILE_MAX_SECONDS.
    """
    try:
        with wave.open(path, "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if ch not in (1, 2):
                raise ValueError("only mono or stereo files are supported")
            if rate < 8000:
                raise ValueError("its sample rate is too low (at least 8000 Hz is needed)")
            if n / rate > FILE_MAX_SECONDS:
                raise ValueError(f"it is longer than {FILE_MAX_SECONDS} seconds")
            raw = w.readframes(n)
    except (wave.Error, EOFError) as err:
        raise ValueError("it is not a plain (PCM) WAV file") from err
    except OSError as err:
        raise ValueError(f"it could not be read ({err.strerror or err})") from err
    # A damaged file can end in the middle of a frame (one sample per channel); the incomplete
    # rest is dropped so the conversion below always gets whole samples.
    raw = raw[:len(raw) - len(raw) % (width * ch)]
    if width == 2:
        data = array.array("h")
        data.frombytes(raw)
        if sys.byteorder == "big":
            data.byteswap()
    elif width == 1:                  # 8 bit: 0..255 with 128 as silence
        data = array.array("h", ((b - 128) << 8 for b in raw))
    elif width == 3:                  # 24 bit: keep the top two of the three bytes
        data = array.array("h", (int.from_bytes(raw[i + 1:i + 3], "little", signed=True)
                                 for i in range(0, len(raw) - 2, 3)))
    elif width == 4:                  # 32 bit integers: keep the top 16 bits
        data = array.array("i")
        data.frombytes(raw)
        if sys.byteorder == "big":
            data.byteswap()
        data = array.array("h", (v >> 16 for v in data))
    else:
        raise ValueError("this kind of WAV file is not supported")
    return ch, rate, data


class SoundFx:
    """Short UI sound effects, synthesized by the app itself - or WAV files: in your sounds
    folder (config.sounds_dir; chosen with "File..." in Settings > Sound or dropped in), else
    the program's default sounds (config.program_dir("sounds")).

    Played through winsound, which ships with Python on Windows. Without it (other
    systems) everything stays silent. Only one sound plays at a time: a new one
    replaces the previous, which is what we want for the fast ticks while rolling.

    How a sound gets from recipe to speaker:
        _base()  runs the recipe, adds the room echo, fades out the end and finds the loudest
                 sample. Kept in memory (self.base), independent of the volume.
        _path()  scales it to the current volume, writes a 16-bit stereo WAV file into
                 <APP_DIR>/sound cache and remembers the file (self.files). For a sound
                 file, _file_wav() does the same.
        play()   hands that file to winsound. A file that is not written yet is made by the
                 background thread (_work) first; prepare() makes them ahead of time.
    To add a new sound: write a recipe function above, add it to SPECS, add an event for it
    to SOUND_EVENTS (with its group and name), and call play("event") where it should be
    heard. Settings lists it automatically.
    """
    # kind: (builder, room tail in s, room amount, loudness)
    # A room tail of 0.0 means no echo (the sound stays mono, the same on both ears).
    # Loudness is the share of full volume (1.0) that the loudest sample reaches.
    SPECS = {
        "tick": (_tick, 0.0, 0.0, 0.7),
        "land": (_land, 0.4, 0.22, 0.9),
        "complete": (_complete, 0.3, 0.2, 0.85),
        "partial": (_partial, 0.2, 0.15, 0.65),
        "select": (_select, 0.0, 0.0, 0.45),
        "match_on": (_match_on, 0.2, 0.15, 0.7),
        "match_off": (_match_off, 0.15, 0.12, 0.6),
        "pick_roll": (_pick_roll, 0.15, 0.12, 0.6),
        "pick_order": (_pick_order, 0.2, 0.15, 0.6),
        "pick_free": (_pick_free, 0.2, 0.15, 0.55),
        "checkpoint": (_checkpoint, 0.4, 0.22, 0.85),
        "progress_lost": (_progress_lost, 0.25, 0.18, 0.8),
        "flag_on": (_flag_on, 0.2, 0.15, 0.6),
        "flag_off": (_flag_off, 0.2, 0.15, 0.5),
        "growing_on": (_growing_on, 0.2, 0.15, 0.6),
        "growing_off": (_growing_off, 0.2, 0.15, 0.5),
        "exclude": (_exclude, 0.0, 0.0, 0.8),
        "reset": (_reset, 0.3, 0.2, 0.8),
        "lives_on": (_lives_on, 0.3, 0.2, 0.85),
        "lives_off": (_lives_off, 0.2, 0.15, 0.8),
        "trophy_on": (_trophy_on, 0.3, 0.2, 0.8),
        "trophy_off": (_trophy_off, 0.2, 0.15, 0.7),
        "lock_on": (_lock_on, 0.15, 0.12, 0.8),
        "lock_off": (_lock_off, 0.15, 0.12, 0.75),
        "cost_on": (_cost_on, 0.25, 0.15, 0.75),
        "cost_off": (_cost_off, 0.25, 0.15, 0.65),
        "locked": (_locked, 0.0, 0.0, 0.7),
        "gamemode": (_gamemode, 0.3, 0.2, 0.75),
        "lost": (_lost, 0.3, 0.2, 0.85),
        "all_done": (_all_done, 0.5, 0.25, 0.9),
        "game_over": (_game_over, 0.5, 0.25, 0.9),
        "restore": (_restore, 0.0, 0.0, 0.8),
        "undo": (_undo, 0.2, 0.15, 0.7),
    }

    def __init__(self):
        """Created once by app.py. Finds winsound and deletes old WAV files; the sounds
        themselves are only calculated later, in warmup()."""
        try:
            import winsound
        except ImportError:                      # not Windows: no sound at all
            winsound = None
        self.winsound = winsound
        self.enabled = True                      # On/Off switch in Settings (saved by state.py)
        self.volume = 60            # 0..100, the main volume
        # Per group (SOUND_GROUPS): switched on, and its volume in % of the main volume.
        # Muted single sounds (event names). All saved by state.py.
        self.group_on = {g: True for g, _ in SOUND_GROUPS}
        self.group_volume = {g: 100 for g, _ in SOUND_GROUPS}
        self.muted = set()
        # Sound files the user chose (Settings > Sound > "File..."): event -> the original
        # file name (shown in Settings). The copies are <sounds folder>/<event>.wav; a file
        # dropped into that folder by hand has no entry here (origin "folder").
        self.custom = {}
        self.dir = os.path.join(APP_DIR, "sound cache")       # the WAV files written for playing
        # The background thread that writes WAV files (see _start_worker), its job queue, and
        # the number of the newest play request (an older one that is still being prepared
        # is then not played any more). The queue is a PriorityQueue: a sound you are waiting
        # for (priority 0) is made before files prepared ahead of time (priority 1).
        # self.order numbers the jobs so equal priorities keep their order; worker_lock makes
        # sure only one thread is ever started.
        self.worker, self.jobs, self.seq = None, queue.PriorityQueue(), 0
        self.order = itertools.count()
        self.worker_lock = threading.Lock()
        self.files = {}             # (kind, idx, volume step) -> path of the written WAV file
        self.bad_files = set()      # (path, _stamp) of sound files that could not be read
        self.warm_done = self.warm_total = 0    # warm-up progress (warmup, loading window)
        # A threading.Event is a thread-safe on/off flag: the warm-up thread sets it, and the
        # loading screen in app.py checks it with is_set().
        self.ready = threading.Event()      # set when warmup() has finished (or is not needed)
        self.base = {}              # (kind, idx) -> (left, right, peak, loudness), volume independent
        self.clean()

    @property
    def available(self):
        """True when sounds can be played at all (winsound exists, i.e. on Windows)."""
        return self.winsound is not None

    def clean(self):
        """Remove generated files of earlier runs (nothing is playing yet).

        The files are always made again from the code, so leftovers are not needed. Errors
        (no folder yet, a file in use) are ignored.
        """
        try:
            names = os.listdir(self.dir)
        except OSError:
            return                               # no folder yet
        for f in names:
            if f.endswith(".wav"):
                try:
                    os.remove(os.path.join(self.dir, f))
                except OSError:
                    pass                         # in use: try the next one

    def _base(self, kind, idx):
        """The finished, volume-independent samples of one sound, calculated on first use.

        kind is a key of SPECS; idx is the tick number 0..11 (ignored for other kinds).
        Returns (left, right, peak, loudness): two arrays of samples (the same object
        twice for mono sounds), the largest absolute sample value, and the loudness from SPECS.
        Called by warmup() in its own thread and by _path() in the sound thread (_work).
        There is no lock: if both make the same sound at once it is just calculated twice,
        which is harmless.
        """
        key = (kind, idx)
        got = self.base.get(key)
        if got is None:
            builder, tail, mix, loud = self.SPECS[kind]
            x = builder(idx) if kind == "tick" else builder()
            left, right = _stereo_room(x, tail, mix) if tail else (x, x)
            # For a mono sound left and right are the same list; fading it twice would make
            # the fade too strong, so it is only listed once here.
            chans = [left] if left is right else [left, right]
            fade = int(SR * 0.012)                              # fade out: no click at the end
            for ch in chans:
                # The last 12 ms go down to zero in a straight line (the very last sample is 0).
                for k in range(min(fade, len(ch))):
                    ch[len(ch) - 1 - k] *= k / fade
            # The loudest sample, used to scale the sound so it never clips (distorts).
            # "or 1.0" avoids dividing by zero for a completely silent sound.
            peak = max(max(abs(v) for v in ch) for ch in chans) or 1.0
            # Kept as compact numbers: a list of Python floats takes about eight times the memory.
            same = left is right
            left = array.array("f", left)
            right = left if same else array.array("f", right)
            got = self.base[key] = (left, right, peak, loud)
        return got

    def warmup(self):
        """Prepares all sounds in the background so the first roll has no delay.

        Called once by app.py while the app starts. Runs _base() for every sound in a
        separate thread and sets self.ready at the end, even if something fails. On systems
        without winsound there is nothing to prepare, so ready is set at once.
        """
        # How many sounds the warm-up makes and has made (shown on the loading window).
        self.warm_total = 12 + sum(1 for kind in self.SPECS if kind != "tick")
        self.warm_done = 0
        if not self.available:
            self.ready.set()
            return

        def work():
            """The body of the warm-up thread."""
            try:
                for idx in range(12):            # the 12 tick pitches
                    self._base("tick", idx)
                    self.warm_done += 1
                for kind in self.SPECS:
                    if kind != "tick":
                        self._base(kind, 0)
                        self.warm_done += 1
            except Exception:
                pass                             # a missing sound is simply made later in _path()
            finally:
                self.ready.set()                 # always: the loading screen must not wait forever
            self.prepare()                       # then the WAV files at the current volumes
        # daemon=True: this thread does not keep Python running when the window is closed.
        threading.Thread(target=work, daemon=True).start()

    def _path(self, kind, idx, volume):
        """Path of a WAV file with this sound at this volume (0..100); written if needed.

        The volume is rounded to steps of 5 %. Files of the same sound at other volumes are
        deleted (_drop_others), so the cache folder stays small. Called in the sound thread
        (_work) - or directly by tests.
        """
        # Rounded to the nearest 5; very low volumes (1-2 %) become 5 % instead of silence.
        step = max(5, int(round(volume / 5.0)) * 5)            # volume in steps of 5 %
        key = (kind, idx, step)
        path = self.files.get(key)
        if path and os.path.exists(path):
            return path
        left, right, peak, loud = self._base(kind, idx)
        # 32767 is the largest value a signed 16-bit sample can hold. Dividing by peak makes
        # the loudest sample exactly loud * 32767 at 100 % volume. The power 1.6 makes the
        # slider feel even: our ears hear loudness roughly logarithmically, so without it
        # most of the change would happen in the lower part of the slider.
        scale = ((step / 100.0) ** 1.6) * loud * 32767 / peak  # perceptually even volume steps
        # "h" = signed 16-bit integers. A WAV stereo file stores samples interleaved:
        # left, right, left, right... so the left channel goes to the even positions ([0::2])
        # and the right channel to the odd positions ([1::2]).
        data = array.array("h", [0]) * (2 * len(left))
        data[0::2] = array.array("h", (int(v * scale) for v in left))
        data[1::2] = array.array("h", (int(v * scale) for v in right))
        # WAV files are always little-endian (lowest byte first). Windows PCs are too, so
        # this only matters on rare big-endian machines.
        if sys.byteorder == "big":
            data.byteswap()
        os.makedirs(self.dir, exist_ok=True)
        path = os.path.join(self.dir, f"{kind}_{idx}_{step}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)                    # stereo
            w.setsampwidth(2)                    # 2 bytes = 16 bits per sample
            w.setframerate(SR)
            w.writeframes(data.tobytes())
        self._drop_others(key, 2)
        self.files[key] = path
        return path

    def _drop_others(self, key, same):
        """Deletes the written files whose cache key starts like key (the first `same`
        parts, i.e. the same sound) but is not key itself: older volume steps or an older
        version of a sound file. A file that is playing right now may be locked by Windows;
        it is then simply kept."""
        for other in [k for k in self.files if k[:same] == key[:same] and k != key]:
            try:
                os.remove(self.files[other])
            except OSError:
                continue
            del self.files[other]

    @staticmethod
    def _stamp(src):
        """Identifies the version of a sound file: its change time in nanoseconds and its
        size. Raises OSError if the file is gone."""
        st = os.stat(src)
        return f"{st.st_mtime_ns}_{st.st_size}"

    def event_volume(self, event):
        """The volume an event plays at: the main volume times its group's share (0..100)."""
        group = SOUND_EVENTS[event][0]
        return self.volume * self.group_volume.get(group, 100) / 100.0

    def is_on(self, event):
        """True when this event may sound: sound on, its group on and the event not muted."""
        group = SOUND_EVENTS[event][0]
        return self.enabled and self.group_on.get(group, True) and event not in self.muted

    # ---------- Files instead of the made-up sounds ----------
    @staticmethod
    def custom_path(event):
        """Where the sound file of this event is kept: <sounds folder>/<event>.wav."""
        return os.path.join(sounds_dir(), f"{event}.wav")

    def load_custom(self, names):
        """At start-up (state.py): takes over the chosen files whose copy still exists.
        names: {event: original file name} as saved in state.json."""
        self.custom = {e: str(n) for e, n in (names or {}).items()
                       if e in SOUND_EVENTS and os.path.isfile(self.custom_path(e))}

    def file_for(self, event):
        """The sound file that replaces the made-up sound of this event, or None: first
        <event>.wav in your sounds folder, then the program's default sound of that name
        (built in by build_exe.bat, program_dir("sounds"))."""
        path = self.custom_path(event)
        if os.path.isfile(path):
            return path
        built_in = program_dir("sounds")
        if built_in and os.path.isfile(os.path.join(built_in, f"{event}.wav")):
            return os.path.join(built_in, f"{event}.wav")
        return None

    def origin(self, event):
        """Where an event's sound comes from: "file" (chosen with "File..." in Settings),
        "folder" (dropped into your sounds folder by hand), "app" (the program's default
        sound file) or "built-in" (made by this file)."""
        path = self.file_for(event)
        if path is None:
            return "built-in"
        if path != self.custom_path(event):
            return "app"
        return "file" if event in self.custom else "folder"

    def set_custom(self, event, path):
        """Uses the WAV file at path for this event: checks it (read_wav), copies it into the
        sounds folder as <event>.wav (replacing a file that was there) and remembers its
        name. Returns None when it worked, otherwise a short reason, e.g. "it is not a plain
        (PCM) WAV file"."""
        try:
            read_wav(path)
            os.makedirs(sounds_dir(), exist_ok=True)
            if os.path.abspath(path) != os.path.abspath(self.custom_path(event)):
                shutil.copyfile(path, self.custom_path(event))
        except ValueError as err:
            return str(err)
        except OSError as err:
            return f"it could not be copied ({err.strerror or err})"
        self.custom[event] = os.path.basename(path)
        return None

    def clear_custom(self, event):
        """Goes back to the app's own sound for this event: deletes <event>.wav from your
        sounds folder (also a file that was dropped in by hand). The program's default sound
        file, if there is one, plays again; otherwise the made-up sound."""
        self.custom.pop(event, None)
        try:
            os.remove(self.custom_path(event))
        except OSError:
            pass

    def _file_wav(self, event, src, volume):
        """Path of a copy of the sound file src at this volume (0..100), written if needed.
        Like _path, but for a file: the samples are scaled the same way and written as
        16 bits. The file's version (_stamp: change time and size) is part of the key and
        the name, so a changed file is read again."""
        step = max(5, int(round(volume / 5.0)) * 5)
        stamp = self._stamp(src)
        key = ("file", event, src, stamp, step)
        path = self.files.get(key)
        if path and os.path.exists(path):
            return path
        ch, rate, data = read_wav(src)
        scale = (step / 100.0) ** 1.6                    # the same curve as the made-up sounds
        out = array.array("h", (int(v * scale) for v in data))
        if sys.byteorder == "big":
            out.byteswap()
        os.makedirs(self.dir, exist_ok=True)
        path = os.path.join(self.dir, f"file_{event}_{step}_{stamp}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(out.tobytes())
        self._drop_others(key, 2)
        self.files[key] = path
        return path

    # ---------- Playing (files are prepared in the background) ----------
    def _job(self, event, idx, volume):
        """What playing this event needs: (cache key, function that makes the WAV file and
        returns its path). The key says whether the file exists already (self.files).

        A sound file that can't be used (e.g. a 32-bit float WAV dropped into the sounds
        folder) falls back to the made-up sound, and is remembered in self.bad_files (by its
        version, _stamp) so it is not read again on every click."""
        step = max(5, int(round(volume / 5.0)) * 5)
        kind = SOUND_EVENTS[event][2]
        made_up = ((kind, idx, step), lambda: self._path(kind, idx, volume))
        src = self.file_for(event)
        if src is None:
            return made_up
        try:
            stamp = self._stamp(src)
        except OSError:
            return made_up                       # gone just now: the made-up sound instead
        if (src, stamp) in self.bad_files:
            return made_up

        def build():
            """Converts the file; if that fails, remembers it and makes the made-up sound."""
            try:
                return self._file_wav(event, src, volume)
            except (ValueError, OSError):
                self.bad_files.add((src, stamp))
                return self._path(kind, idx, volume)
        return ("file", event, src, stamp, step), build

    def _ready(self, key):
        """The path of an already written WAV file for this cache key, or None."""
        path = self.files.get(key)
        return path if path and os.path.exists(path) else None

    def _start_worker(self):
        """Starts the one background thread that writes WAV files (once, when first needed).

        Making a WAV file can take a moment - up to about half a second for a long file of
        yours - and must never freeze the window, so it happens here. The thread takes jobs
        from self.jobs one by one: (priority, order, function, number of the request or None,
        latest time to play it). The lock makes sure two threads calling this at the same
        moment (the warm-up thread and the window) still start only one. daemon=True: it does
        not keep Python running when the app closes.
        """
        with self.worker_lock:
            if self.worker is None:
                self.worker = threading.Thread(target=self._work, daemon=True)
                self.worker.start()

    def _work(self):
        """The body of the background thread (see _start_worker)."""
        while True:
            _prio, _order, build, seq, deadline = self.jobs.get()
            try:
                path = build()
                # Play it only if it is still the newest sound asked for and not too late: a
                # sound that comes long after its click would be confusing.
                if seq is not None and seq == self.seq and time.time() < deadline:
                    self._play_file(path)
            except Exception:
                pass                             # a broken file stays silent
            finally:
                self.jobs.task_done()

    def _play_file(self, path):
        """Hands a WAV file to winsound (any thread may call it)."""
        ws = self.winsound
        # (winsound cannot play from memory asynchronously, so it plays a file)
        # Flags (combined with |): SND_FILENAME = the argument is a file path; SND_ASYNC =
        # start playing and return at once (this also stops the sound that was playing
        # before); SND_NODEFAULT = if the file cannot be played, stay silent instead of
        # playing the Windows default "ding".
        ws.PlaySound(path, ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_NODEFAULT)

    def play(self, event, idx=0, preview=False):
        """Plays one sound and returns at once (it never waits for anything).

        event is a key of SOUND_EVENTS ("roll_tick", "won", "lost", ...); idx is the tick
        pitch 0..11 (only for roll ticks). Called from the main thread by game.py, lists.py
        and settings.py. Does nothing when the sound is switched off (main switch, its group
        or the event itself), unavailable or at volume 0. preview=True (the play buttons in
        Settings) plays it even when it is switched off, so you can hear what you mute.
        If the WAV file for this volume is ready it plays right away; otherwise the
        background thread makes it and plays it then (prepare() makes them ahead of time,
        so this is rare). Any error is swallowed: a sound must never break the app.
        """
        if event not in SOUND_EVENTS:
            return
        if not self.available or not (preview or self.is_on(event)):
            return
        volume = self.event_volume(event)
        if volume <= 0:
            return
        try:
            self.seq += 1                        # a newer request replaces an older one
            key, build = self._job(event, idx, volume)
            path = self._ready(key)
            if path is not None:
                self._play_file(path)
            else:
                self._start_worker()
                # A click should sound within a second; a preview in Settings may take
                # longer (a long file of yours is being converted the first time).
                self.jobs.put((0, next(self.order), build, self.seq,
                               time.time() + (4.0 if preview else 1.0)))
        except Exception:
            pass

    def prepare(self):
        """Makes the WAV files of every sound at its current volume in the background, so
        the next play() finds them ready. Called after start-up (warmup), after a file was
        chosen and when a volume slider is let go. Already made files are skipped."""
        if not self.available:
            return
        self._start_worker()
        for event in SOUND_EVENTS:
            volume = self.event_volume(event)
            if volume <= 0:
                continue
            for idx in (range(12) if event == "roll_tick" else (0,)):
                key, build = self._job(event, idx, volume)
                if self._ready(key) is None:
                    self.jobs.put((1, next(self.order), build, None, 0.0))
                if self.file_for(event) is not None:
                    break                        # a file is the same for every tick pitch

    def wait_idle(self, timeout=10.0):
        """Waits until the background thread has made every file asked for (for tests)."""
        end = time.time() + timeout
        while self.jobs.unfinished_tasks and time.time() < end:
            time.sleep(0.01)

    def reset_settings(self):
        """"Reset to Defaults" in Settings: every group on at 100 %, nothing muted. The main
        switch and volume stay as they are."""
        self.group_on = {g: True for g, _ in SOUND_GROUPS}
        self.group_volume = {g: 100 for g, _ in SOUND_GROUPS}
        self.muted = set()
