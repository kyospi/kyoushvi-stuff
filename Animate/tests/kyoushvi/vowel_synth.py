# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Synthetic sung vowels with known formants, for the lipsync tests (R2).

Source-filter synthesis: the harmonics of a gliding, vibrato pitch (falling 6 dB per octave, like a voice
after lip radiation) are shaped by four vocal tract resonances. Formants are Japanese vowel averages of
adult men and women from published measurements (rounded), so the classifier is not tested against its
own table. Each segment gets its own small random formant offset, pitch glide and breath noise.
Only numpy is needed (Blender's Python has it).
"""
import numpy as np

RATE = 44100
VOWELS = ("A", "I", "U", "E", "O")
# (F1, F2, F3, F4) in Hz.
FORMANTS = {
    "male": {"A": (750, 1220, 2600, 3500), "I": (290, 2230, 3000, 3700), "U": (340, 1360, 2350, 3400),
             "E": (480, 1920, 2550, 3500), "O": (470, 860, 2500, 3400)},
    "female": {"A": (930, 1470, 2900, 4100), "I": (340, 2830, 3400, 4300), "U": (375, 1630, 2750, 4000),
               "E": (570, 2400, 3000, 4200), "O": (555, 1020, 2850, 4000)},
}
BANDWIDTHS = (80.0, 100.0, 140.0, 200.0)
# Sung pitch ranges (Hz): low to high note of a glide.
PITCH = {"male": (100.0, 260.0), "female": (200.0, 540.0)}


def _tract(freq, formants):
    """Magnitude of a cascade of resonators (1 at 0 Hz) at the frequencies `freq`."""
    gain = np.ones_like(freq)
    for centre, bandwidth in zip(formants, BANDWIDTHS):
        half = bandwidth / 2.0
        gain *= (centre ** 2 + half ** 2) / np.sqrt(((freq - centre) ** 2 + half ** 2) *
                                                    ((freq + centre) ** 2 + half ** 2))
    return gain


NEUTRAL = {"male": (500, 1500, 2500, 3500), "female": (600, 1750, 2850, 4100)}   # the schwa: a vowel let go


def vowel(voice, name, seconds, f0_from, f0_to, rng, scale=1.0, reduce=0.0):
    """One sung vowel: pitch glides from f0_from to f0_to (Hz) with a 5.5 Hz vibrato. `reduce` 0..1: how far
    its formants slide toward the neutral vowel (short, unstressed syllables in fast singing)."""
    count = int(seconds * RATE)
    t = np.arange(count) / RATE
    f0 = f0_from * (f0_to / f0_from) ** (t / max(seconds, 1e-6))
    f0 = f0 * (1.0 + 0.015 * np.sin(2 * np.pi * 5.5 * t + rng.uniform(0, 6.28)))
    phase = 2 * np.pi * np.cumsum(f0) / RATE
    target = [f + (n - f) * reduce for f, n in zip(FORMANTS[voice][name], NEUTRAL[voice])]
    formants = [f * scale * (1.0 + rng.normal(0.0, 0.03)) for f in target]
    out = np.zeros(count)
    for k in range(1, int(5200.0 / min(f0_from, f0_to)) + 1):
        freq = k * f0
        amp = _tract(freq, formants) / k * (freq < 5200.0)
        out += amp * np.sin(k * phase + rng.uniform(0, 6.28))
    noise = np.fft.irfft(np.fft.rfft(rng.normal(0.0, 1.0, count)) *
                         _tract(np.fft.rfftfreq(count, 1.0 / RATE), formants), count)
    out += noise * 0.02 * out.std() / max(noise.std(), 1e-9)
    ramp = np.minimum(1.0, np.minimum(t, seconds - t) / 0.03)
    return out * ramp


def song(voice, seed=1, repeats=2, seconds=0.7, gap=0.2, scale=1.0, pitch=None):
    """All five vowels `repeats` times (rising, then falling pitch), with silences between. `pitch`: (low,
    high) Hz instead of the voice's usual range (a tenor belting, an alto singing low).
    Returns (mono 44.1 kHz signal, [(vowel, start s, end s), ...])."""
    rng = np.random.default_rng(seed)
    low, high = pitch or PITCH[voice]
    parts, truth, at = [np.zeros(int(gap * RATE))], [], gap
    for rep in range(repeats):
        for name in VOWELS:
            a, b = (low, high) if rep % 2 == 0 else (high, low)
            # each segment covers a different stretch of the singer's range
            start = a * (b / a) ** rng.uniform(0.0, 0.3)
            end = a * (b / a) ** rng.uniform(0.7, 1.0)
            parts.append(vowel(voice, name, seconds, start, end, rng, scale))
            truth.append((name, at, at + seconds))
            at += seconds
            parts.append(np.zeros(int(gap * RATE)))
            at += gap
    signal = np.concatenate(parts)
    return 0.5 * signal / np.abs(signal).max(), truth


def phrase(voice, tokens, seed=1, scale=1.0, pitch=None, syllable=(0.16, 0.34), breath_every=7, reduce=(0.0, 0.0),
           bleed=0.0):
    """Singing as in a song: short syllables one after the other (legato, a 25 ms crossfade between vowels), a
    short consonant dip before some of them, the lips closed for 60 ms on "M" tokens, and a breath (0.25 s
    silence) every `breath_every` syllables. `tokens`: as lyrics.syllables gives them ("V" with a vowel, "M",
    "N"; "N" is sung as a short hum). `reduce`: (low, high) share each vowel slides toward the neutral vowel
    (real fast singing); `bleed`: level of the music left in a separated vocal stem (a chord and noise), relative
    to the voice. Returns (signal, [(vowel, start s, end s)], [(start s, end s) of the closed lips])."""
    rng = np.random.default_rng(seed)
    low, high = pitch or PITCH[voice]
    out = [np.zeros(int(0.3 * RATE))]
    at, truth, closures = 0.3, [], []
    fade = int(0.025 * RATE)
    sung = 0
    for token in tokens:
        if token["kind"] == "M":
            gap = 0.06
            out.append(np.zeros(int(gap * RATE)))
            closures.append((at, at + gap))
            at += gap
            continue
        if token["kind"] == "N":
            hum = vowel(voice, "U", 0.08, low * 1.2, low * 1.2, rng, scale) * 0.15
            out.append(hum)
            at += 0.08
            continue
        seconds = rng.uniform(*syllable)
        note = low * (high / low) ** rng.uniform(0.1, 0.9)
        part = vowel(voice, token["vowel"], seconds, note, note * rng.uniform(0.94, 1.06), rng, scale,
                     reduce=rng.uniform(*reduce))
        if sung and rng.random() < 0.5:    # a consonant before the vowel: a short quieter onset
            dip = int(0.04 * RATE)
            part[:dip] *= np.linspace(0.15, 1.0, dip)
        if len(out[-1]) > fade and out[-1].any():   # legato: overlap the end of the vowel before
            part[:fade] *= np.linspace(0.0, 1.0, fade)
            out[-1][-fade:] *= np.linspace(1.0, 0.0, fade)
            joined = out[-1][-fade:] + part[:fade]
            out[-1] = np.concatenate([out[-1][:-fade], joined])
            part = part[fade:]
            start = at - fade / RATE
        else:
            start = at
        out.append(part)
        truth.append((token["vowel"], start, start + seconds))
        at = start + seconds
        sung += 1
        if token.get("line_end") or sung % breath_every == 0:
            out.append(np.zeros(int(0.25 * RATE)))
            at += 0.25
    out.append(np.zeros(int(0.3 * RATE)))
    signal = np.concatenate(out)
    if bleed:
        t = np.arange(len(signal)) / RATE
        chord = sum(np.sin(2 * np.pi * f * t) for f in (110.0, 164.8, 220.0, 277.2))
        hiss = rng.normal(0.0, 1.0, len(signal))
        level = np.sqrt(np.mean(signal[signal != 0] ** 2))
        signal = signal + bleed * level * (0.7 * chord / np.sqrt(np.mean(chord ** 2)) + 0.3 * hiss)
    return 0.5 * signal / np.abs(signal).max(), truth, closures


def frame_truth(truth, fps, frames, margin=0.12):
    """Per frame: the vowel sung there, or None near segment edges and in silences."""
    labels = [None] * frames
    for frame in range(frames):
        t = frame / fps
        for name, start, end in truth:
            if start + margin <= t <= end - margin:
                labels[frame] = name
    return labels


def accuracy(vowels, labels):
    """{vowel: share of its frames where it has the largest weight}."""
    hits = {v: [0, 0] for v in VOWELS}
    for weights, label in zip(vowels, labels):
        if label is None:
            continue
        hits[label][1] += 1
        if weights is not None and max(weights, key=weights.get) == label:
            hits[label][0] += 1
    return {v: (h / n if n else 0.0) for v, (h, n) in hits.items()}
