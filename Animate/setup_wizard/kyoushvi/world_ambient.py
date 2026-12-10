# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Goo Engine's 'Ambient Lighting' in Blender 5.2: the world's light in the direction of the normal (X-17).

Goo gives max(c0 + c1 . N, 0) per channel: the world's spherical harmonics (L1), without the sun EEVEE pulls out of
a world brighter than `sun_threshold`. Blender's shader cannot read those numbers, so they are measured once per
world: a white Diffuse sphere lit only by the world is rendered from the front and the back (Blender's world light
is the same as Goo's, plus that sun), and the pixels are fitted as SH L1 + one sun's lambert. The SH part is what
Goo shows (measured 5 Dec 2026: 0.00007 apart on Tangtang's world, 0.0 on XIYAG's). Spec: docs/kyoushvi/specs/X-17.md.
"""
import hashlib
import math
import os
import tempfile

import bpy

SH_KEY = "ky_ambient_sh"          # on the world: 12 numbers, c0 RGB then c1.x, c1.y, c1.z RGB
SIG_KEY = "ky_ambient_sig"        # on the world: the signature they were measured for
SIZE = 48                         # probe render size (pixels), each view
RADIUS = 1.0
FAR = (0.0, 0.0, -5000.0)         # the probe sphere sits far from anything in the file
EDGE = 0.92                       # use the sphere's pixels inside this squared radius (the rim is antialiased)


def _value(v):
    try:
        return [round(float(x), 6) for x in v]
    except TypeError:
        return round(float(v), 6) if isinstance(v, (int, float, bool)) else str(v)


def signature(world):
    """A hash of everything in the world that changes its light."""
    if world is None:
        return "none"
    parts = [str(getattr(world, "sun_threshold", "")), _value(world.color)]
    tree = world.node_tree
    if tree is not None:
        for node in sorted(tree.nodes, key=lambda n: n.name):
            parts.append((node.name, node.bl_idname, node.mute))
            for socket in node.inputs:
                if hasattr(socket, "default_value") and not socket.is_linked:
                    parts.append((socket.identifier, _value(socket.default_value)))
            for key in ("operation", "blend_type", "interpolation", "projection", "data_type"):
                if hasattr(node, key):
                    parts.append((key, str(getattr(node, key))))
            image = getattr(node, "image", None)
            if image is not None:
                parts.append((image.filepath, image.colorspace_settings.name))
            ramp = getattr(node, "color_ramp", None)
            if ramp is not None:
                parts.append([(e.position, _value(e.color)) for e in ramp.elements])
            if node.type == "MAPPING" or node.type == "GROUP":
                parts.append(getattr(getattr(node, "node_tree", None), "name", ""))
        parts.append(sorted((k.from_node.name, k.from_socket.identifier, k.to_node.name, k.to_socket.identifier)
                            for k in tree.links))
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()


def _probe_scene(world, engine):
    scene = bpy.data.scenes.new("Animate ambient probe")
    scene.world = world
    scene.render.engine = engine
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.use_compositing = False
    scene.render.film_transparent = True
    settings = scene.render.image_settings
    if hasattr(settings, "media_type"):
        settings.media_type = "IMAGE"
    settings.file_format = "OPEN_EXR"
    settings.color_depth = "32"
    scene.view_settings.view_transform = "Standard"
    scene.eevee.taa_render_samples = 4
    mesh = bpy.data.meshes.new("Animate ambient probe")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=RADIUS)
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    material = bpy.data.materials.new("Animate ambient probe")
    nt = material.node_tree
    nt.nodes.clear()
    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    nt.links.new(to_rgb.outputs[0], emit.inputs["Color"])
    nt.links.new(emit.outputs[0], out.inputs[0])
    mesh.materials.append(material)
    sphere = bpy.data.objects.new("Animate ambient probe", mesh)
    sphere.location = FAR
    scene.collection.objects.link(sphere)
    cam_data = bpy.data.cameras.new("Animate ambient probe")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 2.05 * RADIUS
    cam = bpy.data.objects.new("Animate ambient probe", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return scene, (sphere, cam, mesh, material, cam_data)


def _render(scene, cam, back, path):
    x, y, z = FAR
    if back:
        cam.location = (x, y + 5.0, z)
        cam.rotation_euler = (math.pi / 2, 0.0, math.pi)
    else:
        cam.location = (x, y - 5.0, z)
        cam.rotation_euler = (math.pi / 2, 0.0, 0.0)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(path, check_existing=False)
    try:
        import numpy as np
        w, h = image.size
        return np.asarray(image.pixels[:], np.float32).reshape(h, w, 4)
    finally:
        bpy.data.images.remove(image)


def _samples(pixels, back):
    import numpy as np
    h, w = pixels.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w]
    scale = 2.05 / 2
    u = ((xs + 0.5) / w * 2 - 1) * scale
    v = ((ys + 0.5) / h * 2 - 1) * scale
    inside = (u * u + v * v < EDGE) & (pixels[..., 3] > 0.99)
    s = np.sqrt(np.clip(1 - u * u - v * v, 0, 1))
    n = np.stack([-u, s, v], -1) if back else np.stack([u, -s, v], -1)
    return n[inside], pixels[inside][:, :3]


def fit(normals, values):
    """[[c0 RGB], [c1.x RGB], [c1.y RGB], [c1.z RGB]] of values = c0 + c1 . N + E . max(0, N . L), L searched."""
    import numpy as np
    base = np.concatenate([np.ones((len(normals), 1)), normals], -1)

    def solve(direction):
        if direction is None:
            x = base
        else:
            x = np.concatenate([base, np.maximum(normals @ direction, 0)[:, None]], -1)
        c, *_ = np.linalg.lstsq(x, values, rcond=None)
        return float(np.abs(x @ c - values).mean()), c

    best_err, best_c = solve(None)
    best_dir = None
    count = 1500
    k = np.arange(count) + 0.5
    phi = np.arccos(1 - 2 * k / count)
    theta = math.pi * (1 + 5 ** 0.5) * k
    dirs = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], -1)
    for d in dirs:
        err, c = solve(d)
        if err < best_err:
            best_err, best_c, best_dir = err, c, d
    if best_dir is not None:
        for step in (0.03, 0.008, 0.002):
            moved = True
            while moved:
                moved = False
                for axis in np.concatenate([np.eye(3), -np.eye(3)]):
                    d = best_dir + step * axis
                    d = d / np.linalg.norm(d)
                    err, c = solve(d)
                    if err < best_err:
                        best_err, best_c, best_dir, moved = err, c, d, True
    return [[float(x) for x in row] for row in best_c[:4]]


def measure(scene):
    """The world's SH L1 for Goo's 'Ambient Lighting' (see fit). No world: all 0. Raises RuntimeError on failure."""
    world = scene.world
    if world is None:
        return [[0.0, 0.0, 0.0] for _ in range(4)]
    import numpy as np
    engine = "BLENDER_EEVEE"
    probe, made = _probe_scene(world, engine)
    folder = tempfile.mkdtemp(prefix="animate_ambient_")
    try:
        normals, values = [], []
        for back in (False, True):
            n, v = _samples(_render(probe, made[1], back, os.path.join(folder, "%d.exr" % back)), back)
            normals.append(n)
            values.append(v)
        normals, values = np.concatenate(normals), np.concatenate(values)
        if len(normals) < 100:
            raise RuntimeError("the ambient probe rendered too few sphere pixels (%d)" % len(normals))
        return fit(normals, values)
    finally:
        bpy.data.scenes.remove(probe)
        sphere, cam, mesh, material, cam_data = made
        for block, store in ((sphere, bpy.data.objects), (cam, bpy.data.objects), (mesh, bpy.data.meshes),
                             (material, bpy.data.materials), (cam_data, bpy.data.cameras)):
            if block.name in store:
                store.remove(block)
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        os.rmdir(folder)


def coefficients(scene):
    """The scene world's ambient numbers, measured again only when the world changed."""
    world = scene.world
    sig = signature(world)
    if world is not None and world.get(SIG_KEY) == sig and len(world.get(SH_KEY, [])) == 12:
        flat = list(world[SH_KEY])
        return [flat[i:i + 3] for i in range(0, 12, 3)]
    sh = measure(scene)
    if world is not None and world.library is None:     # a linked world cannot keep the cache: measured each time
        world[SH_KEY] = [x for row in sh for x in row]
        world[SIG_KEY] = sig
    return sh
