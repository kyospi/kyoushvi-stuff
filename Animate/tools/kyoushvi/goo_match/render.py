# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16: render one variant of a .blend for the Goo Engine match, inside Blender 5.2 or Goo Engine 5.2.1.

    blender --background --factory-startup <file.blend> --python-exit-code 1 --python render.py -- <args>

Arguments after "--": --out <png> --camera face|body|file --variant <tokens joined by +> [--samples N]
[--face <object name or regex>] [--character <regex>] [--regions <json file>] [--repo <checkout>] [--res WxH].
The file is opened read only and never saved. Variant tokens:
  f12        render with the compositor (as F12)
  vp         viewport-like: no compositor, modifiers that are off in the viewport are off
  std        Animate's stand-ins in memory (goo_standins.sync with Goo nodes treated as unknown, NoTables' Goo rim
             swapped for Animate's): Goo Engine then renders what Blender 5.2 shows with Animate
  vanilla    every link out of a Goo node removed: Goo Engine then renders what plain Blender 5.2 shows
  ko:<name>  only links out of the Goo output socket <name> (e.g. ko:Cast Shadows), or out of every Goo node of
             type <name> (e.g. ko:ShaderNodeCurvature), are removed: that output's share of the difference
  truth      an Animate file (stand-ins in place) back to Goo's own nodes, inside Goo Engine: goo_standins.sync()
             restores the Goo links, and NoTables' 'NT Rim (Blender)' is swapped for the Goo rim group appended from
             --notables <Tangtang source .blend>: what the same character looks like in Goo Engine
  lg         Goo light groups opened (every material gets every light, as in Blender 5.2)
  mask       flat colours per region (see REGIONS), no lights, Standard view: the region mask for stats.py
Prints "RENDERED <png>" at the end. Spec: docs/kyoushvi/specs/X-16.md.
"""
import json
import re
import sys
import time

import bpy
from mathutils import Vector

GOO_TYPES = ("ShaderNodeShaderInfo", "ShaderNodeScreenspaceInfo", "ShaderNodeCurvature")
# region -> (flat colour, material-name patterns, checked in this order; first match wins)
REGIONS = [
    ("outline", (1, 0, 1), [r"outline", r"描边", r"_ol\b"]),
    ("eyes", (0, 0, 1), [r"iris", r"brow", r"eyeshadow", r"eye", r"眼", r"眉", r"目", r"睫"]),
    ("hair", (1, 0, 0), [r"hair", r"fur", r"tail", r"发", r"髮", r"尾"]),
    ("face", (0, 1, 0), [r"face", r"脸", r"颜", r"面", r"口内"]),
    ("body", (0, 1, 1), [r"body", r"skin", r"肤", r"体", r"肌"]),
    ("cloth", (1, 1, 0), [r"cloth", r"衣", r"服", r"cos", r"suit"]),
]
OTHER = (1, 1, 1)


def parse(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {"samples": 64, "camera": "face", "variant": "f12", "res": "600x800"}
    i = 0
    while i < len(args):
        key = args[i].lstrip("-")
        opts[key] = args[i + 1] if i + 1 < len(args) else ""
        i += 2
    if "out" not in opts:
        raise SystemExit("goo_match render: --out is required")
    opts["samples"] = int(opts["samples"])
    opts["tokens"] = [t for t in opts["variant"].split("+") if t]
    return opts


def is_goo(node):
    """A Goo Engine node: known in Goo Engine, NodeUndefined in Blender 5.2."""
    return node.bl_idname in GOO_TYPES or node.bl_idname == "NodeUndefined"


def trees():
    for m in bpy.data.materials:
        if m.node_tree is not None:
            yield m.node_tree
    for g in bpy.data.node_groups:
        if g.bl_idname == "ShaderNodeTree":
            yield g


def unlink(match):
    """Remove every link whose source is a Goo node and `match(link)` is true. Returns the count."""
    count = 0
    for tree in trees():
        for link in list(tree.links):
            if is_goo(link.from_node) and match(link):
                tree.links.remove(link)
                count += 1
    return count


def knock_out(name):
    if name in GOO_TYPES:
        return unlink(lambda link: link.from_node.bl_idname == name)
    return unlink(lambda link: link.from_socket.name == name)


def apply_std(repo):
    """Animate's stand-ins, as Blender 5.2 would get them, also inside Goo Engine."""
    if repo and repo not in sys.path:
        sys.path.insert(0, repo)
    from setup_wizard.kyoushvi import goo_standins, notables_shader
    goo_standins.is_goo_known = lambda node: False
    done = goo_standins.sync()
    if goo_standins.in_use():
        goo_standins.update_ambient(bpy.context.scene)
    swapped = 0
    rim = None
    for tree in trees():
        for node in tree.nodes:
            group = getattr(node, "node_tree", None)
            if node.type == "GROUP" and group is not None and \
                    re.sub(r"\.\d{3}$", "", group.name) == notables_shader.RIM_GROUP:
                rim = rim or notables_shader.native_rim()
                node.node_tree = rim
                swapped += 1
    return done, swapped


