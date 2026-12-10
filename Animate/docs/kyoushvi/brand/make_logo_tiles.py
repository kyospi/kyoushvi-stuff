# Author: Kyoushvi. License: GPL-3.0-or-later.
"""Cut the logo PNGs into the sidebar tiles of setup_wizard/kyoushvi/icons (run in Blender, background).

Blender draws a sidebar image only as a square icon (UILayout.template_icon) and leaves 6 px between two icons, so
the ~2.9:1 logo is shown as three square tiles. The cuts go through the only empty columns of the logo (between "A"
and "n", and between "M" and "a"), so no stroke is broken; the blank on both sides of a cut is trimmed so the 6 px
gap takes its place. Tile 1 is right-aligned, tile 3 left-aligned: the strip is off-centre by SHIFT (share of a
tile), which branding.draw_logo evens out with a transparent spacer.

    blender --background --factory-startup --python docs/kyoushvi/brand/make_logo_tiles.py
"""
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "..", "setup_wizard", "kyoushvi", "icons")
SOURCES = (("logo_white", "animate-logo-white.png"), ("logo_dark", "animate-logo.png"))
SIZE = 256


def ink_columns(alpha):
    return np.where((alpha > 0.02).any(axis=0))[0]


def empty_runs(alpha):
    empty = ~(alpha > 0.02).any(axis=0)
    runs, start = [], None
    for x, is_empty in enumerate(empty):
        if is_empty and start is None:
            start = x
        if not is_empty and start is not None:
            runs.append((start, x - 1))
            start = None
    return runs


def main():
    os.makedirs(OUT, exist_ok=True)
    report = None
    for name, filename in SOURCES:
        image = bpy.data.images.load(os.path.join(HERE, filename))
        w, h = image.size
        pixels = np.array(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
        alpha = pixels[:, :, 3]
        inner = [run for run in empty_runs(alpha) if run[0] > 0 and run[1] < w - 1]   # gaps between letters
        assert len(inner) >= 2, "the logo needs two empty columns between letters to cut at: %s" % inner
        (a0, a1), (b0, b1) = inner[0], inner[-1]
        slices = [(0, a0), (a1 + 1, b0), (b1 + 1, w)]          # ink touches every cut: blank trimmed
        side = max(h, max(end - start for start, end in slices))
        top = (side - h) // 2
        for index, (start, end) in enumerate(slices):
            tile = np.zeros((side, side, 4), dtype=np.float32)
            width = end - start
            x = side - width if index == 0 else 0               # tile 1 right-aligned, tiles 2-3 from the left
            tile[top:top + h, x:x + width] = pixels[:, start:end]
            made = bpy.data.images.new("%s_%d" % (name, index), side, side, alpha=True)
            made.pixels = tile.ravel()
            made.scale(SIZE, SIZE)
            made.filepath_raw = os.path.join(OUT, "%s_%d.png" % (name, index))
            made.file_format = "PNG"
            made.save()
        columns = ink_columns(alpha)
        left_blank = (side - slices[0][1]) + columns[0]               # before the ink, in tile 1
        right_blank = side - (slices[2][1] - slices[2][0]) + (w - 1 - columns[-1])   # after it, in tile 3
        report = (side, h, slices, round((left_blank - right_blank) / 2.0 / side, 4))
    print("LOGO TILES side %d (logo %d tall), slices %s, SHIFT = %s" % report)


main()
