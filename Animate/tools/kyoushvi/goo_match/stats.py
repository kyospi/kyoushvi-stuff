# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16: per-region difference between a Goo Engine render and another render, and comparison sheets.

    python tools/kyoushvi/goo_match/stats.py <plan.json>

plan.json: {"dir": <render folder>, "mask": <mask png>, "pairs": [[reference png, test png, label], ...],
"knockouts": {"<output>": <png rendered in Goo with only that output knocked out>, ...}, "reference": <Goo png>}.
Writes stats.json and one sheet_<label>.png per pair (Goo | test | |difference| x4) into "dir".
MAE is the mean absolute difference in sRGB 0-255, averaged over the three channels. Spec: docs/kyoushvi/specs/X-16.md.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

# the flat colours render.py paints per region (0-255)
REGION_COLOURS = {"hair": (255, 0, 0), "face": (0, 255, 0), "eyes": (0, 0, 255), "cloth": (255, 255, 0),
                  "body": (0, 255, 255), "outline": (255, 0, 255), "other": (255, 255, 255)}
TOLERANCE = 30          # mask colour distance (sum over channels) that still counts as the region
DIFF_GAIN = 4


def load(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32)


def region_masks(mask):
    """{region: bool array} from a mask render; 'character' is every region's pixel except 'other' (props and
    backdrops), 'all' the whole frame."""
    masks = {name: np.abs(mask - np.array(colour, np.float32)).sum(-1) < TOLERANCE
             for name, colour in REGION_COLOURS.items()}
    masks = {name: m for name, m in masks.items() if m.any()}
    character = np.zeros(mask.shape[:2], bool)
    for name, m in masks.items():
        if name != "other":
            character |= m
    masks["character"] = character
    masks["all"] = np.ones(mask.shape[:2], bool)
    return masks


def mae(a, b, mask=None):
    d = np.abs(a - b).mean(-1)
    if mask is None:
        return float(d.mean())
    return float(d[mask].mean()) if mask.any() else 0.0


def compare(ref, test, masks):
    if ref.shape != test.shape:
        raise ValueError("render sizes differ: %s vs %s" % (ref.shape, test.shape))
    return {name: round(mae(ref, test, m), 2) for name, m in masks.items()}


def sheet(ref, test, path):
    diff = np.clip(np.abs(ref - test) * DIFF_GAIN, 0, 255)
    Image.fromarray(np.concatenate([ref, test, diff], axis=1).astype(np.uint8)).save(path)


def rank_knockouts(scores):
    """[(output, character MAE), ...], largest share of the difference first."""
    key = "character"
    rows = [(name, s.get(key, s.get("all", 0.0))) for name, s in scores.items()]
    return sorted(rows, key=lambda row: row[1], reverse=True)


def run(plan):
    folder = plan["dir"]
    def path(name):
        return name if os.path.isabs(name) else os.path.join(folder, name)

    masks = region_masks(load(path(plan["mask"])))
    out = {"pixels": {k: int(v.sum()) for k, v in masks.items()}, "pairs": {}, "knockouts": {}}
    for ref_name, test_name, label in plan.get("pairs", []):
        if not (os.path.exists(path(ref_name)) and os.path.exists(path(test_name))):
            out["pairs"][label] = "missing"
            continue
        ref, test = load(path(ref_name)), load(path(test_name))
        out["pairs"][label] = compare(ref, test, masks)
        sheet(ref, test, os.path.join(folder, "sheet_%s.png" % label))
    if plan.get("knockouts"):
        ref = load(path(plan["reference"]))
        for name, png in plan["knockouts"].items():
            if os.path.exists(path(png)):
                out["knockouts"][name] = compare(ref, load(path(png)), masks)
        out["ranking"] = rank_knockouts(out["knockouts"])
    with open(os.path.join(folder, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        result = run(json.load(f))
    print(json.dumps({k: v for k, v in result.items() if k != "pixels"}, ensure_ascii=False, indent=1))