def goo_truth(repo, source):
    """See 'truth' in the module help. Returns (stand-ins removed, rim nodes swapped)."""
    if repo and repo not in sys.path:
        sys.path.insert(0, repo)
    from setup_wizard.kyoushvi import goo_standins, notables_shader
    if "ShaderNodeShaderInfo" not in dir(bpy.types):
        raise SystemExit("goo_match render: 'truth' needs Goo Engine (Shader Info is not a known node here)")
    rebuilt = rebuild_goo_nodes()
    removed = goo_standins.sync()
    users = [n for t in trees() for n in t.nodes if n.type == "GROUP" and n.node_tree is not None
             and re.sub(r"\.\d{3}$", "", n.node_tree.name) == notables_shader.NATIVE_RIM]
    if users:
        if not source:
            raise SystemExit("goo_match render: 'truth' on a NoTables file needs --notables <source .blend>")
        with bpy.data.libraries.load(source, link=False) as (src, dst):
            dst.node_groups = [notables_shader.RIM_GROUP]
        rim = dst.node_groups[0]
        for node in users:
            node.node_tree = rim
    return rebuilt, removed, len(users)


GOO_KINDS = {"Shader Info": "ShaderNodeShaderInfo", "Screenspace Info": "ShaderNodeScreenspaceInfo",
             "Curvature": "ShaderNodeCurvature"}


def rebuild_goo_nodes():
    """A file saved in Blender 5.2 keeps its Goo nodes as NodeUndefined even in Goo Engine: make them real again,
    same name, place and input links (the output links are in Animate's stand-in records). Returns the count."""
    count = 0
    for tree in list(trees()):
        for node in list(tree.nodes):
            kind = GOO_KINDS.get(re.sub(r"\.\d{3}$", "", node.name))
            if node.bl_idname != "NodeUndefined" or kind is None:
                continue
            ins = [(k.from_socket, k.to_socket.identifier, k.to_socket.name) for k in tree.links if k.to_node == node]
            outs = [(k.from_socket.identifier, k.from_socket.name, k.to_socket) for k in tree.links
                    if k.from_node == node]
            name, location, parent = node.name, node.location.copy(), node.parent
            tree.nodes.remove(node)
            new = tree.nodes.new(kind)
            new.name, new.location, new.parent = name, location, parent

            def socket(sockets, identifier, label):
                return next((x for x in sockets if x.identifier == identifier), None) or sockets.get(label)
            for source, identifier, label in ins:
                target = socket(new.inputs, identifier, label)
                if target is not None:
                    tree.links.new(source, target)
            for identifier, label, target in outs:
                source = socket(new.outputs, identifier, label)
                if source is not None:
                    tree.links.new(source, target)
            count += 1
    return count


def open_light_groups():
    bits = [0, 0, 0, 0]
    lights = [light for light in bpy.data.lights if hasattr(light, "light_group_bits")]
    for light in lights:
        bits = [a | b for a, b in zip(bits, light.light_group_bits)]
    bits[3] |= 1
    count = 0
    for m in bpy.data.materials:
        if hasattr(m, "light_group_bits"):
            m.light_group_bits = bits
            m.light_group_shadow_bits = bits
            count += 1
    return count


def region_of(name, regions=REGIONS):
    low = name.lower()
    for region, _colour, patterns in regions:
        if any(re.search(p, low) for p in patterns):
            return region
    return "other"


def load_regions(path):
    if not path:
        return REGIONS
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [(r["name"], tuple(r["colour"]), r["patterns"]) for r in data]


def apply_mask(scene, regions):
    colours = {region: colour for region, colour, _ in regions}
    used = {}
    for m in bpy.data.materials:
        if m.node_tree is None or m.library is not None:
            continue
        region = region_of(m.name, regions)
        used[m.name] = region
        tree = m.node_tree
        tree.nodes.clear()
        emit = tree.nodes.new("ShaderNodeEmission")
        emit.inputs["Color"].default_value = tuple(colours.get(region, OTHER)) + (1.0,)
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(emit.outputs[0], out.inputs[0])
        m.surface_render_method = "DITHERED"
    view = scene.view_settings
    view.view_transform = "Standard"
    view.look = "None"
    view.use_curve_mapping = False
    view.exposure = 0.0
    view.gamma = 1.0
    world = bpy.data.worlds.new("goo_match mask")
    world.color = (0.0, 0.0, 0.0)
    # Blender 5.x worlds always render their nodes (use_nodes is gone); a new world's Background is grey 0.05.
    if world.node_tree is not None:
        for node in world.node_tree.nodes:
            if node.type == "BACKGROUND":
                node.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
                node.inputs["Strength"].default_value = 0.0
    scene.world = world
    for o in scene.objects:
        if o.type == "LIGHT":
            o.hide_render = True
    scene.render.use_compositing = False
    scene.render.filter_size = 0.0
    scene.eevee.taa_render_samples = 1
    return used


