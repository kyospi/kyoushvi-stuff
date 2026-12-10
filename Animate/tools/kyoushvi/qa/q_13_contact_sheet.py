# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-13: put the renders of q_13_chest_render.py in one contact sheet (4 columns, half size), for a quick look.

    blender -b --factory-startup -P tools/kyoushvi/qa/q_13_contact_sheet.py -- <folder> <sheet.png>
"""
import sys
from pathlib import Path

import bpy
import numpy as np


def main():
    folder, target = sys.argv[sys.argv.index("--") + 1:][:2]
    paths = sorted(Path(folder).glob("*.png"))
    tiles = []
    for path in paths:
        image = bpy.data.images.load(str(path))
        width, height = image.size
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        tiles.append(pixels.reshape(height, width, 4)[::2, ::2])
        bpy.data.images.remove(image)
    if not tiles:
        raise SystemExit("no renders in %s" % folder)
    columns = 4
    rows = (len(tiles) + columns - 1) // columns
    tile_h, tile_w = tiles[0].shape[:2]
    sheet = np.zeros((rows * tile_h, columns * tile_w, 4), dtype=np.float32)
    sheet[..., 3] = 1.0
    for index, tile in enumerate(tiles):
        row, column = divmod(index, columns)
        top = (rows - 1 - row) * tile_h          # Blender's pixel rows start at the bottom
        sheet[top:top + tile_h, column * tile_w:(column + 1) * tile_w] = tile
    out = bpy.data.images.new("Q13Sheet", columns * tile_w, rows * tile_h, alpha=True)
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw = target
    out.file_format = "PNG"
    out.save()
    print("Q13SHEET %s: %s" % (target, ", ".join(path.stem for path in paths)))


if __name__ == "__main__":
    main()
