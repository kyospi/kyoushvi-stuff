# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Lipsync from lyrics: the vowels come from the words, their timing from the voice (Kyoushvi, 18 Nov 2026).

From audio alone the lipsync has to guess which vowel is sung in every frame, and that guess is what misses
most (short syllables, high notes, glides between vowels, O/U and E/I that sound alike). With the lyrics the
order of the vowels is known; the voice only has to tell *when* each syllable is sung. The lyrics also give
what cannot be heard at all: the lips meeting on m, b and p.
- `syllables(text)`: the lyrics as tokens: a vowel (A I U E O), "M" (lips closed: m/b/p before a vowel, kana
  ma/ba/pa rows) or "N" (mouth nearly closed: kana n). Romaji, Indonesian and pinyin are read letter by letter
  (a doubled vowel is one long vowel; "y" before a consonant or at the end of a word is I); hiragana and
  katakana by their vowel column (small ya/yu/yo join the syllable before, the long mark lengthens it). English
  is read the same way, which is only an approximation. Kanji/hanzi cannot be read: they are counted.
- `align(tokens, measured, fps)`: a Viterbi alignment of the tokens to the frames of `vowels.measure`: states
  in order [pause?, token 1, pause?, token 2, ...], every vowel at least two frames, pauses may be skipped. A
  vowel scores by how well the frame's resonances fit it and by being voiced; a pause or closed lips score by
  being quiet.