def viewport_like(scene):
    scene.render.use_compositing = False
    off = []
    for o in scene.objects:
        for mod in getattr(o, "modifiers", []):
            if not mod.show_viewport and mod.show_render:
                mod.show_render = False
                off.append("%s/%s" % (o.name, mod.name))
    return off


def find_object(pattern):
    obj = bpy.data.objects.get(pattern)
    if obj is not None:
        return obj
    rx = re.compile(pattern, re.I)
    # not a camera-invisible mesh: X-19's shadow proxy "Animate Shadow Proxy (face_01_lod0)" matches too
    found = [o for o in bpy.data.objects if o.type == "MESH" and rx.search(o.name) and not o.hide_render
             and o.visible_camera]
    return found[0] if found else None


def world_box(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for o in objects:
        ev = o.evaluated_get(depsgraph)
        for corner in ev.bound_box:
            p = ev.matrix_world @ Vector(corner)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def place_camera(scene, opts):
    if opts["camera"] == "file":
        if scene.camera is None:
            raise SystemExit("goo_match render: --camera file but the file has no scene camera")
        return scene.camera
    data = bpy.data.cameras.new("goo_match")
    cam = bpy.data.objects.new("goo_match", data)
    scene.collection.objects.link(cam)
    cam.rotation_euler = (1.5708, 0.0, 0.0)       # looking along +Y: the character faces -Y
    if opts["camera"] == "face":
        face = find_object(opts.get("face", "face"))
        if face is None:
            raise SystemExit("goo_match render: no face mesh matches %r" % opts.get("face", "face"))
        lo, hi = world_box([face])
        centre = (lo + hi) / 2
        data.lens = 85
        cam.location = centre + Vector((0.0, -1.9, -0.18))
    else:
        rx = re.compile(opts.get("character", "."), re.I)
        meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o.visible_get()
                  and o.visible_camera and rx.search(o.name)]
        if not meshes:
            raise SystemExit("goo_match render: no visible mesh for the body camera")
        lo, hi = world_box(meshes)
        centre = (lo + hi) / 2
        data.lens = 50
        height = max(hi.z - lo.z, 0.1)
        # sensor fit AUTO: the sensor width spans the longer side, the height in a portrait frame
        distance = height * 1.15 * data.lens / data.sensor_width
        cam.location = Vector((centre.x, lo.y - distance, centre.z))
    scene.camera = cam
    return cam


def main(argv):
    opts = parse(argv)
    scene = bpy.context.scene
    r = scene.render
    w, h = (int(v) for v in opts["res"].split("x"))
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    scene.eevee.taa_render_samples = opts["samples"]
    # A file set to video output only offers FFMPEG until media_type is IMAGE (Blender 5.x; Tangtang's file is).
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.film_transparent = False
    tokens = opts["tokens"]
    report = {"engine": bpy.app.version_string, "build": getattr(bpy.app, "build_hash", b"").decode(errors="ignore"),
              "variant": opts["variant"], "file": bpy.data.filepath}
    if "vp" in tokens or "mask" in tokens:
        report["viewport_off"] = viewport_like(scene)
    if "lg" in tokens:
        report["light_groups"] = open_light_groups()
    if "std" in tokens:
        report["std"] = apply_std(opts.get("repo"))
    if "truth" in tokens:
        report["truth"] = goo_truth(opts.get("repo"), opts.get("notables"))
    if "vanilla" in tokens:
        report["vanilla_unlinked"] = unlink(lambda link: True)
    for token in tokens:
        if token.startswith("ko:"):
            report[token] = knock_out(token[3:])
    if "mask" in tokens:
        report["regions"] = apply_mask(scene, load_regions(opts.get("regions")))
    place_camera(scene, opts)
    r.filepath = opts["out"]
    t = time.time()
    bpy.ops.render.render(write_still=True)
    report["seconds"] = round(time.time() - t, 1)
    with open(opts["out"] + ".json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("RENDERED", opts["out"], report["seconds"], "s; file not saved", flush=True)


if __name__ == "__main__":
    main(sys.argv)
