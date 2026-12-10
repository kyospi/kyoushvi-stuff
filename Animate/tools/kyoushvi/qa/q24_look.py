# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-24 image metrics: does the viewport match the render, and does the light on a character change what you see.

Spec: docs/kyoushvi/specs/Q-24.md. Findings SETUP-12 and SETUP-15 (AUDIT-10.json).

Every number here is measured on pictures, never on node values: an input that moves but leaves the image the same
scores 0 (that is how SETUP-15 found Endfield's light colour doing nothing). The audit's verify text gives the limits:
  - viewport vs F12: mean ΔE under 2 (SETUP-12)
  - Left vs Right light: more than 20 % of the face pixels differ (SETUP-15)
  - Back light: a visible rim on 3 % or more of the silhouette pixels (SETUP-15)
"A pixel differs" uses the same limit as "the pictures match": ΔE 2 (CIEDE2000). Below it two colours read as the
same at a glance, so a pixel at or above it is a visible change. One limit for both keeps the checks honest: a change
that counts as visible here would also break the viewport match.

Images are numpy arrays (height, width, 3 or 4) holding display-referred sRGB values, either floats 0..1 or 8-bit
integers, exactly as a PNG stores them. numpy only (it ships with Blender's Python); Blender is not imported.
"""
import numpy as np

DELTA_E_VISIBLE = 2.0   # SETUP-12 verify: "differ by mean ΔE <2" is the match limit (see module docstring)


# ---------------------------------------------------------------- colour
def as_float(image):
    """(h, w, c) float64 0..1, from 8-bit or float pixels."""
    array = np.asarray(image)
    if array.dtype.kind in "ui":
        return array.astype(np.float64) / 255.0
    return np.clip(array.astype(np.float64), 0.0, 1.0)


def srgb_to_lab(image):
    """CIE L*a*b* (D65) of display sRGB pixels; alpha, if any, is ignored."""
    rgb = as_float(image)[..., :3]
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    matrix = np.array([[0.4124564, 0.3575761, 0.1804375],
                       [0.2126729, 0.7151522, 0.0721750],
                       [0.0193339, 0.1191920, 0.9503041]])
    xyz = linear @ matrix.T / np.array([0.95047, 1.0, 1.08883])
    delta = 6.0 / 29.0
    f = np.where(xyz > delta ** 3, np.cbrt(xyz), xyz / (3 * delta ** 2) + 4.0 / 29.0)
    lab = np.empty_like(f)
    lab[..., 0] = 116.0 * f[..., 1] - 16.0
    lab[..., 1] = 500.0 * (f[..., 0] - f[..., 1])
    lab[..., 2] = 200.0 * (f[..., 1] - f[..., 2])
    return lab


def delta_e00(lab1, lab2):
    """CIEDE2000 colour difference, per pixel (Sharma, Wu, Dalal 2005)."""
    l1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    l2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    c_mean = (c1 + c2) / 2.0
    g = 0.5 * (1.0 - np.sqrt(c_mean ** 7 / (c_mean ** 7 + 25.0 ** 7)))
    a1p, a2p = (1.0 + g) * a1, (1.0 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360.0
    dl = l2 - l1
    dc = c2p - c1p
    dh = h2p - h1p
    dh = np.where(dh > 180.0, dh - 360.0, np.where(dh < -180.0, dh + 360.0, dh))
    dh = np.where(c1p * c2p == 0.0, 0.0, dh)
    dhh = 2.0 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2.0))
    l_mean = (l1 + l2) / 2.0
    cp_mean = (c1p + c2p) / 2.0
    hp_sum = h1p + h2p
    hp_mean = np.where(np.abs(h1p - h2p) > 180.0,
                       np.where(hp_sum < 360.0, (hp_sum + 360.0) / 2.0, (hp_sum - 360.0) / 2.0), hp_sum / 2.0)
    hp_mean = np.where(c1p * c2p == 0.0, hp_sum, hp_mean)
    t = (1.0 - 0.17 * np.cos(np.radians(hp_mean - 30.0)) + 0.24 * np.cos(np.radians(2.0 * hp_mean))
         + 0.32 * np.cos(np.radians(3.0 * hp_mean + 6.0)) - 0.20 * np.cos(np.radians(4.0 * hp_mean - 63.0)))
    d_theta = 30.0 * np.exp(-(((hp_mean - 275.0) / 25.0) ** 2))
    rc = 2.0 * np.sqrt(cp_mean ** 7 / (cp_mean ** 7 + 25.0 ** 7))
    sl = 1.0 + 0.015 * (l_mean - 50.0) ** 2 / np.sqrt(20.0 + (l_mean - 50.0) ** 2)
    sc = 1.0 + 0.045 * cp_mean
    sh = 1.0 + 0.015 * cp_mean * t
    rt = -np.sin(np.radians(2.0 * d_theta)) * rc
    return np.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dhh / sh) ** 2 + rt * (dc / sc) * (dhh / sh))


def delta_e(image_a, image_b):
    """Per-pixel CIEDE2000 between two pictures of the same size."""
    a, b = np.asarray(image_a), np.asarray(image_b)
    if a.shape[:2] != b.shape[:2]:
        raise ValueError("pictures differ in size: %s vs %s" % (a.shape[:2], b.shape[:2]))
    return delta_e00(srgb_to_lab(a), srgb_to_lab(b))


# ---------------------------------------------------------------- masks
def alpha_mask(image, level=0.5):
    """Pixels a transparent-film render covers (the character's silhouette)."""
    array = as_float(image)
    if array.shape[-1] < 4:
        raise ValueError("the picture has no alpha channel")
    return array[..., 3] >= level


def bright_mask(image, level=0.5):
    """Pixels of a mask render (white = in, black = out)."""
    return as_float(image)[..., :3].mean(axis=-1) >= level


def _pixels(mask, shape):
    if mask is None:
        return np.ones(shape[:2], dtype=bool)
    mask = np.asarray(mask, dtype=bool)
    if mask.shape != tuple(shape[:2]):
        raise ValueError("mask %s does not fit the picture %s" % (mask.shape, shape[:2]))
    if not mask.any():
        raise ValueError("the mask selects no pixel")
    return mask


# ---------------------------------------------------------------- outcome numbers
def mean_delta_e(image_a, image_b, mask=None):
    """Mean ΔE00 over the mask (every pixel when None)."""
    d = delta_e(image_a, image_b)
    return float(d[_pixels(mask, d.shape)].mean())


def changed_share(image_a, image_b, mask=None, limit=DELTA_E_VISIBLE):
    """Share (0..1) of the mask's pixels whose colour differs visibly (ΔE00 >= limit) between the two pictures."""
    d = delta_e(image_a, image_b)
    pixels = _pixels(mask, d.shape)
    return float((d[pixels] >= limit).mean())


def rim_share(base, lit, silhouette, limit=DELTA_E_VISIBLE):
    """Share (0..1) of the silhouette's pixels that a light made visibly brighter: ΔE00 >= limit and a higher L*.

    `base` is the character without that light, `lit` with it; both from the same camera."""
    lab_base, lab_lit = srgb_to_lab(base), srgb_to_lab(lit)
    d = delta_e00(lab_base, lab_lit)
    pixels = _pixels(silhouette, d.shape)
    brighter = (d >= limit) & (lab_lit[..., 0] > lab_base[..., 0])
    return float(brighter[pixels].mean())


def summary(values):
    """Rounded copy of a dict of numbers, for metrics files."""
    return {key: (round(value, 4) if isinstance(value, float) else value) for key, value in values.items()}
