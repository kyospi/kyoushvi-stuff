# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-25 image metrics: does a transparent (Alpha) PNG keep a clean matte after the game's compositor?

Spec: docs/kyoushvi/specs/Q-25.md. Finding SETUP-16 (AUDIT-10.json), whose verify text is the target: the PNGs import
into After Effects "with a clean matte and no dark fringe at 400 %". Two things can break that, so two measures:

Matte (lost alpha). The render's own alpha (compositing off) is the true matte. A compositor that keeps it gives the
same 8-bit alpha on every pixel. `matte` counts pixels whose alpha moved by more than one 8-bit step, background pixels
that became opaque, and covered pixels that became see-through.

Dark fringe. After Effects reads PNG colour as straight (unassociated) and multiplies it by alpha itself. A compositor
that runs a non-linear step (a tonemapper, a gamma curve) on Blender's premultiplied pixels darkens exactly the partly
covered edge pixels: f(c * a) / a < f(c) for a curve with a dark toe. `fringe` measures that from the pictures alone,
without knowing the compositor: the compositor's colour mapping is estimated from the opaque pixels (raw colour ->
output colour, averaged per colour bin), and each edge pixel's output is compared with what that mapping gives its raw
colour. A pixel more than ΔL* 2 darker than expected is a dark-fringe pixel: 2 is the "visible" limit the look
metrics already use (q24_look.DELTA_E_VISIBLE, ΔE00 2).

Images are numpy arrays (height, width, 4) of display-referred sRGB, straight alpha, floats 0..1 or 8-bit, exactly as
Blender's PNG writer stores them. numpy only; Blender is not imported.
"""
import numpy as np

import q24_look

ALPHA_STEP = 1.5 / 255.0     # one 8-bit alpha step, with half a step for rounding: more than this is a moved matte
OPAQUE = 254.5 / 255.0       # 8-bit alpha 255
EDGE_LOW, EDGE_HIGH = 0.05, 0.95   # partly covered pixels: where a fringe shows; below 5 % no colour is seen at all
VISIBLE = q24_look.DELTA_E_VISIBLE  # ΔL* at or above this reads as a different shade
BIN = 8                      # 8-bit levels per colour bin of the estimated mapping (32 bins per channel)
MIN_SAMPLES = 3              # opaque pixels a bin needs before its mean output counts as the mapping


def alpha(image):
    array = q24_look.as_float(image)
    if array.shape[-1] < 4:
        raise ValueError("the picture has no alpha channel")
    return array[..., 3]


def matte(raw, out):
    """How far the output's alpha is from the render's own alpha. Shares are 0..1.

    changed:     pixels covered in either picture whose alpha differs by more than one 8-bit step
    background:  pixels the render left empty (alpha 0) that the output made opaque (alpha >= 0.5): alpha lost
    see_through: pixels the render covered fully that the output let through (alpha below 255)
    halo:        pixels the render left empty that the output gave any alpha (a glow or a blurred matte)
    """
    a_raw, a_out = alpha(raw), alpha(out)
    covered = (a_raw > 0.5 / 255.0) | (a_out > 0.5 / 255.0)
    empty = a_raw <= 0.5 / 255.0
    full = a_raw >= OPAQUE
    moved = np.abs(a_out - a_raw) > ALPHA_STEP
    return {
        "covered_pixels": int(covered.sum()),
        "changed": _share(moved & covered, covered),
        "background": _share((a_out >= 0.5) & empty, empty),
        "see_through": _share((a_out < OPAQUE) & full, full),
        "halo": _share((a_out > ALPHA_STEP) & empty, empty),
        "max_change": float(np.abs(a_out - a_raw).max()) if a_raw.size else 0.0,
    }


def _share(part, whole):
    count = int(whole.sum())
    return float(part.sum()) / count if count else 0.0


def _bins(rgb):
    """Index of each pixel's colour bin (8-bit levels // BIN per channel)."""
    levels = np.clip(np.rint(rgb * 255.0), 0, 255).astype(np.int64) // BIN
    side = 256 // BIN
    return (levels[..., 0] * side + levels[..., 1]) * side + levels[..., 2]


def mapping(raw, out, mask):
    """The compositor's colour mapping estimated on `mask` pixels: per raw colour bin, the mean output L* and the
    number of pixels behind it. Returns (mean_l, count) arrays indexed by bin."""
    side = 256 // BIN
    size = side ** 3
    index = _bins(q24_look.as_float(raw)[..., :3])[mask]
    lightness = q24_look.srgb_to_lab(out)[..., 0][mask]
    count = np.bincount(index, minlength=size)
    total = np.bincount(index, weights=lightness, minlength=size)
    mean = np.divide(total, count, out=np.zeros(size), where=count > 0)
    return mean, count


def fringe(raw, out):
    """Edge pixels of the render's matte: how much darker (ΔL*) the output is than the compositor's own mapping gives
    their colour on opaque pixels. Negative = darker = dark fringe.

    edge_pixels:  partly covered pixels (alpha 5-95 %) in the render
    measured:     share of them whose colour has an opaque counterpart (enough pixels in its colour bin)
    mean, median: ΔL* of the output against the mapping, over the measured edge pixels
    dark:         share of measured edge pixels at least ΔL* 2 darker than the mapping (visible)
    by_alpha:     median ΔL* per alpha band, (5-35 %, 35-65 %, 65-95 %): a premultiplication fault grows as alpha falls
    """
    a_raw = alpha(raw)
    opaque = (a_raw >= OPAQUE) & (alpha(out) >= OPAQUE)
    edge = (a_raw >= EDGE_LOW) & (a_raw <= EDGE_HIGH)
    mean, count = mapping(raw, out, opaque)
    index = _bins(q24_look.as_float(raw)[..., :3])
    known = edge & (count[index] >= MIN_SAMPLES)
    expected = mean[index][known]
    shift = q24_look.srgb_to_lab(out)[..., 0][known] - expected
    bands = []
    for low, high in ((EDGE_LOW, 0.35), (0.35, 0.65), (0.65, EDGE_HIGH)):
        band = (a_raw[known] >= low) & (a_raw[known] <= high)
        bands.append(round(float(np.median(shift[band])), 3) if band.any() else None)
    edges = int(edge.sum())
    return {
        "edge_pixels": edges,
        "measured": float(known.sum()) / edges if edges else 0.0,
        "mean": float(shift.mean()) if shift.size else 0.0,
        "median": float(np.median(shift)) if shift.size else 0.0,
        "dark": float((shift <= -VISIBLE).mean()) if shift.size else 0.0,
        "by_alpha": bands,
    }


def erode(mask, radius):
    """Pixels of `mask` whose whole (2 * radius + 1)² square is inside the mask."""
    inside = mask.copy()
    for _ in range(radius):
        shrunk = inside.copy()
        shrunk[1:, :] &= inside[:-1, :]
        shrunk[:-1, :] &= inside[1:, :]
        shrunk[:, 1:] &= inside[:, :-1]
        shrunk[:, :-1] &= inside[:, 1:]
        inside = shrunk
    return inside


def interior_change(before, after, raw, radius=8):
    """Mean and visible-share ΔE00 between two outputs on pixels at least `radius` pixels inside the render's fully
    covered area: what a fix changes away from the edges (should be nothing)."""
    deep = erode(alpha(raw) >= OPAQUE, radius)
    return {"pixels": int(deep.sum()), "mean": q24_look.mean_delta_e(before, after, deep),
            "visible": q24_look.changed_share(before, after, deep)}