- `render(path, measured, fps)`: per frame mouth opening and vowel shares, as the audio lipsync gives them.
Only numpy: no bpy (the tests run it with plain Python).
"""
import unicodedata

import numpy as np

VOWELS = ("A", "I", "U", "E", "O")
_LETTERS = {"a": "A", "i": "I", "u": "U", "e": "E", "o": "O", "ü": "U"}
_LIPS = set("mbp")
# Kana by vowel column; the rows whose consonant closes the lips (m, b, p) are listed apart.
_KANA = {
    "A": "あかさたなはやらわがざだぁアカサタナハヤラワガザダァ",
    "I": "いきしちにひりぎじぢぃイキシチニヒリギジヂィ",
    "U": "うくすつぬふゆるぐずづぅウクスツヌフユルグズヅゥヴ",
    "E": "えけせてねへれげぜでぇエケセテネヘレゲゼデェ",
    "O": "おこそとのほよろをごぞどぉオコソトノホヨロヲゴゾドォ",
}
_KANA_LIPS = {
    "A": "まばぱマバパ", "I": "みびぴミビピ",
    "U": "むぶぷムブプ", "E": "めべぺメベペ",
    "O": "もぼぽモボポ",
}
_SMALL_Y = {"ゃ": "A", "ゅ": "U", "ょ": "O", "ャ": "A", "ュ": "U", "ョ": "O"}
_KANA_N = "んン"
_LONG = "ー"
_SKIP_KANA = "っッ"   # small tsu: a short stop, no vowel of its own
_VOWEL_OF = {char: vowel for vowel, chars in _KANA.items() for char in chars}
_LIPS_OF = {char: vowel for vowel, chars in _KANA_LIPS.items() for char in chars}

# Viterbi scores (log units)
_STEP = 0.4          # cost of moving on to the next state (fewer, longer states win over flicker)
_QUIET = 0.08        # opening below this is a quiet frame
_SILENT_VOWEL = 3.0  # a vowel on a quiet frame costs this much
_SHARP = 0.75        # as vowels.SHARP: a frame's fit to a vowel is -_SHARP * its distance (relative to the best)
_FIT_CAP = 6.0       # a misfit costs at most this (one odd frame cannot outweigh the syllable)
_BREATH = 0.3        # a quiet frame right after a line of the lyrics: likely the singer's breath
_AROUND = 4          # frames each side a dip is measured against


def _plain(text):
    """Lower case, accents taken off Latin letters (ā -> a), kana kept."""
    out = []
    for char in text.lower():
        if char in _VOWEL_OF or char in _LIPS_OF or char in _SMALL_Y or char in _KANA_N or char in _LONG + _SKIP_KANA:
            out.append(char)
            continue
        decomposed = unicodedata.normalize("NFKD", char)
        base = "".join(c for c in decomposed if not unicodedata.combining(c))
        out.append("ü" if char == "ü" else (base or char))
    return "".join(out)


def syllables(text):
    """(tokens, skipped): tokens are dicts {"kind": "V"|"M"|"N", "vowel": A..O or None, "line_end": bool};
    `skipped` counts letters that could not be read (kanji, hanzi, other scripts)."""
    tokens, skipped = [], 0
    for line in text.splitlines():
        line = _plain(line)
        before = len(tokens)
        for word in line.replace("-", " ").split():
            chars = [c for c in word if c.isalpha() or c in _LONG + _SKIP_KANA]
            for index, char in enumerate(chars):
                after = chars[index + 1] if index + 1 < len(chars) else ""
                if char in _VOWEL_OF or char in _LIPS_OF:
                    if char in _LIPS_OF:
                        tokens.append({"kind": "M", "vowel": None, "line_end": False})
                    tokens.append({"kind": "V", "vowel": _VOWEL_OF.get(char) or _LIPS_OF[char], "line_end": False})
                elif char in _SMALL_Y:
                    if tokens and tokens[-1]["kind"] == "V":
                        tokens[-1]["vowel"] = _SMALL_Y[char]
                elif char in _KANA_N:
                    tokens.append({"kind": "N", "vowel": None, "line_end": False})
                elif char in _LONG + _SKIP_KANA:
                    continue
                elif char in _LETTERS or (char == "y" and after not in _LETTERS):
                    vowel = _LETTERS.get(char, "I")
                    previous = chars[index - 1] if index else ""
                    if previous == char and tokens and tokens[-1]["kind"] == "V":
                        continue          # a doubled vowel ("aa") is one long vowel
                    tokens.append({"kind": "V", "vowel": vowel, "line_end": False})
                elif char in _LIPS and (after in _LETTERS or after == "y"):
                    if not tokens or tokens[-1]["kind"] != "M":
                        tokens.append({"kind": "M", "vowel": None, "line_end": False})
                elif char.isascii():
                    continue              # other consonants: the mouth goes on to the next vowel
                else:
                    skipped += 1
        if len(tokens) > before:
            tokens[-1]["line_end"] = True
    while tokens and tokens[0]["kind"] != "V":   # lips closed before the first vowel do not show
        tokens.pop(0)
    return tokens, skipped


def _emissions(measured, count):
    """Per frame scores: vowels [5, T], pause [T], closed lips [T]. A pause wants a quiet frame; closed lips
    want a dip: a frame much quieter than the singing around it (in a stem with some music left, the lips
    meeting is a dip, not silence)."""
    opening = np.asarray(measured["opening"], dtype=float)[:count]
    fit = np.zeros((len(VOWELS), count))
    for frame, distance in measured["distance"].items():
        if frame < count:
            distance = np.asarray(distance, dtype=float)
            fit[:, frame] = -np.minimum(_SHARP * (distance - distance.min()), _FIT_CAP)
    # quiet: under the recording's own floor plus a margin (music left in a vocal stem never reaches silence)
    floor = float(np.percentile(opening, 10)) if len(opening) else 0.0
    quiet = opening < max(_QUIET, floor + _QUIET)
    vowel = fit + np.where(quiet, -_SILENT_VOWEL, np.minimum(opening, 0.6))[None, :]
    pause = np.where(quiet, 1.0, -3.0 * opening)
    padded = np.pad(opening, _AROUND, mode="edge")
    around = np.lib.stride_tricks.sliding_window_view(padded, 2 * _AROUND + 1).max(axis=1)
    # a dip counts with singing around it (inside a long breath everything is quiet: no dip there)
    dip = np.clip(1.0 - opening / np.maximum(around, 1e-6), 0.0, 1.0) * np.clip((around - 0.15) / 0.3, 0.0, 1.0)
    lips = np.maximum(3.0 * dip - 1.0, pause - 0.2)
    return vowel, pause, lips


def align(tokens, measured, fps):
    """The state of every frame: a list of (kind, vowel) with kind "V", "M", "N" or "P" (pause). Raises
    ValueError when the lyrics have more syllables than the audio can hold."""
    count = int(measured["count"])
    if not any(token["kind"] == "V" for token in tokens):
        raise ValueError("no vowels could be read in the lyrics (write kanji or hanzi in romaji or pinyin)")
    kinds, vowel_index, self_loop, skippable, breath = [], [], [], [], []

    def add(kind, vowel=None, loop=True, skip=False, line_end=False):
        kinds.append(kind)
        vowel_index.append(VOWELS.index(vowel) if vowel else -1)
        self_loop.append(loop)
        skippable.append(skip)
        breath.append(line_end)

    add("P", skip=True)
    for token in tokens:
        if token["kind"] == "V":
            add("V", token["vowel"], loop=False)      # every vowel at least two frames
            add("V", token["vowel"])
        else:
            # the lips meet for one frame (a longer hum is the pause after it): a closure lasting as long as a
            # breath would win a breath's silence over the real one (Kyoushvi's "kimi": ki and mi alike)
            add(token["kind"], loop=False)
        add("P", skip=True, line_end=token["line_end"])
    states = len(kinds)
    least = sum(1 for k, loop in zip(kinds, self_loop) if k != "P")
    if least > count:
        raise ValueError("the lyrics have %d syllables, more than the %d frames of audio can hold" % (
            sum(1 for t in tokens if t["kind"] == "V"), count))
    vowel_scores, pause_scores, lips_scores = _emissions(measured, count)
    vowel_index = np.array(vowel_index)
    is_vowel = vowel_index >= 0
    loops = np.array(self_loop)
    skip_before = np.array([False, False] + skippable[1:-1])   # j-2 -> j over a skippable pause at j-1
    emit = np.empty((states, count))
    emit[is_vowel] = vowel_scores[vowel_index[is_vowel]]
    emit[~is_vowel] = pause_scores[None, :]
    lips = np.array([k in ("M", "N") for k in kinds])
    emit[lips] = lips_scores[None, :]   # the lyrics say the lips meet here: a dip is them meeting
    breaths = np.array(breath)
    emit[breaths] += np.where(pause_scores > 0.0, _BREATH, 0.0)[None, :]   # singers breathe at line ends
    back = np.zeros((count, states), dtype=np.int8)
    score = np.full(states, -np.inf)
    score[0] = emit[0, 0]
    score[1] = emit[1, 0]
    for frame in range(1, count):
        stay = np.where(loops, score, -np.inf)
        one = np.concatenate([[-np.inf], score[:-1]]) - _STEP
        two = np.concatenate([[-np.inf, -np.inf], score[:-2]]) - _STEP
        two = np.where(skip_before, two, -np.inf)
        options = np.stack([stay, one, two])
        choice = options.argmax(axis=0)
        back[frame] = choice
        score = options[choice, np.arange(states)] + emit[:, frame]
    end = states - 1 if score[states - 1] >= score[states - 2] else states - 2
    path = [end]
    for frame in range(count - 1, 0, -1):
        path.append(path[-1] - int(back[frame, path[-1]]))
    path.reverse()
    return [(kinds[j], VOWELS[vowel_index[j]] if vowel_index[j] >= 0 else None) for j in path]


def render(path, measured, fps, smooth_opening, blend_vowels):
    """(mouth opening per frame, [{vowel: share}] per frame) from an aligned path. The opening follows the voice
    as in the audio lipsync; closed lips close the mouth at once, a nasal n nearly. `smooth_opening` and
    `blend_vowels` are vowels.py's (passed in: this module does not import it)."""
    opening = np.array(measured["opening"], dtype=float)[:len(path)]
    closed = np.zeros(len(path), dtype=bool)
    weights, current = [], {v: (1.0 if v == "A" else 0.0) for v in VOWELS}
    for frame, (kind, vowel) in enumerate(path):
        if kind == "V":
            current = {v: (1.0 if v == vowel else 0.0) for v in VOWELS}
        elif kind == "M":
            opening[frame] = 0.0
            closed[frame] = True
        elif kind == "N":
            opening[frame] = min(opening[frame], 0.2)
            closed[frame] = True
        weights.append(current)
    return smooth_opening(opening, fps, closed), blend_vowels(weights, fps)
