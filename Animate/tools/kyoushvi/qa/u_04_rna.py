# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-04: the add-on's RNA identifiers and visible labels (the string table), read inside Blender.

identifiers() lists what saved .blend files and scripts depend on: every kyoushvi.* operator id, every ky_* property
on the ID and UI types the add-on extends, and every enum item identifier in its order (Blender stores an enum
property as the item's number, so the order is part of the identifier). labels() lists what the user reads: operator
labels, property names and enum item names, each with the identifier it belongs to.

    blender --background --factory-startup --python tools/kyoushvi/qa/u_04_rna.py -- --out ids.json [--root DIR]
"""
import json
import sys

STRUCTS = ("Scene", "Object", "WindowManager", "PoseBone", "Bone", "Armature", "Mesh", "Material", "Action",
           "Collection", "World", "Camera", "Light", "Screen", "Preferences")


def _structs():
    import bpy
    return [(name, getattr(bpy.types, name)) for name in STRUCTS if hasattr(bpy.types, name)]


def operators():
    """{idname: label} of every kyoushvi.* operator."""
    import bpy
    found = {}
    for name in dir(bpy.ops.kyoushvi):
        try:
            rna = getattr(bpy.ops.kyoushvi, name).get_rna_type()
        except (AttributeError, KeyError, RuntimeError):  # noqa: S112 - not an operator (a helper attribute)
            continue
        found["kyoushvi." + name] = rna.name
    return found


def properties():
    """{"Struct.ky_name": (label, [(item id, item label), ...] or None)} of every ky_* property."""
    found = {}
    for struct_name, struct in _structs():
        for prop in struct.bl_rna.properties:
            if not prop.identifier.startswith("ky_"):
                continue
            items = None
            if prop.type == "ENUM" and not prop.is_enum_flag:
                items = [(item.identifier, item.name) for item in prop.enum_items]
            found["%s.%s" % (struct_name, prop.identifier)] = (prop.name, items)
    return found


def identifiers():
    """{"operators": [...], "properties": [...], "enums": {prop: [item ids in order]}} (no labels)."""
    props = properties()
    return {"operators": sorted(operators()),
            "properties": sorted(props),
            "enums": {key: [item for item, _label in items] for key, (_name, items) in sorted(props.items())
                      if items}}


def labels():
    """[(identifier, label)] of every visible string: operators, properties, enum items ("Struct.prop:ITEM")."""
    table = [(idname, label) for idname, label in operators().items()]
    for key, (name, items) in properties().items():
        table.append((key, name))
        for item, item_label in items or ():
            table.append(("%s:%s" % (key, item), item_label))
    return table


def _main(argv):
    out = argv[argv.index("--out") + 1]
    root = argv[argv.index("--root") + 1] if "--root" in argv else None
    if root:
        sys.path.insert(0, root)
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(identifiers(), handle, indent=1, sort_keys=True)
    print("u_04_rna: %d operators, %d properties written to %s" % (
        len(identifiers()["operators"]), len(identifiers()["properties"]), out))


if __name__ == "__main__":
    _main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
