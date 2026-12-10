# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-48: where upstream's AKE sync keeps a material's baselines (the Eyes Brightness multiplier's, the Default
colours'), one per group node.

The first AKE group node of a material with an input keeps the material key upstream used (`ake_eye_base`,
`ake_def_<input>`), so the sliders' reader and files saved before keep working; each later node with the same input
gets `<key>:<crc32 of the node name>` (a name kept whole could pass Blender's 63 byte limit for a property name, and a
key that cannot be stored made the eye value grow on every sync). XIYAG's iris has two irisBase nodes (Eyes brightness
5.5 and 1.5, X-26): one key per material gave the second 5.5 too."""
import zlib

SEPARATOR = ":"


def key_for(claimed, key, node):
    """The key of `node`'s baseline `key` in its material. `claimed` is a set kept per material while its nodes are
    gone through: the keys an earlier node already uses."""
    if key not in claimed:
        claimed.add(key)
        return key
    return "%s%s%08x" % (key, SEPARATOR, zlib.crc32(node.name.encode("utf-8")))


def forget(material, keys):
    """Drop `material`'s baselines `keys`, the per node ones too: the next sync captures them again. A linked
    material is left alone (its properties cannot change)."""
    if material.library is not None:
        return
    for name in [n for n in material.keys() if any(n == k or n.startswith(k + SEPARATOR) for k in keys)]:
        del material[name]
