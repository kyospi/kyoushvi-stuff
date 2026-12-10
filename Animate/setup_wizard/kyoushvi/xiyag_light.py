# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The Light empty drives XIYAG too (B-41, Kyoushvi 4 Dec 2026: "ini bone buat control light di shader XIYAG masih
tidak berfungsi").

AKE and NoTables read the light direction from the 'LightDirection' attribute that AKE's Light modifier writes from
the Light empty (LC - LF). XIYAG's materials come from the Character Material Bridge, which reads the scene's Sun
lamp (its 'main sun', else the first visible Sun) into a light table; an AKE scene has no Sun, so the bridge used a
fixed direction and the Light empty did nothing.

attach() adds one Sun that sits on LC and looks at LF (constraints, so it follows the Light empty however it is
turned or animated) and lights nothing itself: light and shadow linking to an empty collection, so AKE, NoTables and
the rest of the scene look the same. detach() removes it when no character uses XIYAG any more.
"""
import bpy

from setup_wizard.kyoushvi import shot_extras

SUN_NAME = "Animate XIYAG Sun"
NOTHING = "Animate XIYAG Sun (lights nothing)"
FLAG = "ky_xiyag_sun"
ENERGY = 1.0          # the bridge packs colour x energy as the main light's colour: 1 = white light


def light_pair(scene, rig):
    """(LC, LF) under the character's Light empty, or None."""
    for light in shot_extras.light_objects(scene, rig):
        children = {child.name.split(".")[0]: child for child in light.children}
        if "LC" in children and "LF" in children:
            return children["LC"], children["LF"]
    return None


def _nothing():
    collection = next((c for c in bpy.data.collections if c.get(FLAG) and c.library is None), None)
    if collection is None:
        collection = bpy.data.collections.new(NOTHING)
        collection[FLAG] = True
    if not collection.objects:
        # an empty receiver collection links nothing (the lamp lights everything): one empty, in no scene, is the
        # only thing the Sun may light
        anchor = bpy.data.objects.new(NOTHING, None)
        anchor[FLAG] = True
        collection.objects.link(anchor)
    return collection


def _main_sun(scene, sun):
    """Make the Sun the bridge's main sun, unless the user picked another one there."""
    settings = getattr(scene, "cmb_runtime_settings", None)
    if settings is None or not hasattr(settings, "main_sun"):
        return
    picked = settings.main_sun
    if picked is None or picked.get(FLAG) or picked.name not in scene.objects:
        settings.main_sun = sun


def attach(scene, rig):
    """Add (or retarget) the Sun that follows the rig's Light empty. Returns it, or None without a Light empty."""
    pair = light_pair(scene, rig)
    if pair is None:
        return None
    lc, lf = pair
    sun = next((o for o in scene.objects if o.get(FLAG)), None)
    if sun is None:
        data = bpy.data.lights.new(SUN_NAME, "SUN")
        data[FLAG] = True
        data.energy = ENERGY
        sun = bpy.data.objects.new(SUN_NAME, data)
        sun[FLAG] = True
        sun.hide_select = True
        home = rig.users_collection[0] if rig.users_collection else scene.collection
        home.objects.link(sun)
        sun.light_linking.receiver_collection = _nothing()
        sun.light_linking.blocker_collection = _nothing()
    for constraint in list(sun.constraints):
        sun.constraints.remove(constraint)
    at = sun.constraints.new("COPY_LOCATION")
    at.target = lc
    look = sun.constraints.new("DAMPED_TRACK")
    look.target = lf
    look.track_axis = "TRACK_NEGATIVE_Z"      # a Sun shines along -Z: from LC towards LF, as AKE's light
    _main_sun(scene, sun)
    return sun


def detach(scene):
    """Remove the Sun (and its empty collection) from the file."""
    settings = getattr(scene, "cmb_runtime_settings", None)
    for obj in [o for o in bpy.data.objects if o.get(FLAG)]:
        if settings is not None and getattr(settings, "main_sun", None) == obj:
            settings.main_sun = None
        data = obj.data
        bpy.data.objects.remove(obj)
        if data is not None and data.users == 0:
            bpy.data.lights.remove(data)
    for data in [d for d in bpy.data.lights if d.get(FLAG) and d.users == 0]:
        bpy.data.lights.remove(data)
    for collection in [c for c in bpy.data.collections if c.get(FLAG) and c.library is None]:
        bpy.data.collections.remove(collection)
