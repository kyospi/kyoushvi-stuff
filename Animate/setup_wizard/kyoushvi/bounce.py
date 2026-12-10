# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Beat Bounce: one click makes the character groove to the beat (F2.7).

From Kyoushvi's reference video: the upper body dips on every beat, sways side to side once every two
beats, and the head tilts with the sway, a little behind the body. The bounce goes into its own action on
an NLA layer ("Animate Bounce") that combines with the rig's own animation, so poses, walks, idles and
keyframes stay untouched; Strength is the layer's influence, Clear removes the layer.
With Chest Bounce on, the chest bounces on every dip in the same layer: a spring driven by this bounce's own
body motion (chest_bounce.beat_samples), so it bounces alike after every dip, stays on the beat and follows
Strength and Clear. Its keys are made again when Strength changes, so what is seen eases into the chest's
limit at any Strength (the layer's influence alone would only scale it).
With a song in the timeline (Lipsync puts one there) the tempo and the beats are read from it.
Side (X) and Up-down (Y) (R6, Kyoushvi 21 Nov 2026: "kapan harus ada gerakan ke kanan/kiri, kapan hanya memantul
atas bawah saja"): two keyable values on the torso control (0-2, 1 = the style as it is) scale the dance's
left-right part (sway, side shift, hips/chest/head tilting aside) and its up-down part (dip, nod, lean, shoulders)
on every key; Make / Update Dance reads them frame by frame, the chest and the legs follow. Spec:
docs/kyoushvi/specs/R6-dance-xy.md.
Spec: docs/kyoushvi/specs/F2.7.md.

Per character (S1-31, audit MOTION-V5, MOTION-V1):
- Strength belongs to one character: the slider shows and changes the picked character's dance only (it is a
  per-character setting, rig_settings), and the strength the layer was given is in the dance's record on the rig.
  While the slider is dragged only the layer's influence follows; the chest keys are made again once, after the
  drag ends (a timer), so dragging stays smooth.
- Legs: the dips lower the body, so legs in FK would be carried down and the feet would sink into the floor. FK legs
  stay FK: the layer turns their thigh, shin and foot on every dip so the feet stay where they are (measured, the
  pose's knees kept; B-27, 21 Nov 2026). Until then they were switched to IK, which bent Kyoushvi's sitting Elyms'
  knees sideways (her rig's IK knee does not bend like its FK one). Clear removes the turns with the layer; a dance
  made the old way still gives its IK switch back on Clear.
"""
import json
import math
import os
import random
import re
import time

import bpy
import numpy as np
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import activity, bake, character, jobs, keyops, reference, registry, rig_settings, timebase
from setup_wizard.kyoushvi import walk_generator as walk

FEATURE = "dance"                  # the dance's own keys in the rig's action (the legs' IK switch), in the key ledger
TRACK = "Animate Bounce"
_TAG = "ky_bounce"                 # on the rig: what was made (JSON)
_SETTLE = 0.25                     # s after the last Strength change before the chest keys are made again
DEFER = None                       # None: wait for the drag to end only with a window; True / False forces it (tests)
# how often the chest keys were made again; how often the arms read the rig, and how often a fit was refused (tests)
STATS = {"chest_rebuilds": 0, "arm_reads": 0, "arm_fit_refused": 0}
_pending = {}                      # rig name -> (strength, time.monotonic() when its chest keys are due)
# Rigify FK leg controls the dance turns so FK feet stay where they are while the body dips (B-27)
_LEG_CHAIN = ("thigh_fk", "shin_fk", "foot_fk")
_SIDE_AXIS = Vector((1.0, 0.0, 0.0))
_FRONT_AXIS = Vector((0.0, 1.0, 0.0))
_KEYS_PER_BEAT = 6
STYLES = {  # bob / sway: share of the hip height; angles in degrees; lag in beats; sharp: how short the dip is
    "GROOVE": dict(bob=0.024, sway=0.016, hips=3.0, chest=3.5, head=9.0, nod=5.0, shoulder=3.0, lag=0.12, sharp=1.5),
    "HYPE": dict(bob=0.038, sway=0.008, hips=2.0, chest=2.0, head=4.0, nod=9.0, shoulder=6.0, lag=0.08, sharp=2.5),
    "CHILL": dict(bob=0.009, sway=0.020, hips=3.5, chest=3.5, head=6.0, nod=3.0, shoulder=2.0, lag=0.18, sharp=1.0),
    # Second reference video (16 Nov 2026): on every beat the head dips, nods and tilts to the same side while
    # the chest leans in, then pops back up (measured: head bob every ~14 frames at 30 fps, tilt with each bob).
    # head_beat / side_beat: tilt and shift toward one side on every beat; lean: chest forward on the beat.
    "BOP": dict(bob=0.022, sway=0.004, hips=1.0, chest=1.0, head=2.0, nod=10.0, shoulder=5.0, lag=0.10, sharp=2.2,
                head_beat=9.0, lean=4.0, side_beat=0.008),
    "SWAY": dict(bob=0.006, sway=0.024, hips=4.0, chest=5.0, head=8.0, nod=2.0, shoulder=2.0, lag=0.15, sharp=1.0),
    "NOD": dict(bob=0.006, sway=0.0, hips=0.0, chest=1.0, head=1.5, nod=7.0, shoulder=1.5, lag=0.08, sharp=1.8,
                lean=1.5),
}
_UNSCALED = ("lag", "sharp", "side")   # style values that are not sizes (side: +1 or -1, from Flip)
CONTROLS = ("torso", "hips", "chest", "head", "shoulder.L", "shoulder.R")
_MIN_BPM, _MAX_BPM = 70.0, 180.0
_HEADROOM = 2.0          # the layer is written this big; Strength 0..2 is its influence 0..1 (NLA caps at 1)
_ONSET_LAG = 0.032       # s from the middle of the analysis window to the hit (measured on synthetic kicks)
BAR = 4                  # beats in a bar (dance songs are in 4/4)
_DOWNBEAT_EDGE = 1.15    # a bar's first beat is the strongest one only when its hits are this much above the others'
# Phrasing (Q-02): at Phrasing 1 each beat of a bar gets this relative accent (_ACCENT_BOB keeps downbeat peak near
# baseline so sitting FK legs at Strength 2 and chest limits stay safe while downbeats still dip ~17-40% deeper than
# weak beats), and every style size in _VARIED changes from bar to bar by up to _VARY (smoothly, deterministically).
_ACCENT = (0.24, 0.0, 0.08, 0.0)
_ACCENT_BOB = (-0.04, -0.34, -0.14, -0.34)
_VARY = 0.18
_VARIED = ("sway", "hips", "chest", "head", "nod", "head_beat", "lean", "side_beat", "shoulder")
_SEED = "animate-dance"  # the bars' variation comes from this seed and the bar's number: the same dance every Make
PHRASING_DEFAULT, BLEND_DEFAULT = 0.5, 0.5     # Phrasing; Blend In / Out in seconds (D-6)
# Arms (Q-02b): unposed A-pose arms are lowered to hang this far out from straight down (the Walk's bodies use 8 and
# 13 degrees), when they rest at least _ARM_POSE_EDGE further out; the hands trail the body's sideways move by
# _HAND_LAG beats with _HAND_TRAIL of it, so they sway a little behind the body.
_ARM_HANG = math.radians(12.0)
_ARM_POSE_EDGE = math.radians(10.0)
_HAND_TRAIL, _HAND_LAG = 0.6, 0.2
_ARM_SWITCH = "upper_arm_parent"   # the Rigify arm's IK/FK switch bone (IK_FK: 0 = IK, 1 = FK; pole_vector)
_MAX_TURN = math.radians(170.0)    # NLA COMBINE wraps quaternion keys past 180 deg (measured in Blender 5.2)
# A still rig's shoulders with the dance on are read on _FIT_FRAMES + _CHECK_FRAMES keys and worked out for the
# others (_predict_moved; 25 unknowns per point). Measured on Hero, Changli, Yvonne, Nanally (Groove, Strength 1
# and 2, 12 s): 0.002-0.23 mm off on every key. A fit is used only when the checked keys agree within
# _FIT_TOLERANCE (D-5: keys within 0.5 mm are the same motion); else every key is read.
_FIT_FRAMES, _CHECK_FRAMES, _FIT_TOLERANCE = 40, 10, 0.0005
_FIT_BODY = ("torso", "hips", "chest")


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def _in_bone_space(bone, rig_quaternion):
    rest = bone.bone.matrix_local.to_quaternion()
    return rest.inverted() @ rig_quaternion @ rest


def _local_offset(bone, rig_vector):
    return bone.bone.matrix_local.to_3x3().inverted() @ rig_vector


# ---------------------------------------------------------------- the beat
def sound_strip(scene):
    """The sound Dance reads its beat from, or None. The Song slot's strip when it plays (Q-02, PRODUCT-04: a vocal
    stem or the reference video's sound on a lower channel never wins over the song). Without a playing song: the
    first sound in the timeline that plays, the reference video's sound only when nothing else plays."""
    from setup_wizard.kyoushvi import song
    slot = song.strip(scene)
    if slot is not None and slot.type == "SOUND" and not slot.mute and slot.sound is not None:
        return slot
    editor = scene.sequence_editor
    strips = [s for s in (editor.strips_all if editor else []) if s.type == "SOUND" and not s.mute and s.sound]
    songs = [s for s in strips if s.name != reference.SOUND_STRIP]
    return min(songs or strips, key=lambda s: (s.channel, s.frame_start)) if strips else None


_LOW_HZ = 250.0   # kick drum and bass: where the beat is, rather than on hi-hats between beats


def onset_envelope(mono, rate, hop=256, size=1024):
    """Spectral flux of the audio: how much new sound starts in each hop, over all frequencies and below
    _LOW_HZ. Returns (envelope, low envelope, frames per second)."""
    count = max(0, (len(mono) - size) // hop)
    if count < 8:
        return np.zeros(0, dtype=np.float32), np.zeros(0, dtype=np.float32), rate / hop
    window = np.hanning(size).astype(np.float32)
    low_bins = max(2, int(_LOW_HZ * size / rate))
    previous = None
    envelope = np.zeros(count, dtype=np.float32)
    low = np.zeros(count, dtype=np.float32)
    for start in range(0, count, 2048):                     # in chunks: a long song stays small in memory
        index = np.arange(start, min(count, start + 2048))
        frames = np.stack([mono[i * hop:i * hop + size] for i in index]).astype(np.float32) * window
        spectrum = np.log1p(100.0 * np.abs(np.fft.rfft(frames, axis=1)))
        if previous is not None:
            spectrum = np.vstack([previous, spectrum])
        rise = np.maximum(np.diff(spectrum, axis=0), 0.0)
        flux, low_flux = rise.sum(axis=1), rise[:, :low_bins].sum(axis=1)
        if previous is None:
            flux, low_flux = np.concatenate([[0.0], flux]), np.concatenate([[0.0], low_flux])
        envelope[index], low[index] = flux, low_flux
        previous = spectrum[-1:]

    def detrend(signal):
        return np.maximum(signal - np.convolve(signal, np.ones(16) / 16.0, mode="same"), 0.0)
    return detrend(envelope), detrend(low), rate / hop


def _comb(envelope, period, offset):
    positions = np.arange(offset, len(envelope) - 1, period)
    low = positions.astype(int)
    frac = positions - low
    return float(((1.0 - frac) * envelope[low] + frac * envelope[low + 1]).sum())


def detect_beats(path):
    """(bpm, time of the first beat in seconds) of an audio file."""
    return detect_bar(path)[:2]


def _downbeat(mono, rate, first, period_sec):
    """Which of the first BAR beats starts a bar (0 .. BAR - 1): the one whose kick / bass hits carry the most
    linear energy over the whole song (log spectral flux compresses 2x loudness down to ~1.1x, so we measure linear
    low-frequency FFT energy around each beat, falling back to full-band RMS when there is little bass). 0 when no
    beat stands out by _DOWNBEAT_EDGE (equal kicks: the first beat found starts the bars)."""
    if period_sec <= 0.0:
        return 0
    window_pre, window_post = int(0.015 * rate), int(0.080 * rate)
    times = np.arange(first, len(mono) / rate - 0.08, period_sec)
    if len(times) < 2 * BAR:
        return 0
    low_hits, all_hits = [], []
    for t in times:
        center = int(t * rate)
        chunk = mono[max(0, center - window_pre):center + window_post]
        if len(chunk) < 16:
            low_hits.append(0.0)
            all_hits.append(0.0)
            continue
        spec = np.abs(np.fft.rfft(chunk))
        low_bins = max(2, int(_LOW_HZ * len(chunk) / rate))
        low_hits.append(float(np.sqrt(np.mean(spec[1:low_bins] ** 2))) if low_bins > 1 else 0.0)
        all_hits.append(float(np.sqrt(np.mean(chunk ** 2))))
    low_arr, all_arr = np.array(low_hits), np.array(all_hits)
    win = max(window_pre + window_post, 1)
    hits = low_arr if low_arr.sum() > 0.05 * (all_arr.sum() * math.sqrt(win) + 1e-12) else all_arr
    sums = [float(hits[index::BAR].mean()) for index in range(BAR)]
    best = max(range(BAR), key=lambda index: sums[index])
    rest = [value for index, value in enumerate(sums) if index != best]
    if sums[best] <= 0.0 or sums[best] < _DOWNBEAT_EDGE * max(rest):
        return 0
    return best


def detect_bar(path):
    """(bpm, time of the first beat in seconds, index 0 .. BAR - 1 of the beat that starts the bars) of an audio
    file."""
    from setup_wizard.kyoushvi import lipsync
    mono = lipsync._load(path)
    envelope, low, frame_rate = onset_envelope(mono, lipsync._RATE)
    if len(envelope) < frame_rate * 4 or not envelope.any():
        raise ValueError("the audio is too short or silent to find a beat")
    centred = envelope - envelope.mean()
    spectrum = np.fft.rfft(centred, 2 * len(centred))
    correlation = np.fft.irfft(spectrum * np.conj(spectrum))[:len(centred)]
    best, best_score = None, -1.0
    for lag in range(int(frame_rate * 60.0 / _MAX_BPM), int(frame_rate * 60.0 / _MIN_BPM) + 1):
        bpm = 60.0 * frame_rate / lag
        prior = math.exp(-0.5 * (math.log2(bpm / 120.0) / 0.6) ** 2)
        score = correlation[lag] * prior
        if score > best_score:
            best, best_score = lag, score
    # refine the period over the whole song with a comb of beats, then find where the beats fall
    candidates = np.linspace(best * 0.97, best * 1.03, 121)
    period = max(candidates, key=lambda p: max(_comb(envelope, p, o) for o in np.linspace(0, p, 24, endpoint=False)))
    # Beats are placed on the kick / bass when the song has them (a vocal-only file has little there).
    placing = low if low.sum() > 0.05 * envelope.sum() else envelope
    offsets = np.linspace(0.0, period, int(period * 4), endpoint=False)
    offset = max(offsets, key=lambda o: _comb(placing, period, o))
    first = (offset * 256 + 1024 / 2.0) / lipsync._RATE + _ONSET_LAG
    bpm = 60.0 * frame_rate / period
    return bpm, first, _downbeat(mono, lipsync._RATE, first, 60.0 / bpm)


_CACHE = {}


def beat_grid(scene):
    """(frames per beat, frame of a beat, bpm, where it came from) for the scene. The beat given is a bar's first
    beat (a downbeat): the song's strongest of every BAR beats, or the scene's first frame without a song."""
    fps = scene.render.fps / scene.render.fps_base
    strip = sound_strip(scene) if scene.ky_bounce_follow else None
    if strip is not None:
        path = bpy.path.abspath(strip.sound.filepath)
        key = (path, os.path.getmtime(path) if os.path.isfile(path) else 0)
        if key not in _CACHE:
            _CACHE[key] = detect_bar(path)
        bpm, first, downbeat = _CACHE[key]
        return (fps * 60.0 / bpm, strip.frame_start + (first + downbeat * 60.0 / bpm) * fps, bpm,
                os.path.basename(path))
    bpm = scene.ky_bounce_bpm
    return fps * 60.0 / bpm, float(scene.frame_start), bpm, ""


# ---------------------------------------------------------------- the motion
def _dip(phase, sharp):
    """1 on the beat (integer phase), 0 half-way between beats."""
    return (0.5 + 0.5 * math.cos(2.0 * math.pi * phase)) ** sharp


def _smooth01(u):
    return 0.0 if u <= 0.0 else 1.0 if u >= 1.0 else u * u * (3.0 - 2.0 * u)


class Phrase:
    """How big the dance is at each beat and bar (Q-02c, audit MOTION-05): the dance's sizes are 1 without it.

    - Accent: the bar's first beat (the downbeat, `beat` is one) dips and nods deeper, its third beat a little.
    - Variation: every size of the style (sway, hips, chest, head, nod, ...) changes from bar to bar by up to
      `amount` x _VARY, seeded by the bar's number (the same dance on every Make, the chest's rebuild included) and
      blended smoothly over each bar, so no two bars move the same and nothing jumps.
    - Blend in / out: the dance grows from still over `blend_in` frames after `start` and settles over `blend_out`
      frames before `end`. It is written into the layer's keys: Blender ignores an NLA strip's own blend in / out
      while its influence is animated, and the influence is the dance's Strength.
    What happens on a beat (the dip, the nod, Bop's tilt) takes the size of its own beat, changed only half-way
    between beats where it is zero: every dip stays exactly on its beat. The sway and the shoulders change
    smoothly."""

    def __init__(self, beat, period, amount=0.0, start=None, end=None, blend_in=0.0, blend_out=0.0):
        self.beat, self.period, self.amount = float(beat), float(period), float(amount)
        self.start, self.end = start, end
        self.blend_in, self.blend_out = max(0.0, float(blend_in)), max(0.0, float(blend_out))
        self._bars = {}

    @classmethod
    def of(cls, data):
        """A Phrase from its record (as_dict), None for a dance made before Q-02."""
        if not data:
            return None
        return cls(data["beat"], data["period"], data.get("amount", 0.0), data.get("start"), data.get("end"),
                   data.get("blend_in", 0.0), data.get("blend_out", 0.0))

    def as_dict(self):
        return {"beat": self.beat, "period": self.period, "amount": self.amount, "start": self.start,
                "end": self.end, "blend_in": self.blend_in, "blend_out": self.blend_out}

    def _bar(self, bar):
        if bar not in self._bars:
            chance = random.Random("%s:%d" % (_SEED, bar))
            self._bars[bar] = {key: chance.uniform(-1.0, 1.0) for key in _VARIED}
        return self._bars[bar]

    def vary(self, key, phase):
        """The size of `key` at `phase` (beats from the downbeat `beat`) from the bars' variation."""
        if self.amount <= 0.0 or key not in _VARIED:
            return 1.0
        place = phase / BAR
        bar = math.floor(place)
        blend = _smooth01(place - bar)
        value = self._bar(bar)[key] * (1.0 - blend) + self._bar(bar + 1)[key] * blend
        return 1.0 + self.amount * _VARY * value

    def fade(self, frame):
        """0..1: the blend in after `start` and the blend out before `end`."""
        out = 1.0
        if self.blend_in > 0.0 and self.start is not None:
            out *= _smooth01((frame - self.start) / self.blend_in)
        if self.blend_out > 0.0 and self.end is not None:
            out *= _smooth01((self.end - frame) / self.blend_out)
        return out

    def on_beat(self, key, index):
        """The size of what happens on beat `index` (beats from the downbeat, a whole number), before fade."""
        table = _ACCENT_BOB if key == "bob" else _ACCENT
        accent = 1.0 + self.amount * table[int(index) % BAR]
        return accent * self.vary(key, float(index))

    def beat_scale(self, frame, half=False):
        """Normalized downbeat/weak-beat scale in (0..1] for the chest bounce: 1.0 on downbeats (never exceeding the
        chest safety limit), gentler on weak beats, flat around each beat peak so spring timing stays locked."""
        if self.amount <= 0.0:
            return 1.0
        beats_per_dip = 2.0 if half else 1.0
        p = (frame - self.beat) / (self.period * beats_per_dip)
        k = math.floor(p)
        t = _smooth01((p - k - 0.35) / 0.30)
        top = 1.0 + self.amount * max(_ACCENT_BOB)
        s0 = self.on_beat("bob", k * beats_per_dip) / top
        s1 = self.on_beat("bob", (k + 1) * beats_per_dip) / top
        return s0 * (1.0 - t) + s1 * t

    def between(self, key, phase):
        """The size of a smooth part (sway, shoulders) at `phase`, before fade."""
        return self.vary(key, phase)


def _pose_at(phase, style, half, scale=1.0, x=1.0, y=1.0, phrase=None, apply_fade=True):
    """Offsets of each control at a phase (in beats from a downbeat). `x` / `y`: Side (X) and Up-down (Y), the
    share of the left-right and of the up-down movement (R6). `phrase`: the accent, the bars' variation and the
    blend in / out (Phrase); None: every bar the same (a dance made before Q-02). `apply_fade=False` keeps the
    steady-state drive for the chest spring pre-roll before the strip blend-in/out scales its keys."""
    s = {key: value * scale if key not in _UNSCALED else value for key, value in style.items()}
    get = lambda key: s.get(key, 0.0)               # noqa: E731  newer style keys are optional
    lag, side = s["lag"], s.get("side", 1.0)
    beats_per_dip = 2.0 if half else 1.0
    bob_phase = phase / beats_per_dip
    # Blend in / out evaluated at this exact frame so the dance starts and ends at exactly 0 offset
    fade = 1.0 if (phrase is None or not apply_fade) else phrase.fade(phrase.beat + phase * phrase.period)

    def size(key, p):           # a smooth part at phase p (beats)
        return fade if phrase is None else phrase.between(key, p) * fade

    def hit(key, p):            # 1 on the beat; p in dips (bob phase), the size of the dip it belongs to
        dip = _dip(p, s["sharp"])
        return dip * fade if phrase is None else dip * phrase.on_beat(key, round(p) * beats_per_dip) * fade

    def sway(key, p):           # one way on even beats, the other on odd
        return side * math.cos(math.pi * p) * size(key, p)
    if phrase is None:          # exactly the numbers of a dance made before Q-02 (its chest is made again alike)
        lean = math.radians(0.4 * get("nod") + get("lean")) * hit("nod", bob_phase - lag / 2.0)
    else:
        lean = (math.radians(0.4 * get("nod")) * hit("nod", bob_phase - lag / 2.0)
                + math.radians(get("lean")) * hit("lean", bob_phase - lag / 2.0))
    out = {
        "torso": (Vector((x * (get("sway") * sway("sway", phase)
                               + side * get("side_beat") * hit("side_beat", bob_phase - lag / 2.0)), 0.0,
                          -y * s["bob"] * hit("bob", bob_phase))), None),
        "hips": (None, Quaternion(_FRONT_AXIS, x * math.radians(get("hips")) * sway("hips", phase))),
        "chest": (None, Quaternion(_FRONT_AXIS, -x * math.radians(get("chest")) * sway("chest", phase - lag)) @
                  Quaternion(_SIDE_AXIS, y * lean)),
        "head": (None, Quaternion(_FRONT_AXIS, x * (math.radians(get("head")) * sway("head", phase - 2.0 * lag)
                                                    + side * math.radians(get("head_beat"))
                                                    * hit("head_beat", bob_phase - lag))) @
                 Quaternion(_SIDE_AXIS, y * math.radians(get("nod")) * hit("nod", bob_phase - lag))),
    }
    for side, sign in (("L", -1.0), ("R", 1.0)):
        lift = (y * math.radians(s["shoulder"]) * (1.0 - _dip(bob_phase - lag, s["sharp"])) * sign
                * size("shoulder", phase - lag))
        out["shoulder." + side] = (None, Quaternion(_FRONT_AXIS, lift))
    return out


AXES = (("ky_dance_x", "Side (X)", "How much the dance moves left and right (hips sway, the body shifts, chest and "
          "head tilt aside). 0 = only up and down, 1 = the style as it is, 2 = twice. Key it to change it over time, "
          "then click Update Dance"),
        ("ky_dance_y", "Up-down (Y)", "How much the dance bounces up and down (the body dips, nods, the shoulders "
         "lift). 0 = only left and right, 1 = the style as it is, 2 = twice. Key it to change it over time, then "
         "click Update Dance"))


def axes_owner(rig):
    """Where Side (X) and Up-down (Y) live: the torso control (a key on the rig object would show with every bone in
    the Dope Sheet, as the face sliders taught), or the rig on a rig without one."""
    if rig is None or getattr(rig, "pose", None) is None:
        return rig
    return rig.pose.bones.get("torso") or rig


def has_axes(rig):
    owner = axes_owner(rig)
    return owner is not None and all(prop in owner for prop, _label, _tip in AXES)


def ensure_axes(rig):
    """Give the character its Side (X) and Up-down (Y) (1 each) when it has none. Returns True when made."""
    owner = axes_owner(rig)
    made = False
    for prop, _label, tip in AXES:
        if prop not in owner:
            owner[prop] = 1.0
            owner.id_properties_ui(prop).update(min=0.0, max=2.0, soft_min=0.0, soft_max=2.0, default=1.0,
                                                description=tip, step=10, precision=2)
            made = True
    if made:
        rig.update_tag()
    return made


def axis_path(rig, prop):
    owner = axes_owner(rig)
    return owner.path_from_id('["%s"]' % prop) if owner is not rig else '["%s"]' % prop


def axes_at(rig, frame):
    """(Side, Up-down) at a (fractional) frame: from their keys in the rig's action, else their values; 1 without."""
    if not has_axes(rig):
        return 1.0, 1.0
    return tuple(max(0.0, walk.value_at(rig, axis_path(rig, prop), 0, frame)) for prop, _label, _tip in AXES)


def axes_fingerprint(rig):
    """What Side / Up-down say for a dance's settings (results): None while both are a plain 1, so a dance made
    before R6 does not ask for Update."""
    if not has_axes(rig):
        return None
    parts = []
    for prop, _label, _tip in AXES:
        curve = keyops.find_fcurve(rig, axis_path(rig, prop), 0)
        if curve is not None and len(curve.keyframe_points):
            parts.append([[round(p.co.x, 3), round(p.co.y, 4), p.interpolation] for p in curve.keyframe_points])
        else:
            value = round(float(axes_owner(rig)[prop]), 4)
            parts.append(None if abs(value - 1.0) < 1e-6 else value)
    return None if parts == [None, None] else json.dumps(parts)


def draw_axes(layout, rig):
    """Side (X) and Up-down (Y) in the Dance box, each with a key button (R6)."""
    column = layout.column(align=True)
    if rig is None or not has_axes(rig):
        row = column.row()
        row.active = False
        row.label(text="Side (X) / Up-down (Y): Make Dance first", icon="INFO")
        return
    owner = axes_owner(rig)
    for prop, label, _tip in AXES:
        row = column.row(align=True)
        row.prop(owner, '["%s"]' % prop, text=label, slider=True)
        row.operator("kyoushvi.key_dance_axis", text="", icon="DECORATE_KEYFRAME").axis = prop


def draw_dance(layout, context):
    """Phrasing and Blend In / Out controls for Motion > Dance > More (Q-02c)."""
    scene = context.scene
    column = layout.column(align=True)
    column.prop(scene, "ky_bounce_phrasing", slider=True)
    column.prop(scene, "ky_bounce_blend_in")
    column.label(text="Blend In: " + timebase.describe(scene.ky_bounce_blend_in, scene), icon="TIME")
    column.prop(scene, "ky_bounce_blend_out")
    column.label(text="Blend Out: " + timebase.describe(scene.ky_bounce_blend_out, scene), icon="TIME")


def _channels(bone):
    rotation = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
        bone.rotation_mode, "rotation_euler")
    return ("location", rotation)


_ROTATIONS = ("rotation_quaternion", "rotation_euler", "rotation_axis_angle")


def _keep_unkeyed_pose(rig, controls, start):
    """A posed control that is not keyed would be replaced by the layered result: key it once, so it stays.

    Returns the record of those keys ({"frame", "action", "channels"}), so Clear can take them out again and give
    the channels the exact values they had (merged review #6): per channel the bone, the channel, its values, which
    of its curves the key created, and for a rotation the bone's other rotation values too. "action" is the name of
    the rig action Make created for them (None when the rig already had one)."""
    animation = rig.animation_data
    keyed = _keyed_paths(rig)
    wanted = []
    for bone in controls:
        moved = {"location": bone.location.length > 1e-6,
                 _channels(bone)[1]: bone.matrix_basis.to_quaternion().angle > 1e-6}
        wanted += [(bone, channel) for channel, posed in moved.items()
                   if posed and bone.path_from_id(channel) not in keyed]
    made = None
    if wanted and animation.action is None:
        animation.action = bpy.data.actions.new(rig.name + "Action")
        made = animation.action.name
    channels = []
    for bone, channel in wanted:
        path = bone.path_from_id(channel)
        values = [float(v) for v in getattr(bone, channel)]
        created = [keyops.find_fcurve(rig, path, index) is None for index in range(len(values))]
        basis = {name: [float(v) for v in getattr(bone, name)] for name in _ROTATIONS} if channel in _ROTATIONS \
            else {channel: values}
        bone.keyframe_insert(channel, frame=start, group=bone.name)
        channels.append({"bone": bone.name, "channel": channel, "values": values, "created": created,
                         "basis": basis})
    return {"frame": float(start), "action": made, "channels": channels}


def _lone_key(curve, frame, value):
    """True when `curve` still holds only the one kept-pose key Make wrote: at `frame`, with `value`, no modifier."""
    points = curve.keyframe_points
    if len(points) != 1 or len(curve.modifiers):
        return False
    x, y = points[0].co
    return abs(x - frame) < keyops.FRAME_EPS and abs(y - value) <= 1e-6 * max(1.0, abs(value))


def _kept_plan(rig, kept):
    """[(bone, entry, data_path, curves)] of the kept-pose channels (record["kept"]) whose curves still hold only
    the key Make wrote. Changes nothing."""
    if not kept or not kept.get("channels"):
        return []
    frame = float(kept.get("frame", 0.0))
    plan = []
    for entry in kept["channels"]:
        bone = rig.pose.bones.get(entry.get("bone", ""))
        channel, values = entry.get("channel"), entry.get("values") or []
        if bone is None or channel not in ("location",) + _ROTATIONS or not values:
            continue
        path = bone.path_from_id(channel)
        curves = [keyops.find_fcurve(rig, path, index) for index in range(len(values))]
        if all(curve is not None and _lone_key(curve, frame, value) for curve, value in zip(curves, values)):
            plan.append((bone, entry, path, curves))
    return plan


def kept_pose_keys(rig):
    """How many kept-pose keys Clear Dance takes out of the rig's own action now (its confirm dialog counts them)."""
    record = json.loads(rig.get(_TAG, "{}"))
    return sum(len(curves) for _bone, _entry, _path, curves in _kept_plan(rig, record.get("kept")))


def _drop_kept(rig, kept):
    """Take the kept-pose keys of a dance (record["kept"]) out of the rig's own action again, when they are still
    exactly what Make wrote; a channel the user keyed, edited or gave a modifier since is theirs and stays. A curve
    the key created goes with it, a curve that was already there (empty) keeps its other state. The action Make
    created goes too once nothing is left in it. Returns [(bone, entry)] of the channels whose keys went."""
    dropped, doomed = [], set()
    for bone, entry, path, curves in _kept_plan(rig, kept):
        created = list(entry.get("created") or []) + [False] * len(curves)
        for index, curve in enumerate(curves):
            if created[index]:
                doomed.add((path, index))
            else:
                curve.keyframe_points.remove(curve.keyframe_points[0])
        dropped.append((bone, entry))
    if doomed:
        keyops.remove_fcurves(rig, lambda curve: (curve.data_path, curve.array_index) in doomed)
    animation = rig.animation_data
    action = animation.action if animation is not None else None
    if dropped and action is not None and kept.get("action") == action.name and not any(
            len(bag.fcurves) for layer in action.layers for strip in layer.strips for bag in strip.channelbags):
        animation.action = None
        if action.users == 0:
            bpy.data.actions.remove(action)
    return dropped


def _put_kept_back(dropped):
    """The channels whose kept-pose keys went get the values they had before the dance (nothing animates them)."""
    for bone, entry in dropped:
        for name, values in (entry.get("basis") or {entry["channel"]: entry["values"]}).items():
            if name in ("location",) + _ROTATIONS and len(values) == len(getattr(bone, name)):
                setattr(bone, name, values)


def _fcurves_of(rig):
    from setup_wizard.kyoushvi.anim_utils import action_fcurves
    return action_fcurves(rig)


def _keyed_paths(rig):
    """Data paths the rig's own action really animates. A curve left empty (a Clear removes keys, not curves)
    animates nothing: the channel keeps whatever value it was last given."""
    return {c.data_path for c in _fcurves_of(rig) if len(c.keyframe_points)}


def _body_motion(rig, swing):
    """body(frame, points) for chest_bounce.beat_samples: how the bounce at Strength 1 moves rig-space points of
    the upper body at a (fractional) frame: the torso's dip and sway, and the chest control's turn about its
    head."""
    style, half, height = swing["style"], swing["half"], swing["height"]
    beat, period = swing["beat"], swing["period"]
    chest = rig.pose.bones.get("chest")
    pivot = chest.bone.head_local.copy() if chest is not None else None
    axes = swing.get("axes")          # [[frame, x, y], ...] when Side / Up-down were not 1 (R6)
    if axes:
        times, xs, ys = (np.array([row[i] for row in axes], dtype=float) for i in range(3))

    def body(frame, points):
        x, y = (float(np.interp(frame, times, xs)), float(np.interp(frame, times, ys))) if axes else (1.0, 1.0)
        # Drive the chest spring with the periodic steady-state motion; phrasing accent & strip blend scale its keys
        # afterwards in _chest_keys so every beat keeps exact spring phase timing without pre-roll transients.
        pose = _pose_at((frame - beat) / period, style, half, 1.0, x, y, None)
        offset = pose["torso"][0] * height
        turn = pose["chest"][1] if pivot is not None else None
        if turn is None:
            return [offset.copy() for _point in points]
        return [offset + (turn @ (point - pivot)) - (point - pivot) for point in points]
    return body


def _influence(strength):
    return max(0.0, min(1.0, strength / _HEADROOM))


def _layer_fcurves(action):
    return [c for layer in action.layers for action_strip in layer.strips for bag in action_strip.channelbags
            for c in bag.fcurves]


def _chest_keys(rig, swing, strength):
    """The chest bounce's keys for the layer at a bounce Strength: (samples, seen peak in cm). What is seen is
    the key times the layer's influence, so the keys are made again whenever Strength changes; that keeps Chest
    Strength meaningful and what is seen within the chest's limit at every Strength. A bounce made before the
    chest became a spring (17 Nov 2026) has no "model" 2: its keys stay as they are."""
    from setup_wizard.kyoushvi import chest_bounce
    if swing.get("model") != 2:
        return {}, 0.0
    shown = strength if strength > 0.0 else 1.0     # at 0 nothing is seen: keys for Strength 1, ready for later
    samples, peak = chest_bounce.beat_samples(
        rig, swing["fps"], swing["beat"], swing["period"], swing["first"], swing["last"], _body_motion(rig, swing),
        strength=shown * swing["chest"], influence=_influence(shown),
        key=rig.name + json.dumps(swing, sort_keys=True))
    phrase = Phrase.of(swing.get("phrase"))
    if phrase is not None and (phrase.amount > 0.0 or phrase.blend_in > 0.0 or phrase.blend_out > 0.0) and samples:
        # Apply downbeat/weak-beat phrasing and strip blend-in/out after the spring solves (matching NlaStrip blend
        # while keeping pre-roll steady-state timing and never exceeding the chest safety limit).
        ident = Quaternion()
        half = bool(swing.get("half"))
        faded = {}
        for name, rows in samples.items():
            faded_rows = []
            for frame, loc, rot in rows:
                f = phrase.beat_scale(frame, half) * phrase.fade(frame)
                if f < 1.0 - 1e-9:
                    faded_rows.append((frame, loc * f, ident.slerp(rot, f)))
                else:
                    faded_rows.append((frame, loc, rot))
            faded[name] = faded_rows
        samples = faded
    return samples, (peak if strength > 0.0 else 0.0)


def _rewrite_layer_chest(rig, strip, strength):
    """Make the layer's chest keys again for a new Strength. Returns keys written."""
    from setup_wizard.kyoushvi import chest_bounce
    record = json.loads(rig.get(_TAG, "{}"))
    swing, names = record.get("swing"), record.get("chest") or []
    if not swing or not names or strip.action is None or strength <= 0.0:
        return 0
    samples, _peak = _chest_keys(rig, swing, strength)
    curves = {(c.data_path, c.array_index): c for c in _layer_fcurves(strip.action)}
    written = sum(chest_bounce.rewrite_samples(curves, rig.pose.bones[n], samples[n])
                  for n in names if n in rig.pose.bones and samples.get(n))
    strip.action.update_tag()
    return written


def layer_chest(rig):
    """Names of the chest bones the bounce layer moves ([] when none)."""
    return json.loads(rig.get(_TAG, "{}")).get("chest") or []


def _rest_unkeyed(rig, bones):
    """Channels the rig's own action does not animate keep the bounce's last value: put them back at rest."""
    keyed = _keyed_paths(rig)
    for bone in bones:
        if bone.path_from_id("location") not in keyed:
            bone.location = (0.0, 0.0, 0.0)
        if _channels(bone)[1] not in keyed and bone.path_from_id(_channels(bone)[1]) not in keyed:
            bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            bone.rotation_euler = (0.0, 0.0, 0.0)


def remove_chest(rig):
    """Take the chest out of the bounce layer (the body keeps bouncing). Returns keys removed."""
    names = layer_chest(rig)
    strip = bounce_strip(rig)
    removed = 0
    if names and strip is not None and strip.action is not None:
        paths = {rig.pose.bones[n].path_from_id(p) for n in names if n in rig.pose.bones
                 for p in ("location", "rotation_quaternion", "rotation_euler")}
        for layer in strip.action.layers:
            for action_strip in layer.strips:
                for bag in action_strip.channelbags:
                    for curve in [c for c in bag.fcurves if c.data_path in paths]:
                        removed += len(curve.keyframe_points)
                        bag.fcurves.remove(curve)
    record = json.loads(rig.get(_TAG, "{}"))
    if record:
        record["chest"] = []
        record.pop("swing", None)
        rig[_TAG] = json.dumps(record)
    _rest_unkeyed(rig, [rig.pose.bones[n] for n in names if n in rig.pose.bones])
    return removed


# ---------------------------------------------------------------- the legs (MOTION-V1, B-27)
def leg_plan(rig, start, end):
    """The legs in FK somewhere in [start, end] [(side, switch path)]: the dance keeps their feet where they are
    (_leg_rows). [] when both legs are IK there (IK feet stay put by themselves). Raises ValueError (with what to
    do) when an FK leg has no Rigify FK controls to turn."""
    plan = []
    bones = rig.pose.bones
    for name, path, _share in walk.legs_in_fk(rig, start, end):
        side = name.rsplit(".", 1)[-1]
        needed = [n + "." + side for n in _LEG_CHAIN] + ["ORG-%s.%s" % (n, side) for n in ("thigh", "shin", "foot")]
        if any(n not in bones for n in needed):
            raise ValueError("The %s leg is in FK and has no Rigify leg controls, so the dips would push the foot "
                             "into the floor. Switch the leg to IK first" % ("left" if side == "L" else "right"))
        plan.append((side, path))
    return plan


def _leg_bones(rig, sides):
    return [rig.pose.bones[n + "." + side] for side in sides for n in _LEG_CHAIN if n + "." + side in rig.pose.bones]


def _two_bone(hip, knee, ankle, target):
    """(thigh turn, shin turn) in rig space that bring the ankle of the chain hip-knee-ankle to `target` with the
    bones' lengths kept and the knee on the side it was (the bend's plane turns as little as it can)."""
    upper, lower = (knee - hip).length, (ankle - knee).length
    reach = target - hip
    distance = min(max(reach.length, abs(upper - lower) + 1e-6), upper + lower - 1e-6)
    along = reach.normalized()
    # the knee stays in the leg's own bend plane: from the projection of the knee instead, a nearly straight leg
    # (7 degrees) bent its knee sideways once the hips moved aside (the line's tilt outweighed the bend)
    normal = (knee - hip).cross(ankle - knee)
    side = normal.cross(along) if normal.length > 1e-9 else (knee - hip) - along * (knee - hip).dot(along)
    if side.dot(knee - hip - along * (knee - hip).dot(along)) < 0.0:
        side = -side
    side = side.normalized() if side.length > 1e-9 else along.orthogonal().normalized()
    a = (upper * upper - lower * lower + distance * distance) / (2.0 * distance)
    new_knee = hip + along * a + side * math.sqrt(max(upper * upper - a * a, 0.0))
    first = (knee - hip).rotation_difference(new_knee - hip)
    second = (first @ (ankle - knee)).rotation_difference(hip + along * distance - new_knee)
    return first, second


def _key_rotation(bone, own, turn, influence):
    """(property, values) for a dance layer key that turns the bone's own rotation `own` (its basis rotation without
    the dance: a Quaternion, or an Euler in the bone's mode) by `turn` (local: own @ turn) at the layer's
    `influence`. The layer lies under the rig's own action, so Combine puts a quaternion key before the action's
    rotation, raised to the influence, and adds an Euler key times the influence. (None, None) for axis-angle."""
    if bone.rotation_mode == "QUATERNION":
        wanted = own @ turn @ own.inverted()
        angle = wanted.angle if wanted.angle <= math.pi else wanted.angle - 2.0 * math.pi
        return "rotation_quaternion", (Quaternion(wanted.axis, angle / influence) if abs(angle) > 1e-9
                                       else Quaternion())
    if bone.rotation_mode == "AXIS_ANGLE":
        return None, None
    wanted = (own.to_quaternion() @ turn).to_euler(bone.rotation_mode, own)
    return "rotation_euler", [(wanted[i] - own[i]) / influence for i in range(3)]


def _cubic(samples, u):
    """Samples (equal-length float lists, one a key of the dance's grid) read at position u (0 .. len - 1) the way
    Blender reads keys with auto-clamped handles: a Hermite curve with the slope of the neighbours, flat where a
    value turns back (a peak or a dip). Plain Catmull-Rom overshot the dips' peaks: the feet slipped 1.1 mm."""
    count = len(samples)
    if count == 1:
        return list(samples[0])
    u = min(max(u, 0.0), count - 1.0)
    i = min(int(math.floor(u)), count - 2)
    t = u - i

    def slope(k, channel):
        if k <= 0 or k >= count - 1:
            return 0.0
        before, here, after = samples[k - 1][channel], samples[k][channel], samples[k + 1][channel]
        if (here - before) * (after - here) <= 0.0:
            return 0.0
        return 0.5 * (after - before)
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t * t + 1, t ** 3 - 2 * t * t + t, -2 * t ** 3 + 3 * t * t, t ** 3 - t * t
    return [h00 * samples[i][c] + h10 * slope(i, c) + h01 * samples[i + 1][c] + h11 * slope(i + 1, c)
            for c in range(len(samples[i]))]


def _quaternions(rows):
    """The same rotations, each on the side of the previous one (so they interpolate the short way)."""
    out = []
    for q in rows:
        q = q.copy()
        if out and out[-1].dot(q) < 0.0:
            q.negate()
        out.append(q)
    return out


def _leg_state(rig, side):
    """The leg as posed now: hip, knee, ankle points, the FK controls' pose turns and basis rotations, and the ORG
    thigh's matrix (rig space)."""
    bones = rig.pose.bones
    controls = [bones[n + "." + side] for n in _LEG_CHAIN]
    own = [b.rotation_quaternion.normalized() if b.rotation_mode == "QUATERNION" else b.rotation_euler.copy()
           for b in controls]
    return {"points": [bones["ORG-%s.%s" % (n, side)].head.copy() for n in ("thigh", "shin", "foot")],
            "here": [b.matrix.to_quaternion() for b in controls], "own": own,
            "thigh": bones["ORG-thigh." + side].matrix.copy()}


def _leg_rows(scene, rig, strip, sides, frames, influence, grid):
    """{(data path, index, group): [(frame, value)]}: keys for the dance layer that turn the FK legs on each frame
    of `frames` so the feet stay where they are without the dance (MOTION-V1 kept them by switching to IK; on
    Kyoushvi's sitting Elyms the IK leg bent its knee sideways and shrank, B-27).
    Measured on the dance's own key grid (`grid`: first frame, step, count; ~6 a beat): the leg without the layer
    (where the feet belong) and how far the layer carries the leg (the ORG thigh's move, the leg being rigid with
    the leg keys left out). Between those the move and the leg are interpolated, and on every frame the thigh, shin
    and foot turn back exactly: bones' lengths kept, the knee in its own bend plane, the foot facing as before.
    Keyed on every frame: a near-straight leg's turn is far from linear in the dip (keyed 6 a beat, the feet
    slipped 3 mm between keys); measured on every frame, Make took 5.6 s on Elyms (280 frames)."""
    bones = rig.pose.bones
    rows = {}
    if influence <= 1e-6 or not frames:
        return rows
    first, step, count = grid
    samples = [first + index * step for index in range(max(int(count), 1))]
    still = {side: [] for side in sides}
    moves = {side: [] for side in sides}
    was = strip.mute
    try:
        with bake.stepping(scene, [rig]):
            strip.mute = True
            for frame in samples:
                bake.set_frame(scene, frame)
                for side in sides:
                    still[side].append(_leg_state(rig, side))
            strip.mute = False
            for index, frame in enumerate(samples):
                bake.set_frame(scene, frame)
                for side in sides:
                    moves[side].append(bones["ORG-thigh." + side].matrix @ still[side][index]["thigh"].inverted())
    finally:
        strip.mute = was
    for side in sides:
        rows_of = still[side]
        track = {"t": [list(m.translation) for m in moves[side]],
                 "q": [list(q) for q in _quaternions([m.to_quaternion() for m in moves[side]])],
                 "p": [[v for point in r["points"] for v in point] for r in rows_of]}
        for index in range(3):
            track["h%d" % index] = [list(q) for q in _quaternions([r["here"][index] for r in rows_of])]
            owns = [r["own"][index] for r in rows_of]
            track["o%d" % index] = ([list(q) for q in _quaternions(owns)] if isinstance(owns[0], Quaternion)
                                    else [list(e) for e in owns])
        controls = [bones[n + "." + side] for n in _LEG_CHAIN]
        for frame in frames:
            u = (frame - first) / step
            move = Quaternion(_cubic(track["q"], u)).normalized()
            shift = Vector(_cubic(track["t"], u))
            flat = _cubic(track["p"], u)
            hip, knee, ankle = (move @ Vector(flat[i:i + 3]) + shift for i in (0, 3, 6))
            target = Vector(flat[6:9])
            first_turn, second_turn = _two_bone(hip, knee, ankle, target)
            # the foot turns back by the carry itself: it keeps facing as without the dance
            turns = ((Quaternion(), first_turn), (first_turn, second_turn @ first_turn),
                     (second_turn @ first_turn, move.inverted()))
            for index, (bone, (carried, wanted)) in enumerate(zip(controls, turns)):
                here = move @ Quaternion(_cubic(track["h%d" % index], u)).normalized()
                local = (carried @ here).inverted() @ (wanted @ here)
                values = _cubic(track["o%d" % index], u)
                own = Quaternion(values).normalized() if bone.rotation_mode == "QUATERNION" else \
                    Euler(values, bone.rotation_mode)
                prop, value = _key_rotation(bone, own, local, influence)
                if prop is None:
                    continue
                path = bone.path_from_id(prop)
                for channel, item in enumerate(value):
                    rows.setdefault((path, channel, bone.name), []).append((frame, float(item)))
    return rows


def _write_layer_rows(strip, rows):
    """Put rows {(data path, index, group): [(frame, value)]} in the layer's action, making the curves that are
    missing. Returns keys written."""
    action = strip.action
    bag = action.layers[0].strips[0].channelbag(strip.action_slot, ensure=True)
    written = 0
    for (path, index, group), points in rows.items():
        curve = bag.fcurves.find(path, index=index)
        if curve is None:
            curve = bag.fcurves.new(path, index=index)
            curve.group = bag.groups.get(group) or bag.groups.new(group)
        keys = curve.keyframe_points
        keys.add(len(points))
        co = []
        for frame, value in points:
            co += [frame, value]
        keys.foreach_set("co", co)
        curve.update()
        written += len(points)
    action.update_tag()
    return written


# ---------------------------------------------------------------- the arms (Q-02b, audit MOTION-05)
_SWITCH_EPS = 1e-3


def _fk_span(rig, path, start, end):
    """(lowest, highest) FK share (0 = IK, 1 = FK) of a limb switch in [start, end], from its keys or its value."""
    curve = keyops.find_fcurve(rig, path)
    if curve is None or not len(curve.keyframe_points):
        value = float(walk.value_of(rig, path))
        return value, value
    frames = [start, end] + [point.co.x for point in curve.keyframe_points if start < point.co.x < end]
    values = [float(curve.evaluate(frame)) for frame in frames]
    return min(values), max(values)


def _unposed(bone, keyed):
    """True when the control sits at rest and no key of the rig's own action moves it."""
    channels = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")
    if any(bone.path_from_id(channel) in keyed for channel in channels):
        return False
    return bone.location.length < 1e-6 and bone.matrix_basis.to_quaternion().angle < 1e-6


def arm_plan(rig, start, end):
    """[{"side", "follow": [control names], "drop": "IK" / "FK" / None}] for the character's Rigify arms.

    follow: the IK hand (and the elbow pole while `pole_vector` is on) of an arm that is IK somewhere in [start,
    end]: with the hand IK parented to Root (Rigify's and the game rigs' default) the hands would stay nailed in
    the air while the dance moves the shoulders, so the layer moves them with the shoulders (_arm_rows). An FK arm
    hangs from its shoulder and follows by itself.
    drop: an arm that was never posed (no keys, at rest) is lowered from the A-pose it was set up in, the IK hand
    turned about the shoulder for an IK arm, the upper arm for an FK arm; an arm switching between IK and FK in
    the dance is left as it is."""
    bones = rig.pose.bones
    keyed = _keyed_paths(rig)
    plan = []
    for side in ("L", "R"):
        switch = bones.get(_ARM_SWITCH + "." + side)
        hand = bones.get("hand_ik." + side)
        if switch is None or "IK_FK" not in switch or hand is None \
                or any(n + "." + side not in bones for n in ("ORG-upper_arm", "ORG-hand")):
            continue
        low, high = _fk_span(rig, switch.path_from_id('["IK_FK"]'), start, end)
        pole = bones.get("upper_arm_ik_target." + side) if switch.get("pole_vector") else None
        ik_bones = [bone for bone in (hand, pole) if bone is not None]
        follow = [bone.name for bone in ik_bones] if low < 1.0 - _SWITCH_EPS else []
        drop = None
        if high <= _SWITCH_EPS and hand.rotation_mode != "AXIS_ANGLE" \
                and all(_unposed(bone, keyed) for bone in ik_bones):
            drop = "IK"
        elif low >= 1.0 - _SWITCH_EPS:
            upper, forearm = bones.get("upper_arm_fk." + side), bones.get("forearm_fk." + side)
            if upper is not None and forearm is not None and upper.rotation_mode != "AXIS_ANGLE" \
                    and _unposed(upper, keyed) and _unposed(forearm, keyed):
                drop = "FK"
        if follow or drop:
            plan.append({"side": side, "follow": follow, "drop": drop})
    return plan


def arm_bones(plan):
    """Every control the arms' plan may key in the layer."""
    names = []
    for arm in plan:
        names += arm["follow"]
        if arm["drop"] == "FK":
            names.append("upper_arm_fk." + arm["side"])
    return names


def _location_space(rig, bone):
    """3x3 matrix: how a change of the bone's location channel moves its head in rig space, its parent as posed."""
    def head(matrix):
        return rig.convert_space(pose_bone=bone, matrix=matrix, from_space="LOCAL", to_space="POSE").translation
    zero = head(Matrix.Identity(4))
    columns = [head(Matrix.Translation(axis)) - zero
               for axis in (Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))]
    return Matrix(columns).transposed()


def _arm_points(rig, plan, spaces=False):
    """{side: {"shoulder": the shoulder joint, control name: its head, "space": {name: _location_space}}}."""
    bones = rig.pose.bones
    out = {}
    for arm in plan:
        if not arm["follow"]:
            continue
        side = arm["side"]
        here = {"shoulder": bones["ORG-upper_arm." + side].head.copy()}
        for name in arm["follow"]:
            here[name] = bones[name].head.copy()
        if spaces:
            here["space"] = {name: _location_space(rig, bones[name]) for name in arm["follow"]}
        out[side] = here
    return out


def _drop_influence(bone, rotation, influence):
    """The influence a drop's rotation key is written for: the layer's, or more when a quaternion key would exceed
    _MAX_TURN (Blender NLA COMBINE wraps quaternions at 180 deg). Euler bones have no wrap limit."""
    if rotation is None or bone.rotation_mode != "QUATERNION":
        return influence
    angle = Quaternion(rotation).angle
    angle = angle if angle <= math.pi else 2.0 * math.pi - angle
    return max(influence, angle / _MAX_TURN)


def _drop_loc_key(drop, influence, drop_influence):
    """Local location key offset so `key * influence` places the control on the exact circular arc around the
    shoulder at effective angle `turn * min(1, influence / drop_influence)` (zero chord shrinkage at low Strength,
    and compensated for any Auto-Shoulder clavicle shift on WuWa/Endfield rigs)."""
    ratio = min(1.0, influence / drop_influence)
    eff = drop["turn"] * ratio
    wanted = (Vector(drop["loc_cos"]) * (math.cos(eff) - 1.0)
              + Vector(drop["loc_sin"]) * math.sin(eff)
              + Vector(drop.get("loc_sh") or (0.0, 0.0, 0.0)) * ratio)
    return wanted / influence


def _arm_drops(rig, plan, influence):
    """The arms lowered from their A-pose, read with the dance muted. Each arm turns about its shoulder joint toward
    straight down until it hangs _ARM_HANG out; only an arm resting at least _ARM_POSE_EDGE further out is lowered.
    Stores circular-arc basis vectors (loc_cos, loc_sin, loc_sh, turn) so Strength changes keep the wrist on the
    exact arc and compensate for any Auto-Shoulder clavicle follow (Changli, Yvonne)."""
    bones = rig.pose.bones
    down = Vector((0.0, 0.0, -1.0))
    out = []
    for arm in plan:
        side = arm["side"]
        if arm["drop"] is None:
            continue
        shoulder_bone = bones["ORG-upper_arm." + side]
        shoulder = shoulder_bone.head.copy()
        reach = bones["ORG-hand." + side].head - shoulder
        axis = reach.cross(down)
        if reach.length < 1e-6 or axis.length < 1e-9:
            continue
        turn = reach.angle(down) - _ARM_HANG
        if turn < _ARM_POSE_EDGE:
            continue
        axis = axis.normalized()
        rot_mat = Quaternion(axis, turn).to_matrix().to_4x4()
        pivot = Matrix.Translation(shoulder) @ rot_mat @ Matrix.Translation(-shoulder)
        # Measure any Auto-Shoulder clavicle shift caused by lowering hand_ik (2 passes converge to < 0.1 mm)
        delta_sh = Vector((0.0, 0.0, 0.0))
        if arm["drop"] == "IK":
            hand_bone = bones["hand_ik." + side]
            saved_loc = hand_bone.location.copy()
            saved_space = _location_space(rig, hand_bone).inverted_safe()
            r0 = hand_bone.head - shoulder
            r0_perp = r0 - axis * r0.dot(axis)
            w0 = axis.cross(r0_perp)
            base_delta = r0_perp * (math.cos(turn) - 1.0) + w0 * math.sin(turn)
            try:
                for _pass in range(2):
                    hand_bone.location = saved_loc + saved_space @ (base_delta + delta_sh)
                    bpy.context.view_layer.update()
                    delta_sh = shoulder_bone.head - shoulder
            finally:
                hand_bone.location = saved_loc
                bpy.context.view_layer.update()
        names = arm["follow"] if arm["drop"] == "IK" else ["upper_arm_fk." + side]
        hand_inf = influence
        for name in names:
            bone = bones[name]
            pole = name.startswith("upper_arm_ik_target")      # the pole's own turn does not matter
            basis = rig.convert_space(pose_bone=bone, matrix=pivot @ bone.matrix, from_space="POSE", to_space="LOCAL")
            rotation = None if pole else basis.to_quaternion()
            drop_inf = hand_inf if pole else _drop_influence(bone, rotation, influence)
            if not pole:
                hand_inf = drop_inf
            entry = {
                "bone": name,
                "side": side,
                "rot": None if rotation is None else list(rotation),
                "influence": drop_inf,
                "axis": list(axis),
                "turn": float(turn),
                "loc_cos": None,
                "loc_sin": None,
                "loc_sh": None,
                "loc_key": None,
            }
            if arm["drop"] == "IK":
                space_inv = _location_space(rig, bone).inverted_safe()
                r = bone.head - shoulder
                r_perp = r - axis * r.dot(axis)
                w = axis.cross(r_perp)
                entry["loc_cos"] = list(space_inv @ r_perp)
                entry["loc_sin"] = list(space_inv @ w)
                entry["loc_sh"] = list(space_inv @ delta_sh)
                entry["loc_key"] = list(_drop_loc_key(entry, influence, drop_inf))
            out.append(entry)
    return out


def _drop_rotation_rows(bone, drop, frames):
    """{(path, index, group): [(frame, value)]}: the drop's turn of `bone`, the same on every frame given."""
    own = Quaternion() if bone.rotation_mode == "QUATERNION" else Euler((0.0, 0.0, 0.0), bone.rotation_mode)
    prop, values = _key_rotation(bone, own, Quaternion(drop["rot"]), drop["influence"])
    if prop is None:
        return {}
    path = bone.path_from_id(prop)
    return {(path, channel, bone.name): [(frame, float(value)) for frame in frames]
            for channel, value in enumerate(values)}


# Names a driver expression may use without reading anything but its own variables: Blender's simple
# expressions (math functions and constants). Any other name (`frame`, or Python such as `bpy`) may change with
# the time. Names right after a digit or a dot (1e-3, a.b) are not names.
_DRIVER_NAME = re.compile(r"(?<![\w.])[A-Za-z_]\w*")
_STILL_NAMES = frozenset({
    "pi", "e", "True", "False", "None", "and", "or", "not", "if", "else", "abs", "fabs", "min", "max", "pow",
    "sqrt", "exp", "log", "log10", "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "floor", "ceil", "trunc",
    "round", "int", "float", "fmod", "degrees", "radians", "clamp", "lerp", "smoothstep", "sign", "hypot"})
# Constraints that move a bone along something else's shape or a tracking solve (as copy_motion treats them)
_TIMED_CONSTRAINTS = frozenset({"FOLLOW_PATH", "CLAMP_TO", "SPLINE_IK", "CAMERA_SOLVER", "OBJECT_SOLVER",
                                "FOLLOW_TRACK"})


def _driver_moves(driver):
    """Whether a driver can give another value while its own rig holds still: its expression reads more than its
    variables (the frame, Python), or a variable reads the scene or the context."""
    if driver.type == "SCRIPTED":
        names = set(_DRIVER_NAME.findall(driver.expression)) - {v.name for v in driver.variables}
        if names - _STILL_NAMES:
            return True
    for variable in driver.variables:
        if variable.type == "CONTEXT_PROP":
            return True
        if any(target.id_type in {"SCENE", "WORLD", "WINDOWMANAGER"} for target in variable.targets):
            return True
    return False


def _animated(holder):
    animation = getattr(holder, "animation_data", None)
    return animation is not None and (animation.action is not None or len(animation.drivers) > 0
                                      or any(not t.mute and len(t.strips) for t in animation.nla_tracks))


def _holds_still(scene, rig, first, last):
    """True when only the dance's own layer can animate the rig over [first, last], so its shoulders without the
    dance are the same on every key: no other unmuted NLA strip plays there; every curve of the rig's action holds
    one value (its keys and their handles all at that value, no modifiers); none of its drivers (or its armature's)
    reads the time, the scene or Python (_driver_moves); no bone follows a path or a solve; the armature data is
    not animated; and nothing the rig depends on (bake.needs: parent, constraint and driver targets) is animated.
    A rig this says is still is also read on several keys and compared (_arm_rows)."""
    animation = rig.animation_data
    for track in animation.nla_tracks if animation is not None else ():
        if track.name == TRACK or track.mute:
            continue
        if any(not s.mute and s.frame_start <= last and s.frame_end >= first for s in track.strips):
            return False
    for curve in _fcurves_of(rig):
        if curve.mute or not len(curve.keyframe_points):
            continue
        if len(curve.modifiers):
            return False
        value = curve.keyframe_points[0].co.y
        for point in curve.keyframe_points:
            if max(abs(point.co.y - value), abs(point.handle_left.y - value),
                   abs(point.handle_right.y - value)) > 1e-9:
                return False
    for holder in (rig, rig.data):
        drivers = getattr(getattr(holder, "animation_data", None), "drivers", ())
        if any(not curve.mute and _driver_moves(curve.driver) for curve in drivers):
            return False
    data_animation = getattr(rig.data, "animation_data", None)
    if data_animation is not None and (data_animation.action is not None or len(data_animation.nla_tracks)):
        return False
    for bone in rig.pose.bones:
        if any(c.type in _TIMED_CONSTRAINTS and getattr(c, "enabled", True) for c in bone.constraints):
            return False
    return not any(obj is not rig and (_animated(obj) or _animated(obj.data)) for obj in bake.needs([rig], scene))


def _same_points(reads, tolerance=1e-7):
    """True when every _arm_points read gives the same points (within `tolerance` m)."""
    first = reads[0]
    for other in reads[1:]:
        for side, points in first.items():
            if any((points[name] - other[side][name]).length > tolerance for name in points):
                return False
    return True


def _layer_values(rig, action, samples, influence):
    """{body control: (moves, turns)}: what the dance layer does to the controls that carry the shoulders at each
    of `samples`, in rig space at `influence` (N x 3 arrays: the location offset and the rotation vector; None for
    a channel the layer does not key)."""
    curves = {(c.data_path, c.array_index): c for c in _layer_fcurves(action)}
    out = {}
    for name in _FIT_BODY + ("shoulder.L", "shoulder.R"):
        bone = rig.pose.bones.get(name)
        if bone is None:
            continue
        rest = bone.bone.matrix_local.to_3x3()
        rest_q = rest.to_quaternion()
        location = [curves.get((bone.path_from_id("location"), i)) for i in range(3)]
        rotation = [curves.get((bone.path_from_id("rotation_quaternion"), i)) for i in range(4)]
        moves = turns = None
        if all(curve is not None for curve in location):
            moves = np.array([list(rest @ Vector([c.evaluate(f) for c in location]) * influence) for f in samples])
        if all(curve is not None for curve in rotation):
            turns = []
            for frame in samples:
                axis, angle = (rest_q @ Quaternion([c.evaluate(frame) for c in rotation])
                               @ rest_q.inverted()).to_axis_angle()
                turns.append(list(axis * ((angle - 2.0 * math.pi if angle > math.pi else angle) * influence)))
            turns = np.array(turns)
        out[name] = (moves, turns)
    return out


def _fit_columns(values, side, count):
    """The regressors for one arm: the torso's move, the hips', chest's and this shoulder's turns, the chest's and
    the shoulder's turns squared and crossed (a turn moves a point along an arc), and a constant."""
    columns = []
    for name in _FIT_BODY + ("shoulder." + side,):
        columns += [part for part in values.get(name, (None, None)) if part is not None]
    for name in ("chest", "shoulder." + side):
        turns = values.get(name, (None, None))[1]
        if turns is not None:
            columns.append(np.stack([turns[:, i] * turns[:, j] for i in range(3) for j in range(i, 3)], axis=1))
    columns.append(np.ones((count, 1)))
    return np.hstack(columns)


def _fit_picks(count):
    """(fit, check): which samples a still rig is read on, spread by the golden ratio (no beat-locked aliasing with
    the _KEYS_PER_BEAT grid); None when reading them all costs about as much."""
    if count <= _FIT_FRAMES + _CHECK_FRAMES + 8:
        return None
    golden = (math.sqrt(5.0) - 1.0) / 2.0
    order, step = [0, count - 1], 1
    while len(order) < _FIT_FRAMES + _CHECK_FRAMES:
        index = int((step * golden) % 1.0 * count)
        step += 1
        if index not in order:
            order.append(index)
    return sorted(order[:_FIT_FRAMES]), sorted(order[_FIT_FRAMES:])


def _predict_moved(rig, action, plan, samples, influence, moved, fit, check):
    """Fill the unread entries of `moved` (the arms' points with the dance on) from the reads at `fit`, for a rig
    nothing but the dance moves: each point is a least-squares function of what the layer does to the body
    (_fit_columns). Only when the reads at `check` agree within _FIT_TOLERANCE and no location space turns with
    the dance (a hand parented to the chest); else nothing is filled and False is returned."""
    count = len(samples)
    values = _layer_values(rig, action, samples, influence)
    measured = fit + check
    predicted = {}
    for side, points in moved[fit[0]].items():
        columns = _fit_columns(values, side, count)
        for name, base in points["space"].items():
            if any(max(abs(a - b) for row_a, row_b in zip(moved[i][side]["space"][name], base)
                       for a, b in zip(row_a, row_b)) > 1e-6 for i in measured):
                return False
        for name in [key for key in points if key != "space"]:
            reads = np.array([list(moved[i][side][name]) for i in range(count) if moved[i] is not None])
            rows = [i for i in range(count) if moved[i] is not None]
            at = {index: row for row, index in enumerate(rows)}
            coef = np.linalg.lstsq(columns[fit], reads[[at[i] for i in fit]], rcond=None)[0]
            error = np.linalg.norm(columns[check] @ coef - reads[[at[i] for i in check]], axis=1).max()
            if not np.isfinite(error) or error > _FIT_TOLERANCE:
                return False
            predicted.setdefault(side, {})[name] = columns @ coef
    for i in range(count):
        if moved[i] is None:
            moved[i] = {side: dict({name: Vector(rows[i]) for name, rows in names.items()},
                                   space=dict(moved[fit[0]][side]["space"]))
                        for side, names in predicted.items()}
    return True


def _arm_rows(scene, rig, strip, plan, samples, influence, period, phrase=None):
    """({(data path, index, group): [(frame, value)]}, record) for the dance layer: the IK hands (and poles) moved
    with the shoulders on each of `samples` (the dance's key grid), trailing the body's sideways move along a
    tangential pendulum arc around the shoulder so hand-to-shoulder distance stays within 1 cm for any arm pose or
    IK_Stretch, plus the drop of unposed arms. Measured with the layer muted vs active so any IK_parent (Root,
    Torso, Chest), turned root, use_local_location=False and user poses all work accurately. Each read of a game
    rig costs 10-40 ms (its whole armature is evaluated), so a rig that nothing but the dance moves over the
    samples (_holds_still) is read without the dance on the first, middle and last sample and on the fit's check
    samples instead of on every one (all reads must agree), and with the dance on _FIT_FRAMES + _CHECK_FRAMES
    samples, the others worked out from the layer's own values (_predict_moved): Make Dance then costs the same on
    a long song as on a short one. When the reads disagree or the fit is refused, every sample is read, with and
    without the dance: the shoulders may move by something the dance does not explain."""
    bones = rig.pose.bones
    rows, drops = {}, []
    if not plan or not samples or influence <= 1e-6:
        return rows, {"influence": influence, "bones": [], "drops": []}
    count = len(samples)
    still, moved = [None] * count, [None] * count

    def read(index, danced):
        bake.set_frame(scene, samples[index])
        (moved if danced else still)[index] = _arm_points(rig, plan, spaces=danced)
        STATS["arm_reads"] += 1

    was = strip.mute
    try:
        with bake.stepping(scene, [rig]):
            strip.mute = True
            static = _holds_still(scene, rig, samples[0], samples[-1])
            picks = _fit_picks(count) if static else None
            probes = sorted({0, count // 2, count - 1}.union(picks[1] if picks else ())) if static else range(count)
            for index in probes:
                read(index, False)
                if index == 0:
                    drops = _arm_drops(rig, plan, influence)
            if static and not _same_points([still[index] for index in probes]):
                static, picks = False, None     # a driver, a parent or a constraint target moves it after all
            strip.mute = False
            if picks is not None:
                for index in picks[0] + picks[1]:
                    read(index, True)
                if not _predict_moved(rig, strip.action, plan, samples, influence, moved, *picks):
                    STATS["arm_fit_refused"] += 1
                    static = False              # the dance does not explain the shoulders' moves: read them all
            if static:
                still = [still[0]] * count
            else:
                strip.mute = True
                for index in range(count):
                    if still[index] is None:
                        read(index, False)
                strip.mute = False
            for index in range(count):
                if moved[index] is None:
                    read(index, True)
    finally:
        strip.mute = was
    by_bone = {drop["bone"]: drop for drop in drops}
    keyed = set()
    times = np.array(samples, dtype=float)
    late_frames = times - _HAND_LAG * period
    for arm in plan:
        if not arm["follow"]:
            continue
        side = arm["side"]
        carry = [m[side]["shoulder"] - s[side]["shoulder"] for s, m in zip(still, moved)]
        late = [np.interp(late_frames, times, np.array([c[axis] for c in carry])) for axis in (0, 1)]
        hand_name = "hand_ik." + side
        hand_drop = by_bone.get(hand_name)
        drop_q = (Quaternion(Vector(hand_drop["axis"]),
                             hand_drop["turn"] * min(1.0, influence / hand_drop["influence"]))
                  if hand_drop is not None else Quaternion())
        sway_rots = []
        for i, frame in enumerate(samples):
            fade_i = phrase.fade(frame) if phrase is not None else 1.0
            raw_lag = Vector((late[0][i] - carry[i].x, late[1][i] - carry[i].y, 0.0)) * _HAND_TRAIL * fade_i
            arm_vec = drop_q @ (still[i][side][hand_name] - still[i][side]["shoulder"])
            radius = arm_vec.length
            if radius > 1e-4 and raw_lag.length > 1e-7:
                target_vec = arm_vec + raw_lag
                if target_vec.length > 1e-4:
                    on_arc = target_vec.normalized() * radius
                    sway_rots.append(arm_vec.rotation_difference(on_arc))
                else:
                    sway_rots.append(Quaternion())
            else:
                sway_rots.append(Quaternion())
        for name in arm["follow"]:
            drop = by_bone.get(name)
            drop_offset = Vector(drop["loc_key"]) if (drop is not None and drop.get("loc_key") is not None) else None
            sh_local = (Vector(drop.get("loc_sh") or (0.0, 0.0, 0.0)) * min(1.0, influence / drop["influence"])
                        if drop is not None else Vector((0.0, 0.0, 0.0)))
            extras = []
            for i in range(len(samples)):
                space_i = moved[i][side]["space"][name]
                base_vec = drop_q @ (still[i][side][name] - still[i][side]["shoulder"])
                desired = moved[i][side]["shoulder"] + (space_i @ sh_local) + (sway_rots[i] @ base_vec)
                with_drop = moved[i][side][name] + (
                    space_i @ (drop_offset * influence) if drop_offset is not None else Vector((0.0, 0.0, 0.0)))
                extras.append(desired - with_drop)
            if drop is None and max(move.length for move in extras) < 1e-5:
                continue       # this hand already rides with the body (its IK parent is the torso or the chest)
            path = bones[name].path_from_id("location")
            for i, frame in enumerate(samples):
                local = moved[i][side]["space"][name].inverted_safe() @ extras[i] / influence
                if drop_offset is not None:
                    local += drop_offset
                for channel in range(3):
                    rows.setdefault((path, channel, name), []).append((frame, float(local[channel])))
            keyed.add(name)
    ends = [samples[0], samples[-1]] if len(samples) > 1 else [samples[0]]
    for drop in drops:
        if drop["rot"] is None:
            continue
        rows.update(_drop_rotation_rows(bones[drop["bone"]], drop, ends))
        keyed.add(drop["bone"])
    return rows, {"influence": influence, "bones": sorted(keyed), "drops": drops}


def _rewrite_layer_arms(rig, strip, strength):
    """The arms' drop is a pose, not part of the bounce's size: update its drop offset for a new Strength so the arms
    stay on their exact shoulder arc and hang naturally at any Strength (no quaternion flip past 180 deg, no chord
    shrinkage). Returns curves changed."""
    record = json.loads(rig.get(_TAG, "{}"))
    arms = record.get("arms") or {}
    if not arms.get("drops") or strip.action is None or strength <= 0.0:
        return 0
    influence = _influence(strength)
    curves = {(c.data_path, c.array_index): c for c in _layer_fcurves(strip.action)}
    changed = 0
    hand_infs = {}
    for drop in arms["drops"]:
        bone = rig.pose.bones.get(drop["bone"])
        if bone is None:
            continue
        pole = drop["bone"].startswith("upper_arm_ik_target")
        side = drop.get("side") or drop["bone"].rsplit(".", 1)[-1]
        if pole and side in hand_infs:
            new = hand_infs[side]
        else:
            new = _drop_influence(bone, drop.get("rot"), influence)
            if not pole:
                hand_infs[side] = new
        old = drop["influence"]
        if drop.get("loc_cos") is not None and drop.get("loc_key") is not None:
            new_key = _drop_loc_key(drop, influence, new)
            delta = new_key - Vector(drop["loc_key"])
            if delta.length >= 1e-12:
                for channel in range(3):
                    curve = curves.get((bone.path_from_id("location"), channel))
                    if curve is None:
                        continue
                    shift = float(delta[channel])
                    for point in curve.keyframe_points:
                        point.co.y += shift
                        point.handle_left.y += shift
                        point.handle_right.y += shift
                    curve.update()
                    changed += 1
                drop["loc_key"] = list(new_key)
        elif drop.get("loc") is not None and abs(new - old) >= 1e-12:
            for channel in range(3):
                curve = curves.get((bone.path_from_id("location"), channel))
                if curve is None:
                    continue
                shift = drop["loc"][channel] * (1.0 / new - 1.0 / old)
                for point in curve.keyframe_points:
                    point.co.y += shift
                    point.handle_left.y += shift
                    point.handle_right.y += shift
                curve.update()
                changed += 1
        if drop.get("rot") is not None and abs(new - old) >= 1e-12:
            for (path, channel, _group), points in _drop_rotation_rows(bone, dict(drop, influence=new), [0]).items():
                curve = curves.get((path, channel))
                if curve is None:
                    continue
                value = points[0][1]
                for point in curve.keyframe_points:
                    point.co.y = point.handle_left.y = point.handle_right.y = value
                curve.update()
                changed += 1
        drop["influence"] = new
    if changed:
        rig[_TAG] = json.dumps(record)
        strip.action.update_tag()
    return changed


def make_bounce(scene, rig, start, end, period, beat, style, strength=1.0, half=False, chest=0.0, *,
                phrasing=0.0, blend_in=0.0, blend_out=0.0, arms=True):
    """Write the bounce over [start, end] on its own layer. `beat`: a frame of a bar's first beat. `chest`: Chest
    Bounce strength (0: the chest is left alone), the chest then swings on every dip in the same layer. Legs in FK
    stay FK and their feet in place (_leg_rows). Q-02: `phrasing` 0..1 (the downbeat's accent and the bars'
    variation, Phrase), `blend_in` / `blend_out` in seconds (the dance grows from still and settles), `arms`: the
    IK hands ride with the shoulders and unposed A-pose arms are lowered (_arm_rows). Returns facts for the
    report."""
    from setup_wizard.kyoushvi import chest_bounce
    controls = [rig.pose.bones[n] for n in CONTROLS if n in rig.pose.bones]
    if not controls:
        raise ValueError("This character has no body controls (torso, chest, head) to bounce")
    plan = leg_plan(rig, start, end)    # checked before the old dance goes: a refusal changes nothing
    clear_bounce(rig)
    ensure_axes(rig)
    sides = [side for side, _path in plan]
    legs = _leg_bones(rig, sides)
    hands = arm_plan(rig, start, end) if arms else []
    arm_controls = [rig.pose.bones[n] for n in arm_bones(hands)]
    fps = scene.render.fps / scene.render.fps_base
    phrase = Phrase(beat, period, min(max(float(phrasing), 0.0), 1.0), float(start), float(end),
                    max(0.0, float(blend_in)) * fps, max(0.0, float(blend_out)) * fps)
    # The chest is keyed in its own rotation mode (quaternion on WuWa/NTE/PMX, Euler on Endfield), so the user's
    # own chest keys keep working. Axis-angle controls are left alone.
    breasts = [b for b in chest_bounce.chest_bones(rig) if b.rotation_mode != "AXIS_ANGLE"] if chest > 0.0 else []
    torso = rig.pose.bones.get("torso")
    height = torso.bone.head_local.z if torso else 1.0
    if rig.animation_data is None:
        rig.animation_data_create()
    animation = rig.animation_data
    saved = {b.name: (b.rotation_mode, b.location.copy(), b.rotation_quaternion.copy(), b.rotation_euler.copy())
             for b in controls + breasts}
    kept_record = _keep_unkeyed_pose(rig, controls + breasts + legs + arm_controls, start)
    kept = len(kept_record["channels"])
    step = period / _KEYS_PER_BEAT
    first = beat + math.floor((start - beat) / step) * step
    grid = [first + index * step for index in range(int(math.floor((end + step - first) / step + 1e-9)) + 1)]
    key_frames = list(grid)
    if phrase.blend_in > 0.0 and all(abs(f - start) > 1e-3 for f in key_frames):
        key_frames.append(float(start))
    if phrase.blend_out > 0.0 and all(abs(f - end) > 1e-3 for f in key_frames):
        key_frames.append(float(end))
    key_frames.sort()
    # Side / Up-down are read from the rig's own action, before the dance's action takes its place below
    axes = [[round(frame, 4)] + [round(value, 4) for value in axes_at(rig, frame)] for frame in key_frames]
    phrased = phrase.amount > 0.0 or phrase.blend_in > 0.0 or phrase.blend_out > 0.0
    base, base_slot = animation.action, animation.action_slot
    action = bpy.data.actions.new("Animate Bounce " + rig.name)
    animation.action = action
    try:
        for bone in controls:
            bone.rotation_mode = "QUATERNION"
        keys = 0
        for frame, (_at, x, y) in zip(key_frames, axes):
            pose = _pose_at((frame - beat) / period, style, half, _HEADROOM, x, y, phrase if phrased else None)
            for bone in controls:
                offset, rotation = pose[bone.name]
                if offset is not None:
                    bone.location = _local_offset(bone, offset * height)
                    bone.keyframe_insert("location", frame=frame, group=bone.name)
                if rotation is not None:
                    bone.rotation_quaternion = _in_bone_space(bone, rotation)
                    bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)
                keys += 1
        last = grid[-1]
        chest_peak, swing = None, None
        if breasts:
            swing = {"model": 2, "fps": scene.render.fps / scene.render.fps_base, "beat": beat, "period": period,
                     "half": bool(half), "first": first, "last": last, "style": dict(style),
                     "height": height, "chest": chest}
            if any(row[1] != 1.0 or row[2] != 1.0 for row in axes):
                swing["axes"] = axes
            if phrased:
                swing["phrase"] = phrase.as_dict()   # the chest follows the accents, bars and blends too
            samples, chest_peak = _chest_keys(rig, swing, strength)
            for bone in breasts:
                chest_bounce.write_samples(bone, samples.get(bone.name, []))
            if not samples:
                breasts, chest_peak, swing = [], None, None
        slot = animation.action_slot
    finally:
        animation.action = base
        if base is not None and base_slot is not None:
            animation.action_slot = base_slot
        for bone in controls + breasts:
            mode, location, quaternion, euler = saved[bone.name]
            bone.rotation_mode = mode
            bone.location, bone.rotation_quaternion, bone.rotation_euler = location, quaternion, euler
    track = animation.nla_tracks.new()
    track.name = TRACK
    strip = track.strips.new("Bounce", int(math.floor(first)), action)
    strip.action_slot = slot
    strip.action_frame_start = strip.frame_start    # play the action's own frame numbers, 1:1
    strip.action_frame_end = math.ceil(last)
    strip.frame_end = strip.action_frame_end
    strip.blend_type = "COMBINE"
    strip.extrapolation = "NOTHING"
    record = {"blend": walk.user_blend(rig), "start": start, "end": end,
              "bpm": round(scene.render.fps / scene.render.fps_base * 60.0 / period, 2),
              "beat": beat, "kept_keys": kept, "kept": kept_record, "chest": [b.name for b in breasts],
              "strength": float(strength),
              "fk_legs": sides,
              "phrase": {"phrasing": phrase.amount, "blend_in": max(0.0, float(blend_in)),
                         "blend_out": max(0.0, float(blend_out))}}
    if swing:
        record["swing"] = swing       # to make the chest keys again when Strength changes
    rig[_TAG] = json.dumps(record)
    animation.action_blend_type = "COMBINE"   # the rig's own action is added on top of the bounce layer
    set_strength(rig, strength, chest=False)  # the chest keys were just made for this Strength
    if hands:
        # Measured with the body's keys at this Strength's influence (Strength 1's when made at 0, so the hands
        # follow once Strength goes up); the hands' moves then scale with the layer as the body does
        measure = strength if strength > 0.0 else 1.0
        if measure != strength:
            set_strength(rig, measure, chest=False)
        rows, arm_record = _arm_rows(scene, rig, strip, hands, key_frames, _influence(measure), period,
                                     phrase if phrased else None)
        _write_layer_rows(strip, rows)
        record = json.loads(rig[_TAG])
        record["arms"] = arm_record
        rig[_TAG] = json.dumps(record)
        if measure != strength:
            set_strength(rig, strength, chest=False)
    if sides:
        # Made for this Strength; a later Strength reuses them (the layer's influence scales them: on Elyms the feet
        # then slip 0.3-1.1 mm at Strength 0.5-2, while making them again took seconds after every drag). Made at
        # Strength 0 they are measured at Strength 1, as the hands are: the slider only changes the influence, so
        # the FK feet must already have their turns when it goes up (merged review #5)
        measure = strength if strength > 0.0 else 1.0
        if measure != strength:
            set_strength(rig, measure, chest=False)
        whole = list(range(math.ceil(first), math.floor(last) + 1))
        _write_layer_rows(strip, _leg_rows(scene, rig, strip, sides, whole, _influence(measure),
                                           (first, step, int(round((last - first) / step)) + 1)))
        if measure != strength:
            set_strength(rig, strength, chest=False)
    scene.frame_set(scene.frame_current)
    made = json.loads(rig[_TAG]).get("arms") or {}
    return {"keys": keys, "controls": [b.name for b in controls], "kept_keys": kept,
            "chest": [b.name for b in breasts], "chest_peak": chest_peak, "legs_kept": sides,
            "axes": axes_fingerprint(rig) is not None, "arms": made.get("bones", []),
            "arms_lowered": sorted({drop["bone"].rsplit(".", 1)[-1] for drop in made.get("drops", [])})}


def bounce_strip(rig):
    animation = rig.animation_data
    track = animation.nla_tracks.get(TRACK) if animation else None
    return track.strips[0] if track and len(track.strips) else None


def set_strength(rig, strength, chest=True):
    """Size of this character's bounce: the layer's influence, and the chest swing's keys made again for it
    (`chest`). The strength is kept in the dance's record on the rig."""
    strip = bounce_strip(rig)
    if strip is None:
        return False
    influence = _influence(strength)
    if chest:
        _rewrite_layer_chest(rig, strip, strength)
        STATS["chest_rebuilds"] += 1
    _rewrite_layer_arms(rig, strip, strength)     # a few constant curves: at once, also while the slider is dragged
    strip.use_animated_influence = True
    curve = strip.fcurves.find("influence")
    if curve is not None:
        for point in curve.keyframe_points:
            point.co.y = influence
            point.handle_left.y = point.handle_right.y = influence
        curve.update()
    else:
        strip.influence = influence
    record = json.loads(rig.get(_TAG, "{}"))
    if record and record.get("strength") != float(strength):
        record["strength"] = float(strength)
        rig[_TAG] = json.dumps(record)
    return True


def strength_of(rig):
    """The Strength this character's dance has now (from its record; older dances: from the layer's influence)."""
    record = json.loads(rig.get(_TAG, "{}"))
    if "strength" in record:
        return float(record["strength"])
    strip = bounce_strip(rig)
    if strip is None:
        return None
    curve = strip.fcurves.find("influence")
    influence = curve.keyframe_points[0].co.y if curve is not None and len(curve.keyframe_points) else strip.influence
    return float(influence) * _HEADROOM


def _deferring():
    return (not bpy.app.background) if DEFER is None else bool(DEFER)


def apply_strength(rig, strength):
    """The Strength slider moved for `rig`: its layer's influence follows at once; its chest keys are made again
    once the slider has been still for _SETTLE seconds (at once without a window). Returns True with a dance."""
    if bounce_strip(rig) is None:
        return False
    if not _deferring() or not layer_chest(rig):
        return set_strength(rig, strength)
    set_strength(rig, strength, chest=False)
    _pending[rig.name] = (float(strength), time.monotonic() + _SETTLE)
    if not bpy.app.timers.is_registered(_on_timer):
        bpy.app.timers.register(_on_timer, first_interval=_SETTLE)
    return True


def flush_strength(now=None):
    """Make the chest keys again for every dancer whose Strength settled (all of them with now=None). Returns the
    names done."""
    done = []
    for name, (strength, due) in list(_pending.items()):
        if now is not None and due > now:
            continue
        del _pending[name]
        rig = bpy.data.objects.get(name)
        strip = bounce_strip(rig) if rig is not None else None
        if strip is None:
            continue
        _rewrite_layer_chest(rig, strip, strength)
        STATS["chest_rebuilds"] += 1
        done.append(name)
    return done


def _on_timer():
    if jobs.busy():
        return 0.2                    # a bake is running: the chest keys wait until it ends
    try:
        done = flush_strength(time.monotonic())
    except Exception as error:  # noqa: BLE001 - a timer must not die silently: say so, drop the rest
        _pending.clear()
        activity.log_exception(None, "Animate could not make the chest swing again for the new Dance Strength "
                               "(%s). Click Update Dance to make it" % error, error)
        return None
    if done:
        for window in getattr(bpy.context.window_manager, "windows", []):
            for area in window.screen.areas:
                area.tag_redraw()
    if not _pending:
        return None
    return max(0.02, min(due for _strength, due in _pending.values()) - time.monotonic())


def clear_bounce(rig):
    """Remove the bounce layer, its chest swing and leg turns included (and the legs' IK switch a dance made before
    B-27 kept), and the kept-pose keys Make put in the rig's own action, the pose they held staying (_drop_kept).
    A bounce made before R2
    baked its chest spring into the rig's own action instead: those keys go too (Clear and Make Bounce both come
    through here)."""
    animation = rig.animation_data
    if animation is None:
        return False
    _pending.pop(rig.name, None)
    old = json.loads(rig.get(_TAG, "{}"))
    if old and "chest" not in old:
        from setup_wizard.kyoushvi import chest_bounce
        chest_bounce.clear_range(rig, old.get("start", 0), old.get("end", 0))
    removed = False
    for track in [t for t in animation.nla_tracks if t.name == TRACK]:
        actions = [s.action for s in track.strips if s.action]
        animation.nla_tracks.remove(track)
        for action in actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
        removed = True
    record = json.loads(rig.get(_TAG, "{}"))
    # The one key per posed, unkeyed control Make put in the rig's own action (a dance made before 27 Nov 2026
    # has no "kept" entry: its keys stay, as they always did)
    kept = _drop_kept(rig, record.get("kept"))
    if record.get("legs"):
        keyops.clear_owned(rig, FEATURE)
        walk.restore_unkeyed(rig, record.get("rest"))
    if record:
        # Another Animate layer (Idle, Magic) still needs the rig's action added on top of it
        if not [t for t in animation.nla_tracks if t.name.startswith("Animate")]:
            animation.action_blend_type = record.get("blend", "REPLACE")
        del rig[_TAG]
    if removed:
        # Nothing writes the channels the rig's own action does not animate any more: back to rest. (Posed
        # ones were keyed when the bounce was made: they come back from the action, or, when Clear took that key
        # out again, from the record just below.)
        names = list(CONTROLS) + list(record.get("chest") or [])
        names += [n + "." + side for side in record.get("fk_legs") or [] for n in _LEG_CHAIN]
        names += list((record.get("arms") or {}).get("bones") or [])
        _rest_unkeyed(rig, [rig.pose.bones[n] for n in names if n in rig.pose.bones])
    _put_kept_back(kept)   # the pose those kept keys held, now with no key under it
    return removed


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_MakeBounce(Operator):
    bl_idname = "kyoushvi.make_bounce"
    bl_label = "Make Dance"   # U-04 / UX-13: the button, Undo History and F3 say Dance
    bl_description = ("Make the character groove to the beat over the scene's frames: the body dips on each beat, "
                      "sways side to side and the head tilts along. With Chest Bounce on, the chest swings on every "
                      "dip too. With a song in the timeline the beat comes from it. It is added on top of the "
                      "animation you already have and can be removed with X")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return character.poll_rig(cls, context) is not None

    @registry.after_make(registry.DANCE)
    @character.transaction
    def execute(self, context):
        scene = context.scene
        rig = find_rig(context)
        try:
            period, beat, bpm, source = beat_grid(scene)
            style = dict(STYLES[scene.ky_bounce_style], side=-1.0 if scene.ky_bounce_flip else 1.0)
            chest = scene.ky_chest_bounce_strength if scene.ky_chest_bounce else 0.0
            facts = make_bounce(scene, rig, scene.frame_start, scene.frame_end, period, beat,
                                style, scene.ky_bounce_strength, scene.ky_bounce_half, chest,
                                phrasing=scene.ky_bounce_phrasing, blend_in=scene.ky_bounce_blend_in,
                                blend_out=scene.ky_bounce_blend_out)
        except (ValueError, OSError, RuntimeError) as error:
            self.report({"WARNING"}, "Bounce not made: %s" % error)
            return {"CANCELLED"}
        scene.ky_bounce_info = "%.1f BPM%s" % (bpm, " from %s" % source if source else "")
        note = " (kept your pose with %d keys)" % facts["kept_keys"] if facts["kept_keys"] else ""
        note += ", chest swings on the beat" if facts["chest"] else ""
        if facts["axes"]:
            note += ". Side (X) and Up-down (Y) follow your keys"
        if facts["legs_kept"]:
            note += ". The legs stay FK and in their pose: they bend a little on every dip so the feet stay put"
        self.report({"INFO"}, "Bounce at %s, frames %d-%d%s" % (scene.ky_bounce_info, scene.frame_start,
                                                               scene.frame_end, note))
        return {"FINISHED"}


class KYOUSHVI_OT_KeyDanceAxis(Operator):
    bl_idname = "kyoushvi.key_dance_axis"
    bl_label = "Key"
    bl_description = ("Key this value at the current frame, so the dance changes here (for example Side 0 = only up "
                      "and down from this frame). Then click Update Dance")
    bl_options = {"REGISTER", "UNDO"}

    axis: bpy.props.EnumProperty(items=[(prop, label, "") for prop, label, _tip in AXES])

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and has_axes(rig)

    def execute(self, context):
        rig = find_rig(context)
        owner = axes_owner(rig)
        owner.keyframe_insert('["%s"]' % self.axis, frame=context.scene.frame_current, group="Dance")
        return {"FINISHED"}


class KYOUSHVI_OT_ClearBounce(Operator):
    bl_idname = "kyoushvi.clear_bounce"
    bl_label = "Clear Dance"
    bl_description = "Remove the dance, its chest swing included. Your own animation is left as it was"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and bounce_strip(rig) is not None

    @registry.after_clear(registry.DANCE)
    @character.transaction
    def execute(self, context):
        clear_bounce(find_rig(context))   # the chest swing is part of the layer: it goes with it
        context.scene.frame_set(context.scene.frame_current)
        return {"FINISHED"}


def _update_strength(scene, _context):
    """The Strength slider is the picked character's (a per-character setting): only its dance changes."""
    rig = rig_settings.shown(scene) or character.scene_rig(scene)
    if rig is not None:
        apply_strength(rig, scene.ky_bounce_strength)


def _strength_step(rig):
    """Migration: a dance made before S1-31 had one Strength for every character; the rig keeps the one its layer
    was given, so picking it shows that one."""
    if bounce_strip(rig) is None or "bounce_strength" in rig_settings.values(rig):
        return 0
    strength = strength_of(rig)
    if strength is None:
        return 0
    rig_settings.set(rig, "bounce_strength", min(max(strength, 0.0), 2.0))
    return 1


@bpy.app.handlers.persistent
def _drop_pending(*_args):
    """Another file opens: chest rebuilds waiting for a drag to end belong to the old file's characters."""
    _pending.clear()


_CLASSES = (KYOUSHVI_OT_MakeBounce, KYOUSHVI_OT_KeyDanceAxis, KYOUSHVI_OT_ClearBounce)
_SCENE_PROPERTIES = {
    "ky_bounce_style": bpy.props.EnumProperty(
        name="Dance Style", default="GROOVE", description="How the character moves to the beat",
        items=[("GROOVE", "Groove", "Dip on each beat and sway side to side, head tilting along"),
               ("HYPE", "Hype", "Bounce hard on every beat"),
               ("CHILL", "Chill", "Small dips, more swaying"),
               ("BOP", "Bop", "Head bop: on every beat the head dips, nods and tilts to one side, the chest leans in"),
               ("SWAY", "Lean", "Lean left and right on the beats, hardly any dip"),   # U-04: hair Sway is Breeze
               ("NOD", "Nod", "A small nod on the beat, for talking or singing")]),
    "ky_bounce_flip": bpy.props.BoolProperty(
        name="Flip", default=False, description="Tilt to the other side (for Bop) and start the lean the other way"),
    "ky_bounce_follow": bpy.props.BoolProperty(
        name="Follow the Song", default=True,
        description="Read the tempo and the beats from the audio in the timeline"),
    "ky_bounce_bpm": bpy.props.FloatProperty(
        name="BPM", default=120.0, min=40.0, max=220.0,
        description="Beats per minute, when there is no song to follow"),
    "ky_bounce_half": bpy.props.BoolProperty(
        name="Half Time", default=False, description="Dip on every other beat (for fast songs)"),
    "ky_bounce_strength": bpy.props.FloatProperty(
        name="Strength", default=1.0, min=0.0, max=2.0, update=_update_strength,
        description="How big the bounce is, the chest's swing included. Changes the bounce right away"),
    "ky_bounce_phrasing": bpy.props.FloatProperty(
        name="Phrasing", default=PHRASING_DEFAULT, min=0.0, max=1.0,
        description="Downbeat accent and gentle bar-to-bar variation so bars do not repeat identically (0 = plain)"),
    "ky_bounce_blend_in": bpy.props.FloatProperty(
        name="Blend In", default=BLEND_DEFAULT, min=0.0, max=5.0, unit="TIME_ABSOLUTE", precision=2, step=10,
        description="Seconds at the start of the dance to ease in from the character's pose"),
    "ky_bounce_blend_out": bpy.props.FloatProperty(
        name="Blend Out", default=BLEND_DEFAULT, min=0.0, max=5.0, unit="TIME_ABSOLUTE", precision=2, step=10,
        description="Seconds at the end of the dance to ease back to the character's pose"),
    "ky_bounce_info": bpy.props.StringProperty(default=""),
}


_STEP = "dance strength per character"
_PROXIES = ("ky_bounce_strength", "ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out")


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name in _PROXIES:
        rig_settings.proxy(name, "dance")   # each character keeps its own Strength, Phrasing and Blend (S1-31, Q-02)
    from setup_wizard.kyoushvi import migrate
    migrate.add_step(_STEP, _strength_step, lambda n: "%d dance%s keep%s its own Strength" % (
        n, "" if n == 1 else "s", "s" if n == 1 else ""))
    if _drop_pending not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(_drop_pending)


def unregister():
    if _drop_pending in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_drop_pending)
    if bpy.app.timers.is_registered(_on_timer):
        bpy.app.timers.unregister(_on_timer)
    _pending.clear()
    from setup_wizard.kyoushvi import migrate
    migrate.remove_step(_STEP)
    for name in reversed(_PROXIES):
        rig_settings.drop(name)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
