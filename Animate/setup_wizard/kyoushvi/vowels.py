# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Which vowel is sung, frame by frame, in a vocal track (R1.8, rewritten in R2). Only numpy, no bpy.

R1.8 read the two lowest resonances of the voice (formants F1 and F2) with linear prediction straight on the
audio and compared them with one fixed table. Kyoushvi rarely saw "O" on real songs. Two reasons, both fixed:
- Sung notes are high: a 450 Hz note has its harmonics 450 Hz apart, and linear prediction on the audio locks
  onto single harmonics instead of the resonances between them. O, whose F1 and F2 lie close together, came
  out as one peak and so as A or U. Now the pitch is found first (YIN), the level of every harmonic is read off
  the spectrum, a smooth envelope is drawn through those levels, and the resonances are read off that
  envelope (linear prediction on the envelope, order 8).
- One table does not fit every singer: a deep voice has all its resonances lower (its A looks like a light
  voice's O). So the formants are normalised per recording: one scale for the whole recording (the singer's
  vocal tract length, as in Nearey's log-mean normalisation) is fitted to all its voiced frames, close to what
  the singer's pitch suggests, and every frame is judged with it. Unlike a z-score of F1/F2 per recording
  (Lobanov), this does not assume the song uses every vowel equally often.
A resonance below the sung note cannot be seen (no harmonic there): F1 is compared only down to the note.
Spec: docs/kyoushvi/specs/R1.md (R1.8, R2 update).
"""
import math

import numpy as np

VOWELS = ("A", "I", "U", "E", "O")
# Typical (F1, F2) in Hz of each vowel for a light adult voice; each recording is judged against one common
# scale of this table (its singer's). O is the only vowel with a low F2; A is O with everything ~1.45x higher.
FORMANTS = {"A": (750.0, 1300.0), "I": (320.0, 2400.0), "U": (360.0, 1400.0), "E": (520.0, 2000.0),
            "O": (520.0, 900.0)}
SIGMA = (0.21, 0.17)      # how far (natural log) F1 and F2 of one vowel spread around the table
SCALES = np.geomspace(0.80, 1.32, 43)    # singer scales tried per recording
SCALE_RANGE = 1.18        # ... within this factor of the scale the pitch suggests
FIT_CAP = 6.0             # a frame that fits no vowel well does not decide the singer scale
SHARP = 0.75              # vowel shares: exp(-SHARP * squared distance)
RATE = 11025              # analysis sample rate: everything that matters is below 5 kHz
WINDOW = 512              # samples per frame (46 ms)
GATE_DB = 22.0            # quieter than the loud singing (95th percentile) by this much = silence
# Vocal stems separated from a song keep breaths and a little of the music; measured on two of Kyoushvi's
# stems, they sit 20-30 dB under the singing, so the gate is relative to the singing level.
TOP = 4500.0              # highest harmonic read (Hz)
ORDER = 12                # linear prediction order on the envelope, for notes up to 200 Hz ...
ORDER_HIGH = 10           # ... and from 400 Hz (fewer harmonics, less detail to follow)
EMPHASIS = 6.0            # dB per octave added to the harmonics, so the weaker upper resonances count too
SKIP = 1.5                # cost of reading past a clear resonance (squared spreads)
JOIN = 1.0                # cost of joining two resonances into one F1
BROAD = 0.5               # cost of taking a broad resonance as F2
_FFT = 2048
_BIN = RATE / _FFT
_ENVELOPE = 1024          # points of the envelope drawn through the harmonics
_GRID = np.fft.rfftfreq(_ENVELOPE, 1.0 / RATE)
_FLOOR = 40.0             # harmonics more than this many dB under the strongest one count as this low
_BELOW = 24.0             # the envelope falls this many dB from the first harmonic down to 0 Hz
_LONGEST = int(RATE / 70.0)      # longest pitch period looked for (70 Hz)
_SHORTEST = int(RATE / 1100.0)   # shortest (1100 Hz)
_YIN_THRESHOLD = 0.15
_APERIODIC = 0.35                # above this a frame has no clear pitch (breath, consonant, noise)
_TABLE = np.log(np.array([FORMANTS[v] for v in VOWELS]))               # [vowel, 2]


def resample(signal, rate, target):
    """To `target` Hz: a short low-pass filter against aliasing, then linear interpolation. (A whole-song FFT
    took about 5 s for a 3-minute stereo mp3; this takes well under 1 s.)"""
    signal = np.asarray(signal, dtype=np.float64)
    if abs(rate - target) <= 1.0 or len(signal) < 2:
        return signal
    ratio = rate / target
    if ratio > 1.0:
        cutoff = 0.45 / ratio                                   # cycles per input sample
        taps = np.arange(63) - 31.0
        kernel = 2.0 * cutoff * np.sinc(2.0 * cutoff * taps) * np.hamming(63)
        signal = np.convolve(signal, kernel / kernel.sum(), mode="same")
    positions = np.arange(0.0, len(signal) - 1, ratio)
    return np.interp(positions, np.arange(len(signal)), signal)


def pitches(segments):
    """Pitch in Hz of every row of `segments` (YIN: the first period at which the sound repeats itself
    well), or 0 where there is no clear pitch."""
    span = segments.shape[1] - _LONGEST
    size = 1 << int(math.ceil(math.log2(segments.shape[1] + span)))
    head = segments[:, :span]
    corr = np.fft.irfft(np.conj(np.fft.rfft(head, size)) * np.fft.rfft(segments, size), size)[:, :_LONGEST + 1]
    energy = np.concatenate([np.zeros((len(segments), 1)), np.cumsum(segments ** 2, axis=1)], axis=1)
    shifted = energy[:, span:span + _LONGEST + 1] - energy[:, :_LONGEST + 1]   # sum of x[j+lag]^2, j < span
    diff = np.maximum(energy[:, span:span + 1] + shifted - 2.0 * corr, 0.0)
    lags = np.arange(_LONGEST + 1)
    cumulative = np.cumsum(diff[:, 1:], axis=1)
    normal = np.ones_like(diff)
    normal[:, 1:] = diff[:, 1:] * lags[1:] / np.maximum(cumulative, 1e-12)
    found = np.zeros(len(segments))
    for row, curve in enumerate(normal):
        below = np.flatnonzero(curve[_SHORTEST:] < _YIN_THRESHOLD)
        if len(below):
            lag = _SHORTEST + below[0]
            while lag < _LONGEST and curve[lag + 1] < curve[lag]:
                lag += 1
        else:
            lag = _SHORTEST + int(np.argmin(curve[_SHORTEST:]))
            if curve[lag] > _APERIODIC:
                continue
        if 0 < lag < _LONGEST:   # parabola through the three points around the dip
            a, b, c = curve[lag - 1], curve[lag], curve[lag + 1]
            bend = a - 2.0 * b + c
            lag = lag + (0.5 * (a - c) / bend if bend > 1e-12 else 0.0)
        found[row] = RATE / lag
    return found


def harmonics(spectrum, pitch):
    """(frequencies, levels in dB) of the harmonics of `pitch` up to TOP, read off a dB spectrum."""
    count = int(min(TOP, RATE / 2.0 - pitch) // pitch)
    if count < 3:
        return None
    k = np.arange(1, count + 1)
    reach = max(1.0, 0.25 * pitch / _BIN)
    lo = np.maximum(np.rint(k * pitch / _BIN - reach).astype(int), 0)
    hi = np.rint(k * pitch / _BIN + reach).astype(int) + 1
    edges = np.empty(2 * count, dtype=int)
    edges[0::2], edges[1::2] = lo, hi
    levels = np.maximum.reduceat(spectrum, edges)[0::2]
    return k * pitch, np.maximum(levels, levels.max() - _FLOOR)


def _predictor(r, order):
    """Linear prediction coefficients from an autocorrelation (Levinson-Durbin), or None if unstable."""
    a = np.zeros(order + 1)
    a[0], error = 1.0, r[0]
    for i in range(1, order + 1):
        k = -(r[i] + a[1:i] @ r[i - 1:0:-1]) / error
        a[1:i + 1] = a[1:i + 1] + k * a[i - 1::-1][:i]
        error *= 1.0 - k * k
        if error <= 0:
            return None
    return a


def resonances(freqs, levels, pitch):
    """[(frequency, bandwidth, level dB)] of the resonances of one frame, low to high, from its harmonics.
    A smooth envelope is drawn through the harmonic levels (tilted up EMPHASIS dB per octave, falling below
    the first harmonic), and a linear predictor is fitted to that envelope: unlike peaks of the envelope, two
    close resonances (O) stay two. Fewer harmonics (higher notes) get a lower order."""
    levels = levels + EMPHASIS * np.log2(freqs / freqs[0])
    f = np.concatenate([[0.0], freqs, [RATE / 2.0]])
    level = np.concatenate([[levels[0] - _BELOW], levels, [levels[-1] - 30.0]])
    db = np.interp(_GRID, f, level)
    t = min(1.0, max(0.0, (pitch - 200.0) / 200.0))
    order = int(round((ORDER * (1.0 - t) + ORDER_HIGH * t) / 2.0)) * 2
    a = _predictor(np.fft.irfft(10.0 ** ((db - db.max()) / 10.0))[:order + 1], order)
    if a is None:
        return []
    envelope = -20.0 * np.log10(np.abs(np.fft.rfft(a, _ENVELOPE)) + 1e-12)
    envelope -= envelope.max()
    found = []
    for z in np.roots(a):
        if z.imag > 0:
            freq = math.atan2(z.imag, z.real) * RATE / (2.0 * math.pi)
            found.append((freq, -math.log(abs(z)) * RATE / math.pi,
                          float(envelope[min(int(round(freq / _GRID[1])), len(envelope) - 1)])))
    return sorted(found)


def _clear(root):
    """0..1: how much a resonance looks like a real formant (narrow and loud) rather than the envelope's
    shape between two of them."""
    _freq, bandwidth, level = root
    return min(1.0, max(0.0, (900.0 - bandwidth) / 600.0)) * min(1.0, max(0.0, (level + 22.0) / 12.0))


def candidates(roots, pitch):
    """[(F1, F2, cost)]: ways to read F1 and F2 off the resonances, each with a cost in squared spreads for
    what it assumes. The vowel table decides between them (analysis by template):
    - the first two clear resonances (cost 0);
    - skipping one (a pole that only shapes the valley between F1 and F2, or a stray one below F1): costs
      SKIP times how clear the skipped one is;
    - joining the first two into one F1 (an F1 between two harmonics of a high note splits in two): costs
      JOIN, more when both are narrow;
    - with only one clear resonance, the narrowest broad one as F2 (a faint F2, as in U)."""
    usable = [r for r in roots if max(150.0, 0.6 * pitch) < r[0] < 3500.0]
    clear = [r for r in usable if r[1] < 900.0]
    found = []
    for i in range(min(2, len(clear))):
        for j in range(i + 1, min(i + 3, len(clear))):
            if clear[j][0] < 1.2 * clear[i][0]:
                continue
            skipped = sum(_clear(clear[k]) for k in range(j) if k != i)
            found.append((clear[i][0], clear[j][0], SKIP * skipped))
    if len(clear) >= 3 and clear[1][0] < 1.7 * clear[0][0]:
        narrow = min(1.0, max(0.0, (400.0 - min(clear[0][1], clear[1][1])) / 300.0))
        joined = math.sqrt(clear[0][0] * clear[1][0])
        if clear[2][0] > 1.2 * joined:
            found.append((joined, clear[2][0], JOIN * (1.0 + 2.0 * narrow)))
    if clear and not any(c[0] == clear[0][0] for c in found):
        broad = [r for r in usable if r[0] > 1.2 * clear[0][0] and r[1] < 3000.0]
        if broad:
            found.append((clear[0][0], min(broad, key=lambda r: r[1])[0], BROAD))
    return found


def distances(measured, heights, scales=SCALES):
    """How far each frame is from each vowel at each singer scale, in spreads squared: [frame, scale, vowel].
    `measured`: per frame a list of (F1, F2, cost) readings (see candidates); each vowel takes the reading
    that fits it best, cost included. `heights`: pitch of each frame. F1 is compared only down to the note
    (85 % of the pitch): below it there is no harmonic to show where F1 is."""
    rows = np.array([(n, f1, f2, cost) for n, readings in enumerate(measured) for f1, f2, cost in readings])
    owner = rows[:, 0].astype(int)
    logs = np.log(rows[:, 1:3])                                              # [r, 2]
    centre = _TABLE[None, None, :, :] + np.log(scales)[None, :, None, None]  # [1, S, V, 2]
    floor = np.log(0.85 * np.asarray(heights, dtype=float)[owner])[:, None, None]
    f1 = np.maximum(logs[:, None, None, 0], floor) - np.maximum(centre[..., 0], floor)
    f2 = logs[:, None, None, 1] - centre[..., 1]
    each = (f1 / SIGMA[0]) ** 2 + (f2 / SIGMA[1]) ** 2 + rows[:, 3, None, None]
    table = np.full((len(measured), len(scales), len(VOWELS)), np.inf)
    np.minimum.at(table, owner, each)
    return table


def expected_scale(pitch):
    """The singer scale to expect from the typical pitch (Hz) of a recording: deep voices (around 150 Hz)
    have longer vocal tracts than light ones (300 Hz and up)."""
    t = min(1.0, max(0.0, math.log(pitch / 150.0) / math.log(2.0)))
    return math.exp((1.0 - t) * math.log(0.94) + t * math.log(1.12))


def singer_scale(table, pitch):
    """Index of the singer scale that fits all frames best (each frame takes its nearest vowel), within
    SCALE_RANGE of what the pitch suggests. Uniform scaling maps the vowels partly onto each other (a deep
    voice's A is a light voice's O), so the fit alone cannot always tell; the pitch settles it.
    `table`: [frame, scale, vowel]."""
    totals = np.minimum(table.min(axis=2), FIT_CAP).sum(axis=0)
    expected = expected_scale(pitch)
    totals[np.abs(np.log(SCALES / expected)) > math.log(SCALE_RANGE)] = np.inf
    return int(np.argmin(totals))


def shares(distance):
    """{vowel: share} from one frame's distances [vowel]."""
    weights = np.exp(-SHARP * (distance - distance.min()))
    weights = weights / weights.sum()
    return {v: float(w) for v, w in zip(VOWELS, weights)}


def measure(mono, rate, fps):
    """What the voice gives per frame, before any smoothing: {"count", "opening" (0..1 from loudness, as an
    array), "distance" ({frame: [vowel] distances in spreads squared, at the singer's scale}), "facts"}.
    facts: {"scale": singer scale found (1 = the table as written), "voiced": frames judged, "pitch": median
    pitch of the judged frames in Hz}. Lipsync from lyrics (lyrics.py) aligns its syllables to this."""
    mono = resample(mono, rate, RATE)
    hop = RATE / fps
    count = int(len(mono) / hop) + 1
    padded = np.concatenate([np.zeros(WINDOW), mono, np.zeros(WINDOW)])
    starts = (np.arange(count) * hop).astype(int) + WINDOW // 2
    segments = padded[starts[:, None] + np.arange(WINDOW)[None, :]]
    loudness = 10.0 * np.log10((segments ** 2).mean(axis=1) + 1e-12)
    facts = {"scale": 1.0, "voiced": 0, "pitch": 0.0}
    result = {"count": count, "opening": np.zeros(count), "distance": {}, "facts": facts}
    if loudness.max() < -90.0:
        return result
    top = np.percentile(loudness, 95)
    gate = top - GATE_DB
    result["opening"] = np.clip((loudness - gate) / max(top - gate, 1e-6), 0.0, 1.0) ** 1.2
    frames, measured, heights = [], [], []
    loud = np.flatnonzero(loudness > gate)
    if len(loud):
        found = pitches(segments[loud])
        spectra = 20.0 * np.log10(np.abs(np.fft.rfft(segments[loud] * np.hanning(WINDOW), _FFT)) + 1e-9)
        for row, frame in enumerate(loud):
            if found[row] <= 0:
                continue
            heard = harmonics(spectra[row], found[row])
            readings = candidates(resonances(heard[0], heard[1], found[row]), found[row]) if heard else []
            if readings:
                frames.append(frame)
                measured.append(readings)
                heights.append(found[row])
    if frames:
        table = distances(measured, heights)
        facts["pitch"] = float(np.median(heights))
        index = singer_scale(table, facts["pitch"])
        facts["scale"] = float(SCALES[index])
        facts["voiced"] = len(frames)
        result["distance"] = dict(zip(frames, table[:, index, :]))
    return result


def smooth_opening(opening, fps, closed=None):
    """The mouth opening per frame, eased: it opens fast and closes a little slower. `closed`: frames where the
    lips meet (lyrics: m, b, p) close at once."""
    attack, release = min(1.0, 0.75 * 24.0 / fps), min(1.0, 0.45 * 24.0 / fps)
    smooth = np.zeros(len(opening))
    level = 0.0
    for frame, target in enumerate(opening):
        if closed is not None and closed[frame]:
            level = target       # the lips meet at once
        else:
            level += (target - level) * (attack if target > level else release)
        smooth[frame] = level
    return smooth


def blend_vowels(vowels, fps):
    """Vowel shares per frame, blended over about two frames (at 24 fps)."""
    blended, current = [], dict(vowels[0])
    blend = min(1.0, 0.55 * 24.0 / fps)
    for weights in vowels:
        current = {v: current[v] + (weights[v] - current[v]) * blend for v in VOWELS}
        blended.append(current)
    return blended


LEAD = 1.0 / 30.0         # s the mouth takes its vowel's shape before the vowel is heard (about a frame)


def lead(vowels, fps):
    """Vowel shares per frame, LEAD earlier: lips get to a shape just before its sound, as animators key them
    (measured on synthetic singing, R3: 2-4 % more frames right, both with and without lyrics)."""
    frames = max(1, int(round(LEAD * fps)))
    if not vowels or frames >= len(vowels):
        return vowels
    return vowels[frames:] + [vowels[-1]] * frames


def analyse_signal(mono, rate, fps):
    """Per frame: (mouth open 0..1 as an array, [{vowel: share} per frame], facts) for a mono signal (see
    measure for facts)."""
    measured = measure(mono, rate, fps)
    count, facts = measured["count"], measured["facts"]
    if not measured["opening"].any():
        return np.zeros(count), [None] * count, facts
    vowels = []
    previous = {v: (1.0 if v == "A" else 0.0) for v in VOWELS}
    by_frame = measured["distance"]
    for frame in range(count):
        if frame in by_frame:
            previous = shares(by_frame[frame])
        vowels.append(previous)
    return smooth_opening(measured["opening"], fps), blend_vowels(vowels, fps), facts
