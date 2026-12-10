# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Hand sliders: open and close each hand, and each finger, with plain sliders (F2.10, Kyoushvi 17 Nov 2026).

Per hand: Fist (-1 open wide, 0 as modelled, 1 fist), one slider per finger added to Fist (Fist 1 + Index -1
points), and Spread. The sliders are custom properties on each hand's control ("kyh_fist_L", "kyh_index_L", ... on
hand_fk.L; slider_home.py), so they are keyframed in the body's own action and play back.

Every rig the setup makes has Rigify fingers: a master control per finger and three segment controls, each under
an "MCH-<finger>.0N_drv" bone. Rigify already bends segments 2 and 3 with a driver from the master's scale
("(1-sy)*pi"); the sliders are added to those drivers, as the face sliders are to the face rig, so the masters,
hand-posed fingers and the Pose Library keep working on top. Segment 1 (the knuckle) has no driver: it gets one
(its MCH bone is put in the same Euler mode as segment 2). That bone copies the master's rotation with "Replace",
which would throw its own turn away, so the copy is set to "Before Original" (the master's turn still comes
first, the slider's bend after it); both are put back on Clear. The bend axis is the one
Rigify's own driver uses for that finger (it differs between rigs: Endfield thumbs bend on Z). Which way closes
is read from Rigify's own curl (the master scaled down a moment), the same for all three segments: on Endfield
the right thumb curls negative ("-((1-sy)*pi)"), and guessing from the palm's centre bent the pinky's knuckle
backward (Kyoushvi, 18 Nov 2026). Which way spreads each finger is measured on the rig when the sliders are made.
Clear gives back every driver and rotation mode exactly as it was.
Spec: docs/kyoushvi/specs/F2.10.md.

Q-17 (relaxed hands, real fist; docs/kyoushvi/specs/Q-17.md): when the character has a hand mesh, Make fits each
finger's fist to it (the fingertip's pad comes to rest on the palm; the mesh is skinned by hand, never evaluated),
fits how far Spread narrows at a fist so neighbouring fingers do not cross (0.3 x (Fist + finger) unless they would),
and keeps the thumb from crossing the closed fingers; the fit is kept in "ky_hand_fit". Without a mesh the table and
0.3 are used. Relax Hands gives a relaxed default (relaxed_values) instead of 0; queue_relaxed / write_relaxed key
it for Walk and Idle. 0 still means the hand as modelled.
Then the finished fist is settled (27 Nov 2026), checked at Fist 1 as the outcome is measured (_HandSkin.faults):
fingers that still cross their neighbour turn sideways at the knuckle as they close (_fan_fit), and the thumb is
searched again against the finished fingers, turning on its own axis so its pad faces the index (_thumb_fist with
`start`); what is left is recorded in "ky_hand_fit" ("faults").
"""
import json
import math

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Quaternion, Vector

from setup_wizard.kyoushvi import autokey, jobs
from setup_wizard.kyoushvi import keyops
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import slider_home

PREFIX = "kyh_"
SIDES = ("L", "R")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
_BONE = {"thumb": "thumb", "index": "f_index", "middle": "f_middle", "ring": "f_ring", "pinky": "f_pinky"}
_RECORD = "ky_hand_drivers"   # on the rig: {"data path|index": [type, expression] or None (a driver added here)}
_MODES = "ky_hand_modes"      # on the rig: {MCH bone: its rotation mode before}
_MIXES = "ky_hand_mixes"      # on the rig: {MCH bone: [Copy Rotation constraint, its mix mode before]}
_VERSION = "ky_hand_version"  # on the rig: how the sliders were made (an older make shows Update)
VERSION = 3                   # 2: closing read from Rigify's curl, thumb fitted to the hand; 3: the sliders on the
                              # hand bones, so their keys show with that hand only (18 Nov 2026)
# Each hand's sliders live on that hand's control (slider_home.py): their keys show with it only.
HOLDERS = ("hand_fk.%s", "hand_ik.%s", "hand.%s", "DEF-hand.%s")
# Degrees per segment (knuckle, middle, tip) at Fist 1, and at Fist -1 (open wide).
_CURL = {"thumb": (30.0, 45.0, 55.0)}
_CURL_FINGER = (75.0, 95.0, 70.0)
_OPEN = {"thumb": (-15.0, -5.0, -10.0)}
_OPEN_FINGER = (-20.0, -5.0, -10.0)
# Degrees at the knuckle at Spread 1 (the middle finger stays; the others fan out from it, the thumb from the index).
_SPREAD = {"thumb": 20.0, "index": 12.0, "middle": 0.0, "ring": 8.0, "pinky": 16.0}
_SPREAD_LOW = -0.5            # Spread below 0 brings the fingers together, at most half as far
_THUMB_GAP = 0.012            # m: at Fist 1 the thumb's tip rests this far out from the closed index and middle
                              # fingers (on them, not in them)
_THUMB_FAR = 0.02             # m: further than this from there, Rigify's own thumb axis is not used
_TEST = math.radians(10.0)    # the small turn used to find which way closes or spreads
_HAND, _FINGER, _SPREAD_VAR = "kyh_h", "kyh_f", "kyh_s"   # driver variables (Rigify's own is "sy")

# Q-17 (ROADMAP-10, finding SECONDARY-15): a relaxed hand, fingers that come together as the hand closes, and a
# fist fitted to the character's hand mesh. Spec: docs/kyoushvi/specs/Q-17.md.
RELAXED_FIST = 0.25           # Relax Hands: each hand a quarter of the way to its fist
# The relaxed curl of each finger, as a share of the curl of a fist made from the table above: least for the index,
# most for the pinky, like a resting hand. The finger sliders are set so each finger gets there whatever its fitted
# fist. The thumb follows Fist: a quarter of the way to its own fist pose, in beside the index.
_RELAXED_SHARE = {"index": 0.22, "middle": 0.25, "ring": 0.29, "pinky": 0.34}
_SPREAD_PER_FIST = 0.3        # ROADMAP Q-17: Spread reduced by 0.3 x (Fist + finger), so a fist closes together
_FIT = "ky_hand_fit"          # on the rig: how the fist was fitted to the hand mesh (JSON, see fit_of)
FIT_GENERATION = 1            # sliders made before Q-17 have no fit: the panel can offer to fit them
_PAD_GAP = 0.002              # m: at Fist 1 a fingertip's pad rests this far out from the palm (on it, not in it)
_HEADROOM = 1.3               # while fitting, a finger may close up to this times the table's curl
_FIT_RANGE = (0.6, 1.3)       # a fitted curl outside this share of the table is not trusted: the table is kept
_PAD_FROM = 0.5               # a fingertip's pad: its tip segment's vertices from this share of its length on
_CROSS_PENALTY = 0.0005       # m of cost per thumb triangle pair crossing a closed finger, while the thumb is fitted
_SPREAD_TRIES = 10            # Spread steps (0.1 each) tried at a fist before the fingers are let further apart
_REFIT_HEAD = 1.2             # fitted again with the thumb closed: a finger may close up to this times its first fit
_REFIT_FROM = 0.75            # ... and open down to this share of it
_REFIT_STEP = 0.025           # ... in steps of this much of the finger slider
_FINGER_PART = {"thumb": "thumb", "f_index": "index", "f_middle": "middle", "f_ring": "ring", "f_pinky": "pinky"}
# Q-17, after the fit (27 Nov 2026): the fist as a whole is checked at Fist 1 and settled where it is still wrong.
_TIP_KEEP = 0.008             # m: settling may not leave a fingertip's pad further than this from the palm
_THUMB_ON = 0.006             # m: the thumb's pad rests within this of the closed index and middle fingers
_THUMB_TWIST = 45             # degrees: the thumb turns at most this far on its own axis (its pad towards the index)
_FACE_OK = math.radians(30.0)   # the thumb's pad faces the index when it points within this of it ...
_FACE_COST = 0.02             # ... m of cost per radian beyond that, while the thumb is settled
_FAN_STEP = math.radians(2.5)   # settling fingers that cross: one finger turned sideways at the knuckle this much
_FAN_MOST = math.radians(15.0)  # ... at most this much per finger
_FAN_TRIES = 12               # ... this many turns at most per hand
_SETTLE_PAIR = 0.005          # m of cost per crossing pair while the thumb is settled against the finished fingers
_SETTLE_REACH = 3.0           # ... and per m a fingertip or the thumb's pad is beyond _TIP_KEEP / _THUMB_ON
_SETTLE_TARGET = 0.3          # ... and per m the thumb's tip is from where _thumb_fist aims it


def holder(rig, side):
    """The pose bone a hand's sliders live on, or None (then the rig object)."""
    return slider_home.holder(rig, [name % side for name in HOLDERS])


def home_of(rig, prop):
    """What holds a hand slider ("kyh_..._L" / "_R"): its hand's bone, or the rig object."""
    return holder(rig, prop[-1]) or rig


def slider_path(rig, prop):
    """Data path (from the rig object) of a hand slider."""
    return slider_home.path(holder(rig, prop[-1]), prop)


def prop_name(kind, side):
    """"kyh_fist_L", "kyh_index_R", "kyh_spread_L", ..."""
    return "%s%s_%s" % (PREFIX, kind, side)


def all_props():
    return [prop_name(kind, side) for side in SIDES for kind in ("fist",) + FINGERS + ("spread",)]


def _drv(finger, segment, side):
    return "MCH-%s.%02d_drv.%s" % (_BONE[finger], segment, side)


def _tip(finger, side):
    return "DEF-%s.03.%s" % (_BONE[finger], side)


def _drivers(rig):
    animation = rig.animation_data
    return animation.drivers if animation else None


def _driver_of(rig, bone, index=None):
    """The driver F-curve on a pose bone's rotation_euler (on `index`, or the first one), or None."""
    drivers = _drivers(rig)
    if drivers is None:
        return None
    path = 'pose.bones["%s"].rotation_euler' % bpy.utils.escape_identifier(bone)
    if index is not None:
        return drivers.find(path, index=index)
    return next((curve for curve in drivers if curve.data_path == path), None)


def hand_fingers(rig):
    """{side: [finger, ...]}: the fingers whose Rigify bend Animate can drive (all three MCH bones there, and
    segment 2 bent by a driver). Empty for a rig without Rigify fingers."""
    out = {}
    if rig is None or rig.type != "ARMATURE" or rig.pose is None:   # a new armature has no pose yet
        return out
    bones = rig.pose.bones
    for side in SIDES:
        found = [finger for finger in FINGERS
                 if all(_drv(finger, segment, side) in bones for segment in (1, 2, 3))
                 and _tip(finger, side) in bones and _driver_of(rig, _drv(finger, 2, side)) is not None]
        if found:
            out[side] = found
    return out


def is_set_up(rig):
    return rig is not None and _RECORD in rig


def needs_update(rig):
    """True for sliders made by an older version (the pinky and thumb could bend the wrong way; the sliders on
    the rig object, so their keys showed with every bone): Update makes them again and keeps the slider values
    and their keys."""
    return is_set_up(rig) and (rig.get(_VERSION, 1) < VERSION or bool(slider_home.on_object(rig, PREFIX)))


# ---------------------------------------------------------------- the hand's mesh (Q-17)
def _hand_part(bones, name):
    """(finger or "palm", segment) for a bone that is, or sits under, a Rigify finger segment ("DEF-"/"ORG-"
    f_index.02.L, ...) or the hand ("hand.L", "palm.0N.L"), with its side; or None. WuWa skins its hand to ORG-
    bones, Endfield, NTE and PMX to DEF- bones, Carlotta adds game bones under ORG-hand."""
    bone = bones.get(name)
    while bone is not None:
        base = bone.name[4:] if bone.name.startswith(("DEF-", "ORG-")) else bone.name
        stem, _dot, side = base.rpartition(".")
        if side in SIDES:
            chain, _dot2, segment = stem.rpartition(".")
            if chain in _FINGER_PART and segment in ("01", "02", "03"):
                return _FINGER_PART[chain], int(segment), side
            if stem == "hand" or (chain == "palm" and segment in ("01", "02", "03", "04")):
                return "palm", 0, side
        bone = bone.parent
    return None


class _HandSkin:
    """One hand of the character's meshes, skinned by hand: rest position x each bone's pose matrix x its rest
    matrix inverted, weighted. The evaluated mesh is not used (WuWa meshes evaluate empty in a background run, and
    evaluating them costs ~45 ms a frame); the meshes stay hidden while the sliders are made. Made by hand_skins."""

    def __init__(self, rig, side):
        self.rig, self.side = rig, side
        self.rest, self.part, self.weights, self.tris, self.pad = [], [], [], {}, {}

    def _pads(self):
        bones = self.rig.data.bones
        for finger in FINGERS:
            bone = bones.get(_tip(finger, self.side)) or bones.get("ORG-%s.03.%s" % (_BONE[finger], self.side))
            if bone is None:
                continue
            head, axis = bone.head_local, bone.tail_local - bone.head_local
            length2 = axis.length_squared or 1.0
            self.pad[finger] = [i for i, part in enumerate(self.part) if part == (finger, 3)
                                and (self.rest[i] - head).dot(axis) / length2 >= _PAD_FROM]

    def usable(self):
        """A palm and, for every finger but the thumb, a pad and triangles."""
        return bool(self.tris.get("palm")) and all(self.pad.get(f) and self.tris.get(f) for f in FINGERS[1:])

    def where(self):
        """Where the pose puts every hand vertex now, in the rig's space: an (n, 3) numpy array (one matrix product
        per bone; the settling below reads the whole hand hundreds of times)."""
        import numpy as np
        if getattr(self, "_by_bone", None) is None:
            rows = {}
            for i, weights in enumerate(self.weights):
                for name, weight in weights:
                    rows.setdefault(name, ([], []))
                    rows[name][0].append(i)
                    rows[name][1].append(weight)
            self._rest = np.array([tuple(co) for co in self.rest], dtype=float).reshape(-1, 3)
            self._by_bone = {name: (np.array(ids, dtype=int), np.array(ws, dtype=float)[:, None])
                             for name, (ids, ws) in rows.items()}
        pose, bones = self.rig.pose.bones, self.rig.data.bones
        out = np.zeros_like(self._rest)
        for name, (ids, weights) in self._by_bone.items():
            matrix = np.array(pose[name].matrix @ bones[name].matrix_local.inverted())
            out[ids] += weights * (self._rest[ids] @ matrix[:3, :3].T + matrix[:3, 3])
        return out

    def points(self, ids=None):
        """{vertex: Vector} where the pose puts the hand's vertices `ids` (all by default), in the rig's space."""
        where = self.where()
        return {i: Vector(where[i]) for i in (range(len(self.rest)) if ids is None else ids)}

    def tree(self, kinds, where=None):
        """A BVH of the parts `kinds` where the pose puts them now (or at `where`, a where() result), or None."""
        from mathutils.bvhtree import BVHTree
        tris = [t for kind in kinds for t in self.tris.get(kind, ())]
        if not tris:
            return None
        used = sorted({i for t in tris for i in t})
        if where is None:
            where = self.where()
        index = {i: n for n, i in enumerate(used)}
        return BVHTree.FromPolygons(where[used].tolist(), [[index[i] for i in t] for t in tris], all_triangles=True)

    def crossings(self, before=None, thumb=False, where=None):
        """{(finger, finger): set of crossing triangle pairs} between the four fingers (and the thumb, all of its
        segments, with thumb=True) where the pose puts them; minus `before` (the same at the modelled hand:
        webbing, shared vertices)."""
        if where is None:
            where = self.where()
        fingers = FINGERS if thumb else FINGERS[1:]
        trees = {f: self.tree([f], where) for f in fingers}
        out = {}
        for n, a in enumerate(fingers):
            for b in fingers[n + 1:]:
                if trees[a] is not None and trees[b] is not None:
                    pairs = set(trees[a].overlap(trees[b]))
                    out[(a, b)] = pairs - (before or {}).get((a, b), set())
        return out

    def into(self, before=None, where=None):
        """{finger: set of triangle pairs where its tip segment crosses the palm or the ball of the thumb}, minus
        `before` (the same at the modelled hand)."""
        if where is None:
            where = self.where()
        ball = self.tree(["ball"], where)
        out = {}
        for finger in FINGERS[1:]:
            tip = self.tree([finger + "_tip"], where)
            if tip is not None and ball is not None:
                out[finger] = set(tip.overlap(ball)) - (before or {}).get(finger, set())
        return out

    def modelled(self):
        """What already touches on the hand where the pose puts it now (the modelled hand, every slider 0), for
        faults(): {"cross": crossings with the thumb, "into": into}."""
        where = self.where()
        return {"cross": self.crossings(thumb=True, where=where), "into": self.into(where=where)}

    def faults(self, modelled, where=None, fixed=None, thumb_only=False):
        """What is wrong with this hand where the pose puts it now (meant for Fist 1), counted the way Q-17's
        outcome is measured: {"cross": {(finger, finger): pairs}, thumb included, "into": {finger: pairs},
        "far": {finger: m its pad is beyond _TIP_KEEP from the palm and the ball of the thumb}, "thumb": m the
        thumb's pad is beyond _THUMB_ON from the closed index and middle, or None}; pairs that touch on the modelled
        hand (`modelled`, a modelled() result) do not count. `fixed` {"index", "index_tip", "index+middle", ...:
        BVH} holds trees of parts that do not move between calls (fixed_trees); thumb_only=True counts only the
        crossings of the thumb (the other fingers stand still while the thumb is settled)."""
        if where is None:
            where = self.where()
        fixed = fixed or {}

        def tree(*kinds):
            key = "+".join(kinds)
            return fixed[key] if key in fixed else self.tree(list(kinds), where)

        trees = {finger: tree(finger) for finger in FINGERS}
        cross, into, far = {}, {}, {}
        for n, a in enumerate(FINGERS):
            for b in FINGERS[n + 1:]:
                if trees[a] is not None and trees[b] is not None and (a == "thumb" or not thumb_only):
                    pairs = set(trees[a].overlap(trees[b])) - modelled["cross"].get((a, b), set())
                    if pairs:
                        cross[(a, b)] = len(pairs)
        ball = tree("ball")
        for finger in FINGERS[1:]:
            tip = tree(finger + "_tip")
            if tip is not None and ball is not None:
                pairs = set(tip.overlap(ball)) - modelled["into"].get(finger, set())
                if pairs:
                    into[finger] = len(pairs)
            gap = self.gap(ball, finger, where)
            if gap is not None and gap > _TIP_KEEP:
                far[finger] = gap - _TIP_KEEP
        on = tree("index", "middle")
        thumb = self.gap(on, "thumb", where) if on is not None and self.pad.get("thumb") else None
        return {"cross": cross, "into": into, "far": far,
                "thumb": None if thumb is None else max(0.0, thumb - _THUMB_ON)}

    def fixed_trees(self, where=None):
        """faults()'s trees of the four fingers, their tip segments and the index + middle, where the pose puts them
        now: they stay put while only the thumb moves."""
        if where is None:
            where = self.where()
        out = {finger: self.tree([finger], where) for finger in FINGERS[1:]}
        out.update({finger + "_tip": self.tree([finger + "_tip"], where) for finger in FINGERS[1:]})
        out["index+middle"] = self.tree(["index", "middle"], where)
        return out

    def gap(self, tree, finger, where):
        """The smallest distance (m) from `finger`'s pad (at `where`) to the surface in `tree`, or None."""
        best = None
        for i in self.pad.get(finger, ()) if tree is not None else ():
            found = tree.find_nearest(Vector(where[i]))[3]
            if found is not None and (best is None or found < best):
                best = found
        return best

    def distance(self, tree, finger):
        """The smallest distance (m) from `finger`'s pad to the surface in `tree` (unsigned: the palm is an open
        surface, and a signed distance flips where the pad passes its edge)."""
        best = None
        for point in self.points(self.pad.get(finger, ())).values():
            found = tree.find_nearest(point)[3]
            if found is not None and (best is None or found < best):
                best = found
        return best


def _drain(steps):
    """Run a generator of steps to its end (no job, no yields seen); returns what it returned."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def hand_skins(rig, meshes, sides=SIDES):
    """{side: _HandSkin} of the character's meshes, read in one pass over their vertices: each vertex goes to its
    strongest deforming group's hand part."""
    return _drain(_hand_skins_steps(rig, meshes, sides))


def _hand_skins_steps(rig, meshes, sides):
    """hand_skins as job steps (a yield every few thousand vertices)."""
    from mathutils import Vector
    bones = rig.data.bones
    to_rig = rig.matrix_world.inverted()
    skins = {side: _HandSkin(rig, side) for side in sides}
    for obj in meshes:
        deform = {g.index: g.name for g in obj.vertex_groups if g.name in bones and bones[g.name].use_deform}
        parts = {i: _hand_part(bones, n) for i, n in deform.items()}
        if not any(part is not None and part[2] in skins for part in parts.values()):
            continue
        local, matrix = {}, to_rig @ obj.matrix_world
        for vertex in obj.data.vertices:
            if vertex.index % 4096 == 4095:
                yield
            groups = [(g.weight, g.group) for g in vertex.groups if g.group in deform and g.weight > 0.0]
            if not groups:
                continue
            part = parts[max(groups)[1]]
            if part is None or part[2] not in skins:
                continue
            skin, total = skins[part[2]], sum(w for w, _g in groups)
            local[vertex.index] = (skin, len(skin.rest))
            skin.rest.append(matrix @ Vector(vertex.co))
            skin.part.append(part[:2])
            skin.weights.append([(deform[g], w / total) for w, g in groups])
        obj.data.calc_loop_triangles()
        for tri in obj.data.loop_triangles:
            if tri.index % 16384 == 16383:
                yield
            ids = [local.get(v) for v in tri.vertices]
            if None in ids or len({id(skin) for skin, _i in ids}) != 1:
                continue
            skin = ids[0][0]
            ids = tuple(i for _skin, i in ids)
            if len({skin.part[i][0] for i in ids}) == 1:
                skin.tris.setdefault(skin.part[ids[0]][0], []).append(ids)
            kinds = {skin.part[i] for i in ids}
            if kinds <= {("palm", 0), ("thumb", 1)}:   # the palm and the ball of the thumb, seams included
                skin.tris.setdefault("ball", []).append(ids)
            if all(part[0] == "thumb" and part[1] >= 2 for part in kinds):
                skin.tris.setdefault("thumb_tip", []).append(ids)
            elif kinds == {("thumb", 1)}:
                skin.tris.setdefault("thumb_base", []).append(ids)
            elif len({part[0] for part in kinds}) == 1 and all(part[1] >= 2 for part in kinds):
                finger = next(iter(kinds))[0]
                if finger in FINGERS[1:]:
                    skin.tris.setdefault("finger_tips", []).append(ids)
                    if kinds == {(finger, 3)}:
                        skin.tris.setdefault(finger + "_tip", []).append(ids)
    for skin in skins.values():
        skin._pads()
    return skins


def fit_of(rig):
    """How the fist was fitted when the sliders were made: {"generation": int, "mesh": {side: bool},
    "scale": {side: {finger: share of the table's curl}}, "converge": {side: {"take": Spread a fist takes away,
    "fan": {finger: radians}}}, "thumb_crossings": {side: pairs}, "thumb_twist": {side: degrees}, "faults": {side:
    what is left at Fist 1, see _fist_faults} (with a hand mesh)}; {} before Q-17."""
    try:
        return json.loads(rig.get(_FIT, "{}")) if rig is not None else {}
    except ValueError:
        return {}


def refit_available(rig):
    """True for sliders made before the fist was fitted to the hand mesh (Q-17): Make again (Update) fits it and
    keeps the slider values and keys. Their drivers and look stay as they are until then."""
    return is_set_up(rig) and fit_of(rig).get("generation", 0) < FIT_GENERATION


def draw_fit_offer(layout, rig):
    """For the Hands section (animate_sections.draw_hands, after the Update button): a plain button that fits
    sliders made before Q-17 to this hand. Draws nothing when there is nothing to fit. Returns True when drawn."""
    if not refit_available(rig) or needs_update(rig):
        return False
    layout.operator("kyoushvi.hands_set_up", text="Fit Fist to This Hand", icon="HAND")
    return True


def _fit_converge(rig, skins, before):
    """{side: how much Spread a fist takes away} (ROADMAP Q-17: 0.3). With fat fingers on the mesh (Yvonne, Jinhsi,
    Elyms: 16-166 crossing triangle pairs between neighbours at Fist 1 already on main), less is taken, or the
    fingers are let apart, in 0.1 steps of the Spread slider at Fist 1 until no two fingers cross. The sliders must
    be made with the fitted curl. The Spread and Fist sliders are put back to 0."""
    layer = bpy.context.view_layer
    out = {}
    fists = {side: prop_name("fist", side) for side in skins}
    spreads = {side: prop_name("spread", side) for side in skins}
    try:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 1.0
        best = {side: None for side in skins}
        for step in range(_SPREAD_TRIES + 1):
            open_sides = [side for side in skins if best[side] is None or best[side][0]]
            if not open_sides:
                break
            for side in open_sides:
                home_of(rig, spreads[side])[spreads[side]] = step / 10.0
            rig.update_tag()
            layer.update()
            yield
            for side in open_sides:
                count = sum(len(v) for v in skins[side].crossings(before[side]).values())
                if best[side] is None or count < best[side][0]:
                    best[side] = (count, step / 10.0)
        for side, (count, spread) in best.items():
            out[side] = {"take": round(_SPREAD_PER_FIST - spread, 3), "crossings": count}
    finally:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 0.0
            home_of(rig, spreads[side])[spreads[side]] = 0.0
        rig.update_tag()
        layer.update()
    return out


def _refit_closed(rig, skins, scales):
    """`scales` fitted again at Fist 1 with the thumb closed (the ball of the thumb has moved): the sliders must be
    made with scales x _REFIT_HEAD. Each finger is opened by its own slider to _REFIT_FROM of its first fit, then
    closed in _REFIT_STEP steps until its pad is _PAD_GAP from the palm and the ball of the thumb or its tip
    segment touches them; the step before is kept (on it, not in it). The thumb itself is not a stop: it rests on
    the closed index and middle by design. The sliders are put back to 0."""
    layer = bpy.context.view_layer
    out = {side: dict(scale) for side, scale in scales.items()}
    fists = {side: prop_name("fist", side) for side in skins}
    lowest = _REFIT_FROM / _REFIT_HEAD - 1.0
    steps = int(round(-lowest / _REFIT_STEP))
    try:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 1.0
        rig.update_tag()
        layer.update()
        surfaces = {side: skin.tree(["ball"]) for side, skin in skins.items()}
        for finger in FINGERS[1:]:
            props = {side: prop_name(finger, side) for side in skins}
            kept = dict.fromkeys(skins, lowest)
            open_sides = [side for side in skins if surfaces[side] is not None]
            for step in range(steps + 1):
                value = lowest + step * _REFIT_STEP
                for side in open_sides:
                    home_of(rig, props[side])[props[side]] = value
                rig.update_tag()
                layer.update()
                yield
                still = []
                for side in open_sides:
                    skin = skins[side]
                    tip = skin.tree([finger + "_tip"])
                    touching = tip is not None and bool(tip.overlap(surfaces[side]))
                    distance = skin.distance(surfaces[side], finger)
                    if touching:
                        continue                              # keep the step before
                    kept[side] = value
                    if distance is None or distance > _PAD_GAP:
                        still.append(side)
                open_sides = still
                if not open_sides:
                    break
            for side in skins:
                home_of(rig, props[side])[props[side]] = 0.0
                if finger in scales.get(side, {}):
                    out[side][finger] = round(scales[side][finger] * _REFIT_HEAD * (1.0 + kept[side]), 4)
    finally:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 0.0
        rig.update_tag()
        layer.update()
    return out


def _fit_fingers(rig, skins):
    """{side: {finger: share of the table's curl}} so that at Fist 1 each fingertip's pad comes to rest on the palm:
    closing the finger by its own slider (Fist 0), the first point where its pad is _PAD_GAP from the palm or its
    tip segment touches it or the ball of the thumb. (Only touching counts at the ball of the thumb: it moves when
    the thumb closes, and stopping 2 mm from it as modelled left Changli's and Laevatain's tips 1.03-1.09 cm off.)
    Both hands in the same update; a coarse pass, then bisection, and the last step before it (on it, not in it).
    The sliders must be made with _HEADROOM. A finger that never gets there keeps the curl where it came closest; a
    share outside _FIT_RANGE keeps the table. Job steps: one per update."""
    layer = bpy.context.view_layer
    palms = {side: skin.tree(["palm"]) for side, skin in skins.items()}
    balls = {side: skin.tree(["ball"]) for side, skin in skins.items()}   # palm + ball of the thumb, open hand
    out = {side: {} for side in skins}
    for finger in FINGERS[1:]:
        props = {side: prop_name(finger, side) for side in skins}
        closest = {side: (None, 1.0) for side in skins}   # (distance, value) where a finger came closest

        def reached_at(values):
            for side, value in values.items():
                home_of(rig, props[side])[props[side]] = value
            rig.update_tag()
            layer.update()
            out_ = {}
            for side, value in values.items():
                distance = skins[side].distance(palms[side], finger)
                if distance is not None and (closest[side][0] is None or distance < closest[side][0]):
                    closest[side] = (distance, value)
                tip = skins[side].tree([finger + "_tip"])
                touching = tip is not None and bool(tip.overlap(balls[side] or palms[side]))
                out_[side] = touching or (distance is not None and distance <= _PAD_GAP)
            return out_

        try:
            low, high = dict.fromkeys(skins, 0.0), dict.fromkeys(skins)
            for value in (0.25, 0.5, 0.75, 1.0):
                open_sides = [side for side in skins if high[side] is None]
                if not open_sides:
                    break
                for side, reached in reached_at(dict.fromkeys(open_sides, value)).items():
                    if reached:
                        high[side] = value
                    else:
                        low[side] = value
                yield
            closing = [side for side in skins if high[side] is not None]
            for _round in range(6):
                if not closing:
                    break
                middles = {side: (low[side] + high[side]) / 2.0 for side in closing}
                for side, reached in reached_at(middles).items():
                    if reached:
                        high[side] = middles[side]
                    else:
                        low[side] = middles[side]
                yield
        finally:
            for side, prop in props.items():
                home_of(rig, prop)[prop] = 0.0
            rig.update_tag()
        for side in skins:
            share = _HEADROOM * (low[side] if high[side] is not None else closest[side][1])
            out[side][finger] = round(share, 4) if _FIT_RANGE[0] <= share <= _FIT_RANGE[1] else 1.0
    layer.update()
    return out


# ---------------------------------------------------------------- measuring the rig
def _palm_centre(rig, side):
    bones = rig.pose.bones
    points = [bones[_drv(f, 1, side)].head for f in ("index", "middle", "ring", "pinky") if _drv(f, 1, side) in bones]
    hand = bones.get("DEF-hand.%s" % side) or bones.get("ORG-hand.%s" % side)
    knuckles = sum(points[1:], points[0].copy()) / len(points)
    return (knuckles + hand.head) / 2.0 if hand is not None else knuckles


def _closing_sign(rig, finger, side, index):
    """+1 or -1: the sign Rigify's own curl gives segment 2 on the bend axis when the finger's master is scaled
    down (that is the way the finger closes). The master is put back as it was."""
    master = rig.pose.bones.get("%s.01_master.%s" % (_BONE[finger], side))
    if master is None:
        return 1.0
    saved = master.scale.copy()
    layer = bpy.context.view_layer
    try:
        master.scale = (saved.x, saved.y * 0.5, saved.z)
        layer.update()
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        value = evaluated.pose.bones[_drv(finger, 2, side)].rotation_euler[index]
    finally:
        master.scale = saved
        layer.update()
    return -1.0 if value < 0.0 else 1.0


def _thumb_pad_local(rig, side):
    """The thumb pad's direction in its tip segment's own frame: the way Rigify's own thumb curl (its master scaled
    down a moment) moves the tip; None without a thumb master. The master is put back."""
    master = rig.pose.bones.get("thumb.01_master.%s" % side)
    tip = rig.pose.bones.get(_tip("thumb", side))
    if master is None or tip is None:
        return None
    layer = bpy.context.view_layer
    saved = master.scale.copy()
    layer.update()
    frame = tip.matrix.to_3x3().inverted()
    before = tip.tail.copy()
    try:
        master.scale = (saved.x, saved.y * 0.8, saved.z)
        layer.update()
        moved = tip.tail - before
    finally:
        master.scale = saved
        layer.update()
    return (frame @ moved).normalized() if moved.length > 1e-7 else None


def _thumb_fist(rig, side, knuckle, bend_index, spread_index, close, skin=None, start=None, modelled=None):
    """How the thumb closes at Fist 1: (knuckle bend, knuckle swing) in radians on the knuckle's two axes, (axis,
    sign) its segments 2 and 3 bend on, the crossing triangle pairs left (None without a mesh) and the knuckle's
    twist (radians, on its own axis), so the thumb's tip rests on the closed index and middle fingers.
    Bending on Rigify's axis alone left the thumb standing up like a thumbs-up, and on some rigs Rigify's own
    thumb curl hardly closes it (Mint's right thumb: 7.6 -> 5.8 cm from the palm, the left one 2.6 cm), so the
    pose is searched on the rig: the segments' axis among four (Rigify's axis or the other one, either way), then
    the knuckle on a coarse grid and a finer one. With a hand mesh (Q-17) the thumb must not cross the closed
    fingers, its pad rests within _THUMB_ON of them and faces the index: the knuckle also turns on its own axis
    (at most _THUMB_TWIST, as a thumb does to oppose the fingers). `start` (an earlier result of this) is settled
    instead: searched near it against the finished fingers, counted as the outcome is (`modelled`, see
    _HandSkin.faults), so that the thumb crosses no finger and no fingertip goes into the ball of the thumb or is
    left further from it. The other fingers' sliders must already be made; everything is put back as it was. Job
    steps: one try of the search per step."""
    bones = rig.pose.bones
    scene, layer = bpy.context.scene, bpy.context.view_layer
    pose = bones[knuckle]
    twist_index = 3 - bend_index - spread_index
    pad_local = _thumb_pad_local(rig, side) if skin is not None else None
    segments = [bones[_drv("thumb", n, side)] for n in (2, 3)]
    rigify = [curve for curve in (_driver_of(rig, s.name, bend_index) for s in segments) if curve is not None]
    curl = [math.radians(a) for a in _CURL["thumb"][1:]]
    fist = prop_name("fist", side)
    meshes = [o for o in pm.character_meshes(scene, [rig]) if not o.hide_viewport]
    for obj in meshes:          # only the rig is needed: much faster
        obj.hide_viewport = True
    home = home_of(rig, fist)
    saved = home.get(fist, 0.0)
    modes = [s.rotation_mode for s in segments]
    try:
        for curve in rigify:    # the segments are turned by hand while searching
            curve.mute = True
        for segment in segments:
            if segment.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
                segment.rotation_mode = pose.rotation_mode
        home[fist] = 1.0
        rig.update_tag()
        pose.rotation_euler = (0.0, 0.0, 0.0)
        layer.update()
        names = ["DEF-%s.02.%s" % (_BONE[f], side) for f in ("index", "middle")]
        middles = [(bones[n].head + bones[n].tail) / 2.0 for n in names if n in bones]
        if not middles:
            return math.radians(_CURL["thumb"][0]) * close, 0.0, bend_index, close, None, 0.0
        on = sum(middles[1:], middles[0].copy()) / len(middles)
        outward = (on - _palm_centre(rig, side)).normalized()
        target = on + outward * _THUMB_GAP
        # Q-17: with a hand mesh the thumb must not cross the closed fingers (on main it went into the index on all
        # eight harness characters, 16-142 crossing triangle pairs): its segments 2-3 against the fingers, its base
        # (the ball of the thumb) against the fingertips that land on it. Triangle crossings, not a signed distance:
        # the fingers' surfaces are open at their bases, and a signed distance flips there.
        fingers = skin.tree(["index", "middle", "ring", "pinky"]) if skin is not None else None
        crossing = bool(fingers is not None and skin.tris.get("thumb_tip"))
        tips = skin.tree([f + "_tip" for f in FINGERS[1:]]) if crossing and skin.tris.get("thumb_base") else None
        index = skin.tree(["index"]) if crossing else None                # the pad faces this finger
        pad = skin.pad.get("thumb") if crossing else None
        settle = start is not None and crossing and modelled is not None
        fixed = skin.fixed_trees() if settle else None   # the fingers stay put while the thumb is settled

        def crossings():
            pairs = len(skin.tree(["thumb_tip"]).overlap(fingers))
            if tips is not None:
                pairs += len(skin.tree(["thumb_base"]).overlap(tips))
            return pairs

        def facing_cost(where):
            """m of cost for a pad not facing the index (beyond _FACE_OK)."""
            if pad_local is None or not pad:
                return 0.0
            centre = Vector()
            for i in pad:
                centre += Vector(where[i])
            centre /= len(pad)
            location = index.find_nearest(centre)[0]
            if location is None or (location - centre).length < 1e-7:
                return 0.0
            facing = (bones[_tip("thumb", side)].matrix.to_3x3() @ pad_local).angle(location - centre, 0.0)
            return max(0.0, facing - _FACE_OK) * _FACE_COST

        def settled_cost():
            """m of cost against the finished hand: the thumb's crossings and the fingertips' faults as the outcome
            counts them, the pad's distance and facing."""
            where = skin.where()
            found = skin.faults(modelled, where, fixed, thumb_only=True)
            pairs = sum(n for k, n in found["cross"].items() if "thumb" in k) + sum(found["into"].values())
            return (_SETTLE_PAIR * pairs + _SETTLE_REACH * (sum(found["far"].values()) + (found["thumb"] or 0.0))
                    + facing_cost(where)), pairs

        def bend_segments(axis, sign):
            for segment, angle in zip(segments, curl):
                turned = Euler((0.0, 0.0, 0.0), segment.rotation_mode)
                turned[axis] = sign * angle
                segment.rotation_euler = turned

        mesh_cost = [False]   # the axis is chosen on the distance alone (as before Q-17), then the mesh counts

        def miss(bend, swing, twist=0.0):
            turned = Euler((0.0, 0.0, 0.0), pose.rotation_mode)
            turned[bend_index], turned[spread_index] = math.radians(bend), math.radians(swing)
            turned[twist_index] = math.radians(twist)
            pose.rotation_euler = turned
            layer.update()
            distance = cost = (bones[_tip("thumb", side)].tail - target).length
            if settle:   # the faults say where the pad rests; the target only breaks ties
                cost = _SETTLE_TARGET * distance + settled_cost()[0]
            elif mesh_cost[0]:
                cost += _CROSS_PENALTY * crossings()
            return cost, bend, swing, distance, twist

        def refine(best, steps=(15, 8, 4), turn=False):
            """Finer and finer around the best (cost, bend, swing, distance, twist) so far, the twist too with
            turn=True (9 or 27 tries per step, a job step each)."""
            for step in steps:
                _cost, b0, s0, _distance, t0 = best
                for b in (b0 - step, b0, b0 + step):
                    for s in (s0 - step, s0, s0 + step):
                        for t in (t0 - step, t0, t0 + step) if turn else (t0,):
                            if abs(t) <= _THUMB_TWIST:
                                best = min(best, miss(b, s, t))
                                yield
            return best

        def search(axis, sign):
            """The knuckle's best (cost, bend, swing, distance, twist) with the segments bent on `axis`: a coarse
            grid, then finer around the best so far (about 50 tries, a step each)."""
            bend_segments(axis, sign)
            best = None
            for b in range(-30, 91, 30):
                for s in range(-60, 61, 30):
                    trial = miss(b, s)
                    best = trial if best is None else min(best, trial)
                    yield
            return (yield from refine(best))

        left = None
        if settle:
            axis, sign = start[2], start[3]
            bend_segments(axis, sign)
            bend, swing = math.degrees(start[0]), math.degrees(start[1])
            best = miss(bend, swing, math.degrees(start[5]))
            for b in (bend - 30, bend, bend + 30):   # a coarse grid around it, the pad turned towards the index
                for s in (swing - 60, swing - 30, swing, swing + 30, swing + 60):
                    for twist in range(-_THUMB_TWIST, _THUMB_TWIST + 1, 15):
                        best = min(best, miss(b, s, twist))
                        yield
            best = yield from refine(best, (10, 5, 2), turn=True)
            miss(best[1], best[2], best[4])
            left = settled_cost()[1]
        else:
            best, axis, sign = (yield from search(bend_index, close)), bend_index, close
            if best[3] > _THUMB_FAR:   # Rigify's own axis does not close this thumb: try the other three
                for other, way in ((bend_index, -close), (spread_index, 1.0), (spread_index, -1.0)):
                    trial = yield from search(other, way)
                    if trial[0] < best[0]:
                        best, axis, sign = trial, other, way
            if crossing:
                mesh_cost[0] = True
                best = yield from search(axis, sign)
                miss(best[1], best[2])
                left = crossings()
        return math.radians(best[1]), math.radians(best[2]), axis, sign, left, math.radians(best[4])
    finally:
        pose.rotation_euler = (0.0, 0.0, 0.0)
        for segment, mode in zip(segments, modes):
            segment.rotation_euler = (0.0, 0.0, 0.0)
            segment.rotation_mode = mode
        for curve in rigify:
            curve.mute = False
        home[fist] = saved
        rig.update_tag()
        for obj in meshes:
            obj.hide_viewport = False
        layer.update()


def _fan_way(rig, signs, side, finger, knuckle, mode, index, spread):
    """+1 or -1 (0 when unknown): the way a turn of `finger`'s knuckle on its sideways axis `index` moves the finger
    towards the pinky's side. The index, ring and pinky from their Spread sign (`spread`, away from the middle
    finger); the middle finger measured on the rig (away from the index). Kept in `signs` for the passes of a Make."""
    key = (side, finger, "fan")
    if key not in signs:
        if finger == "index":
            signs[key] = -spread
        elif finger in ("ring", "pinky"):
            signs[key] = spread
        elif _tip("index", side) in rig.pose.bones:
            signs[key] = _turn_sign(rig, knuckle, mode, index, _tip(finger, side),
                                    rig.pose.bones[_tip("index", side)].tail.copy(), closer=False)
        else:
            signs[key] = 0.0
    return signs[key]


def _fan_fit(rig, skins, modelled, signs):
    """{side: {finger: radians}}: how far each finger turns sideways at a fist, towards the pinky's side when
    positive, so that no two fingers cross at Fist 1 (ROADMAP Q-17: 0 finger intersections). Run on the finished
    sliders: fingers fitted again with the thumb closed can still cross their neighbour at the knuckle (Mint index
    x middle 4 pairs a hand; Elyms's left hand, whose index and middle touch as modelled, 18). While a pair crosses,
    one finger (or it and the ones beyond it) turns _FAN_STEP away from the other; the turn that leaves the fewest
    faults (crossings, the thumb's too, fingertips into the palm, or further than _TIP_KEEP from it) is kept, and
    the search stops when none is better, after _FAN_TRIES turns, or at _FAN_MOST per finger. The knuckles' sideways
    drivers are muted meanwhile and turned by hand; everything is put back. Job steps: one try per step."""
    layer = bpy.context.view_layer
    bones = rig.pose.bones
    order = FINGERS[1:]
    out = {}
    fists = {side: prop_name("fist", side) for side in skins}
    muted, turned = [], []
    try:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 1.0
        rig.update_tag()
        layer.update()
        for side, skin in skins.items():
            found = skin.faults(modelled[side])
            if not any(a != "thumb" for a, _b in found["cross"]):
                continue
            evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
            axes = {}
            for finger in order:
                knuckle = _drv(finger, 1, side)
                second = _driver_of(rig, _drv(finger, 2, side))
                if knuckle not in bones or second is None:
                    continue
                index = 2 if second.array_index == 0 else 0
                if finger == "middle":   # measured by _set_up while that knuckle had no sideways driver
                    way = signs.get((side, finger, "fan"), 0.0)
                else:
                    way = _fan_way(rig, signs, side, finger, knuckle, None, index,
                                   signs.get((side, finger, "spread"), 0.0))
                if not way:
                    continue
                curve = _driver_of(rig, knuckle, index)
                if curve is not None:
                    muted.append((curve, curve.mute))
                    curve.mute = True
                base = evaluated[knuckle].rotation_euler[index]
                turned.append((bones[knuckle], index, bones[knuckle].rotation_euler[index]))
                axes[finger] = (bones[knuckle], index, base, way)
            fan = dict.fromkeys(axes, 0.0)

            def apply(values):
                for finger, (pose, index, base, way) in axes.items():
                    pose.rotation_euler[index] = base + way * values[finger]
                rig.update_tag()
                layer.update()
                return skin.faults(modelled[side])

            def badness(faults):
                return (sum(faults["cross"].values()) + sum(faults["into"].values())
                        + 1000.0 * (sum(faults["far"].values()) + (faults["thumb"] or 0.0)))

            now = apply(fan)
            yield
            for _try in range(_FAN_TRIES):
                pairs = [(a, b) for a, b in now["cross"] if a != "thumb"]
                if not pairs:
                    break
                tries = []
                for a, b in pairs:
                    ia, ib = order.index(a), order.index(b)
                    for moved, step in (([a], -1), ([b], 1), (order[ib:], 1), (order[:ia + 1], -1)):
                        trial = dict(fan)
                        for finger in moved:
                            if finger in trial:
                                trial[finger] += step * _FAN_STEP
                        if trial != fan and all(abs(v) <= _FAN_MOST + 1e-9 for v in trial.values()):
                            tries.append(trial)
                best = None
                for trial in tries:
                    faults = apply(trial)
                    yield
                    if best is None or badness(faults) < best[0]:
                        best = (badness(faults), trial, faults)
                if best is None or best[0] >= badness(now):
                    break
                fan, now = best[1], best[2]
            out[side] = {finger: round(value, 5) for finger, value in fan.items() if value}
    finally:
        for pose, index, value in turned:
            pose.rotation_euler[index] = value
        for curve, mute in muted:
            curve.mute = mute
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 0.0
        rig.update_tag()
        layer.update()
    return out


def _fist_faults(rig, skins, modelled):
    """{side: what is still wrong with the finished fist at Fist 1}, for the fit record: {"crossings": pairs,
    thumb included, "into": pairs, "far_mm": mm the fingertips are beyond _TIP_KEEP, "thumb_mm": mm the thumb's pad
    is beyond _THUMB_ON}. One job step; the Fist sliders are put back to 0."""
    layer = bpy.context.view_layer
    fists = {side: prop_name("fist", side) for side in skins}
    out = {}
    try:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 1.0
        rig.update_tag()
        layer.update()
        for side, skin in skins.items():
            found = skin.faults(modelled[side])
            out[side] = {"crossings": sum(found["cross"].values()), "into": sum(found["into"].values()),
                         "far_mm": round(1000.0 * sum(found["far"].values()), 2),
                         "thumb_mm": round(1000.0 * (found["thumb"] or 0.0), 2)}
        yield
    finally:
        for side in skins:
            home_of(rig, fists[side])[fists[side]] = 0.0
        rig.update_tag()
        layer.update()
    return out


def _turn_sign(rig, bone, mode, index, tip, target, closer):
    """+1 when turning `bone` a little on its Euler axis `index` moves `tip` closer to `target` (closer=True) or
    further from it (closer=False); -1 otherwise. The bone is put back as it was."""
    pose = rig.pose.bones[bone]
    saved = pose.rotation_mode, pose.rotation_quaternion.copy(), pose.rotation_euler.copy()
    layer = bpy.context.view_layer
    try:
        pose.rotation_mode = mode
        pose.rotation_euler = (0.0, 0.0, 0.0)
        layer.update()
        before = (rig.pose.bones[tip].tail - target).length
        turned = Euler((0.0, 0.0, 0.0), mode)
        turned[index] = _TEST
        pose.rotation_euler = turned
        layer.update()
        after = (rig.pose.bones[tip].tail - target).length
    finally:
        pose.rotation_mode = saved[0]
        pose.rotation_quaternion, pose.rotation_euler = saved[1], saved[2]
        layer.update()
    return 1.0 if (after < before) == closer else -1.0


# ---------------------------------------------------------------- drivers
def _add_variable(driver, rig, name, prop):
    variable = driver.variables.get(name) or driver.variables.new()
    variable.name = name
    variable.type = "SINGLE_PROP"
    variable.targets[0].id_type = "OBJECT"
    variable.targets[0].id = rig
    variable.targets[0].data_path = slider_path(rig, prop)


def _expression_of(driver):
    """The driver as a scripted expression, so a slider can be added to it."""
    if driver.type == "SCRIPTED":
        return driver.expression
    names = [v.name for v in driver.variables if not v.name.startswith("kyh_")]
    if not names:
        return "0"
    if driver.type == "SUM":
        return "+".join(names)
    if driver.type == "AVERAGE":
        return "(%s)/%d" % ("+".join(names), len(names))
    return "%s(%s)" % (driver.type.lower(), ",".join(names))   # MIN / MAX


def _bend(curl, opened):
    """Driver expression: the bend in radians for Fist + finger (clamped to -1..1)."""
    value = "(%s+%s)" % (_HAND, _FINGER)
    return "max(min(%s,1),0)*%.6f+min(max(%s,-1),0)*%.6f" % (value, math.radians(curl), value, math.radians(-opened))


def _drive(rig, record, bone, index, expression, variables):
    """Add `expression` (in the variables {name: rig property}) to the bone's rotation_euler[index]: on top of a
    driver already there, or as a new driver. Notes what was there in `record`. Returns the F-curve."""
    path = 'pose.bones["%s"].rotation_euler' % bpy.utils.escape_identifier(bone)
    key = "%s|%d" % (path, index)
    curve = _driver_of(rig, bone, index)
    if curve is None:
        curve = rig.pose.bones[bone].driver_add("rotation_euler", index)
        curve.keyframe_points.clear()   # no mapping curve: the bend follows the sliders exactly
        for modifier in list(curve.modifiers):
            curve.modifiers.remove(modifier)
        driver = curve.driver
        driver.type = "SCRIPTED"
        record.setdefault(key, None)
        base = None
    else:
        driver = curve.driver
        if key not in record:
            record[key] = [driver.type, driver.expression]
        original = record[key]
        base = original[1] if original and original[0] == "SCRIPTED" else _expression_of(driver)
        driver.type = "SCRIPTED"
    for name, prop in variables.items():
        _add_variable(driver, rig, name, prop)
    driver.expression = expression if base is None else "(%s)+(%s)" % (base, expression)
    return curve


def set_up(rig):
    """Make the hand sliders now (scripts, tests, a job's step). Returns {side: [finger, ...]} that got them; raises
    ValueError without Rigify fingers."""
    return _drain(make_steps(rig))


def make_steps(rig):
    """Make Hand Sliders as job steps (Q-17: fitting the fist to the hand takes 5-15 s on the harness characters).
    Stopping at any step (Esc) or a failure gives the rig back as it was: no sliders, or the sliders made before
    (Update). Returns {side: [finger, ...]} that got them; raises ValueError without Rigify fingers."""
    found = hand_fingers(rig)
    if not found:
        raise ValueError("this character has no Rigify finger controls")
    before = _snapshot(rig) if is_set_up(rig) else None
    if before is not None:
        _undo_rig(rig)   # made again (Update): the sliders, their values and keys stay
    # The hand is measured many times while the sliders are made: only the rig needs to be evaluated for that.
    every = pm.character_meshes(bpy.context.scene, [rig])
    meshes = [o for o in every if not o.hide_viewport]
    for obj in meshes:
        obj.hide_viewport = True
    # The fit reads the hand with every slider at 0; the values (and keys) are given back afterwards. Keyed sliders
    # would take their keyed values on every update: their curves and the layers are muted meanwhile.
    saved = {p: home_of(rig, p)[p] for p in all_props() if p in home_of(rig, p)}
    muted = _mute_slider_keys(rig)
    made = None
    try:
        for prop in saved:
            home_of(rig, prop)[prop] = 0.0
        # Q-17: with a hand mesh, each finger's fist is fitted to it (its pad on the palm); without one (a rig
        # made in a test, the invariant Hero) the table above is used, as before.
        skins = (yield from _hand_skins_steps(rig, every, list(found))) if every else {}
        skins = {side: skin for side, skin in skins.items() if skin.usable()}
        scales, converge, signs = {}, {}, {}
        if skins:
            rig.update_tag()
            bpy.context.view_layer.update()
            fingers = {side: skin.crossings() for side, skin in skins.items()}   # the modelled hand
            modelled = {side: skin.modelled() for side, skin in skins.items()}
            yield from _set_up(rig, found, {side: dict.fromkeys(FINGERS[1:], _HEADROOM) for side in skins},
                               with_thumb=False, signs=signs)
            bpy.context.view_layer.update()
            scales = yield from _fit_fingers(rig, skins)
            _undo_rig(rig)
            yield from _set_up(rig, found, scales, with_thumb=False, signs=signs)
            converge = yield from _fit_converge(rig, skins, fingers)
            _undo_rig(rig)
        thumbs = {}
        result = yield from _set_up(rig, found, scales, skins, converge=converge, signs=signs, thumbs=thumbs)
        if skins:
            # The ball of the thumb moves when the thumb closes, after the fingers were fitted with it open (Elyms's
            # index went into it, Changli's stopped 1.1 cm short of it): the fingers are fitted again with the
            # thumb closed, the thumb kept.
            _undo_rig(rig)
            head = {side: {f: v * _REFIT_HEAD for f, v in scale.items()} for side, scale in scales.items()}
            yield from _set_up(rig, found, head, skins, converge=converge, signs=signs, thumbs=thumbs)
            scales = yield from _refit_closed(rig, skins, scales)
            _undo_rig(rig)
            result = yield from _set_up(rig, found, scales, skins, converge=converge, signs=signs, thumbs=thumbs)
            # Settling (27 Nov 2026): the finished fist is checked as its outcome is measured. Fingers fitted again
            # with the thumb closed can cross their neighbour at the knuckle (Mint, Elyms): they turn sideways. Then
            # the thumb is searched again near its pose against the finished fingers (the index fitted again can
            # meet it, Nanally's left hand), and turns on its own axis so its pad faces the index.
            fans = yield from _fan_fit(rig, skins, modelled, signs)
            if any(fans.values()):
                for side, fan in fans.items():
                    if fan:
                        converge.setdefault(side, {})["fan"] = fan
            _undo_rig(rig)
            starts = {side: thumbs.pop(side) for side in list(skins) if side in thumbs}
            result = yield from _set_up(rig, found, scales, skins, converge=converge, signs=signs, thumbs=thumbs,
                                        starts=starts, modelled=modelled)
            fit = fit_of(rig)
            fit["faults"] = yield from _fist_faults(rig, skins, modelled)
            rig[_FIT] = json.dumps(fit)
        made = result
        return made
    finally:
        if made is None:          # stopped or failed: nothing of this Make stays
            _undo_rig(rig)
            if before is not None:
                _restore(rig, before)
            for prop in all_props():   # sliders this Make added
                if prop not in saved:
                    home_of(rig, prop).pop(prop, None)
        for thing, mute in muted:
            thing.mute = mute
        for prop, value in saved.items():
            home_of(rig, prop)[prop] = value
        rig.update_tag()
        for obj in meshes:
            obj.hide_viewport = False
        bpy.context.view_layer.update()


def _snapshot(rig):
    """What the sliders made changed, to give back if an Update is stopped: our part of each driver (type,
    expression, our variables), the knuckles' rotation modes and Copy Rotation mixes, and the records."""
    record = json.loads(rig.get(_RECORD, "{}"))
    drivers = _drivers(rig)
    curves = {}
    for key in record:
        path, index = key.rsplit("|", 1)
        curve = drivers.find(path, index=int(index)) if drivers is not None else None
        if curve is not None:
            driver = curve.driver
            ours = [(v.name, v.targets[0].data_path) for v in driver.variables
                    if v.name in (_HAND, _FINGER, _SPREAD_VAR)]
            curves[key] = (driver.type, driver.expression, ours)
    bones = rig.pose.bones
    modes = {b: (bones[b].rotation_mode, tuple(bones[b].rotation_euler))
             for b in json.loads(rig.get(_MODES, "{}")) if b in bones}
    mixes = {b: [(c.name, c.mix_mode) for c in bones[b].constraints if c.type == "COPY_ROTATION"]
             for b in json.loads(rig.get(_MIXES, "{}")) if b in bones}
    props = {k: rig[k] for k in (_RECORD, _MODES, _MIXES, _VERSION, _FIT) if k in rig}
    return curves, modes, mixes, props


def _restore(rig, snapshot):
    """Put back what _snapshot saw (after _undo_rig took it away)."""
    curves, modes, mixes, props = snapshot
    record = json.loads(props.get(_RECORD, "{}"))
    drivers = rig.animation_data.drivers if rig.animation_data is not None else None
    touched = []
    for key, (kind, expression, ours) in curves.items():
        path, index = key.rsplit("|", 1)
        curve = drivers.find(path, index=int(index)) if drivers is not None else None
        if curve is None and record.get(key) is None:   # a driver the sliders had added
            curve = rig.driver_add(path, int(index))
            curve.keyframe_points.clear()
            for modifier in list(curve.modifiers):
                curve.modifiers.remove(modifier)
            drivers = rig.animation_data.drivers
        if curve is None:
            continue
        driver = curve.driver
        driver.type = kind
        for name, data_path in ours:
            variable = driver.variables.get(name) or driver.variables.new()
            variable.name, variable.type = name, "SINGLE_PROP"
            variable.targets[0].id_type, variable.targets[0].id = "OBJECT", rig
            variable.targets[0].data_path = data_path
        driver.expression = expression
        touched.append(curve)
    bones = rig.pose.bones
    for bone, (mode, euler) in modes.items():
        bones[bone].rotation_mode = mode
        bones[bone].rotation_euler = euler
    for bone, pairs in mixes.items():
        for name, mix in pairs:
            constraint = bones[bone].constraints.get(name)
            if constraint is not None:
                constraint.mix_mode = mix
    for key, value in props.items():
        rig[key] = value
    rig.update_tag()
    for curve in touched:
        curve.driver.is_valid = True


def _mute_slider_keys(rig):
    """Mute the hand sliders' F-curves in the rig's action and every NLA track (they could carry relaxed hands);
    returns [(curve or track, its mute before)] to give back."""
    from setup_wizard.kyoushvi.anim_utils import action_fcurves
    out = []
    for curve in action_fcurves(rig):
        if '["%s' % PREFIX in curve.data_path:
            out.append((curve, curve.mute))
            curve.mute = True
    animation = rig.animation_data
    for track in animation.nla_tracks if animation is not None else ():
        out.append((track, track.mute))
        track.mute = True
    return out


def _set_up(rig, found, scales, skins=None, with_thumb=True, converge=None, signs=None, thumbs=None, starts=None,
            modelled=None):
    """Make the drivers. `scales` {side: {finger: share of the table's curl}} (1 when missing); `skins` the hands'
    meshes the thumb is fitted against; with_thumb=False leaves the thumbs out (while the fingers are fitted);
    `converge` {side: {"take": Spread a fist takes away, "fan": {finger: radians}}} (_SPREAD_PER_FIST and no fan
    when missing); `signs` a cache of which way each finger closes and spreads, and `thumbs` of the thumbs' fist
    poses, shared by the passes of one Make; `starts` {side: a thumb pose to settle against the finished fingers}
    (with `modelled`, see _thumb_fist). Job steps (the thumb's search); returns {side: [finger, ...]}."""
    converge = converge or {}
    signs = {} if signs is None else signs
    thumbs = {} if thumbs is None else thumbs
    starts, modelled = starts or {}, modelled or {}
    record, modes, mixes, touched = {}, {}, {}, []
    skins = skins or {}
    clears, twists = {}, {}
    bones = rig.pose.bones
    try:
        for side, fingers in found.items():
            thumb = None   # the thumb's knuckle is made last: its fist pose is found against the closed fingers
            home = holder(rig, side) or rig
            # sliders made before they lived on the hand bone: moved there, values and keys kept
            moved = [p for p in slider_home.on_object(rig, PREFIX) if p.endswith(side)]
            slider_home.move(rig, holder(rig, side), moved)
            for kind in ("fist",) + FINGERS + ("spread",):
                prop = prop_name(kind, side)
                if prop not in home:
                    home[prop] = 0.0
                low = _SPREAD_LOW if kind == "spread" else -1.0
                hand = "left" if side == "L" else "right"
                if kind == "fist":
                    text = "Open (-1) or close (1) the whole %s hand" % hand
                elif kind == "spread":
                    text = "Spread the fingers of the %s hand (1) or bring them together (below 0)" % hand
                else:
                    text = "Close (1) or open (-1) the %s of the %s hand, added to Fist" % (kind, hand)
                home.id_properties_ui(prop).update(min=low, max=1.0, soft_min=low, soft_max=1.0, default=0.0,
                                                   description=text)
            for finger in fingers if with_thumb else [f for f in fingers if f != "thumb"]:
                second = _driver_of(rig, _drv(finger, 2, side))
                bend_index = second.array_index
                mode = bones[_drv(finger, 2, side)].rotation_mode
                if mode in ("QUATERNION", "AXIS_ANGLE"):
                    mode = "XYZ"
                spread_index = 2 if bend_index == 0 else 0
                knuckle = _drv(finger, 1, side)
                if bones[knuckle].rotation_mode != mode:
                    modes.setdefault(knuckle, bones[knuckle].rotation_mode)
                for constraint in bones[knuckle].constraints:
                    if constraint.type == "COPY_ROTATION" and constraint.mix_mode == "REPLACE":
                        mixes[knuckle] = [constraint.name, constraint.mix_mode]
                        constraint.mix_mode = "BEFORE"   # the knuckle's own turn (the slider) now counts too
                fresh = (side, finger, "close") not in signs   # measured on the rig now: a job step after it
                if fresh:
                    signs[(side, finger, "close")] = _closing_sign(rig, finger, side, bend_index)
                close = signs[(side, finger, "close")]
                share = scales.get(side, {}).get(finger, 1.0)
                curl = tuple(angle * share for angle in _CURL.get(finger, _CURL_FINGER))
                opened = _OPEN.get(finger, _OPEN_FINGER)
                variables = {_HAND: prop_name("fist", side), _FINGER: prop_name(finger, side)}
                bones[knuckle].rotation_mode = mode
                bones[knuckle].rotation_euler = (0.0, 0.0, 0.0)
                # Segments 2 and 3 now; the knuckle bends on the same axis (one roll along the chain). The thumb is
                # made after the other fingers.
                for segment in (2, 3) if finger != "thumb" else ():
                    expression = "%g*(%s)" % (close, _bend(curl[segment - 1], opened[segment - 1]))
                    touched.append(_drive(rig, record, _drv(finger, segment, side), bend_index, expression, variables))
                spread = 0.0
                if _SPREAD[finger]:
                    away = _tip("index", side) if finger == "thumb" else _tip("middle", side)
                    if (side, finger, "spread") in signs:
                        spread = signs[(side, finger, "spread")]
                    elif away in bones:
                        spread = signs[(side, finger, "spread")] = _turn_sign(
                            rig, knuckle, mode, spread_index, _tip(finger, side), bones[away].tail.copy(), closer=False)
                if finger == "thumb":
                    thumb = (knuckle, bend_index, spread_index, close, spread, variables)
                    continue
                if finger == "middle":   # measured now, while nothing turns this knuckle sideways
                    _fan_way(rig, signs, side, finger, knuckle, mode, spread_index, spread)
                expression = "%g*(%s)" % (close, _bend(curl[0], opened[0]))
                touched.append(_drive(rig, record, knuckle, bend_index, expression, variables))
                closing = "max(min(%s+%s,1),0)" % (_HAND, _FINGER)
                # Q-17 settling (_fan_fit): a finger that still crossed its neighbour at Fist 1 turns sideways at the
                # knuckle as it closes, `fan` radians at a fist, towards the pinky's side when positive.
                fan = converge.get(side, {}).get("fan", {}).get(finger, 0.0)
                way = _fan_way(rig, signs, side, finger, knuckle, mode, spread_index, spread) if fan else 0.0
                fanned = "+%g*%s*%.6f" % (way, closing, fan) if fan and way else ""
                if spread:
                    # Q-17: the fingers come together as the finger closes (Fist + finger, 0..1), by 0.3 of the
                    # Spread-1 angle at a fist; at Fist 0 Spread works as before. Never closer than Spread's own
                    # low end.
                    take = converge.get(side, {}).get("take", _SPREAD_PER_FIST)
                    expression = "%g*max(min(%s,1)-(%g)*%s,%g)*%.6f" % (spread, _SPREAD_VAR, take, closing,
                                                                     _SPREAD_LOW, math.radians(_SPREAD[finger]))
                    touched.append(_drive(rig, record, knuckle, spread_index, expression + fanned,
                                          dict(variables, **{_SPREAD_VAR: prop_name("spread", side)})))
                elif fanned:
                    touched.append(_drive(rig, record, knuckle, spread_index, fanned[1:], variables))
                if fresh:
                    yield
            if thumb is not None:
                knuckle, bend_index, spread_index, close, spread, variables = thumb
                rig.update_tag()
                for curve in touched:
                    curve.driver.is_valid = True
                if side not in thumbs:
                    thumbs[side] = yield from _thumb_fist(rig, side, knuckle, bend_index, spread_index, close,
                                                          skins.get(side), starts.get(side), modelled.get(side))
                bend, swing, axis, sign, clears[side], twist = thumbs[side]
                twists[side] = round(math.degrees(twist), 1)
                for segment in (2, 3):
                    expression = "%g*(%s)" % (sign, _bend(_CURL["thumb"][segment - 1], _OPEN["thumb"][segment - 1]))
                    touched.append(_drive(rig, record, _drv("thumb", segment, side), axis, expression, variables))
                value = "(%s+%s)" % (_HAND, _FINGER)
                opened = math.radians(-_OPEN["thumb"][0]) * close
                expression = "max(min(%s,1),0)*%.6f+min(max(%s,-1),0)*%.6f" % (value, bend, value, opened)
                touched.append(_drive(rig, record, knuckle, bend_index, expression, variables))
                expression = "max(min(%s,1),0)*%.6f" % (value, swing)
                if spread:
                    expression += "+%g*max(min(%s,1),%g)*%.6f" % (spread, _SPREAD_VAR, _SPREAD_LOW,
                                                                  math.radians(_SPREAD["thumb"]))
                touched.append(_drive(rig, record, knuckle, spread_index, expression,
                                      dict(variables, **{_SPREAD_VAR: prop_name("spread", side)})))
                if twist:   # Q-17: the pad turns towards the index as the thumb closes
                    expression = "max(min(%s,1),0)*%.6f" % (value, twist)
                    touched.append(_drive(rig, record, knuckle, 3 - bend_index - spread_index, expression, variables))
    except BaseException:   # stopped (Esc) or failed: what is made so far must be undoable
        rig[_RECORD], rig[_MODES], rig[_MIXES] = json.dumps(record), json.dumps(modes), json.dumps(mixes)
        raise
    rig[_RECORD] = json.dumps(record)
    rig[_MODES] = json.dumps(modes)
    rig[_MIXES] = json.dumps(mixes)
    rig[_VERSION] = VERSION
    rig[_FIT] = json.dumps({"generation": FIT_GENERATION, "mesh": {side: side in skins for side in found},
                            "scale": scales, "converge": converge, "thumb_crossings": clears,
                            "thumb_twist": twists})
    # Properties added from Python reach the evaluated rig only when it is tagged; a driver evaluated before that
    # cannot find its slider and stays marked invalid (as with the face sliders).
    rig.update_tag()
    for curve in touched:
        curve.driver.is_valid = True
    return found


def remove(rig):
    """Take the sliders away: Rigify's drivers get their own expression back, the added drivers go, the knuckle
    bones get their rotation mode back, and the slider properties and their keys are removed."""
    if rig is None:
        return 0
    count = _undo_rig(rig)
    slider_home.remove_keys(rig, PREFIX)
    for prop in all_props():
        home_of(rig, prop).pop(prop, None)
        rig.pop(prop, None)
    rig.update_tag()
    return count


def _undo_rig(rig):
    """Give the rig back what the sliders changed (drivers, mixes, rotation modes); the sliders stay."""
    record = json.loads(rig.get(_RECORD, "{}"))
    modes = json.loads(rig.get(_MODES, "{}"))
    mixes = json.loads(rig.get(_MIXES, "{}"))
    drivers = _drivers(rig)
    for key, original in record.items():
        path, index = key.rsplit("|", 1)
        curve = drivers.find(path, index=int(index)) if drivers is not None else None
        if curve is None:
            continue
        if original is None:
            drivers.remove(curve)
            continue
        driver = curve.driver
        for name in (_HAND, _FINGER, _SPREAD_VAR):
            variable = driver.variables.get(name)
            if variable is not None:
                driver.variables.remove(variable)
        driver.type = original[0]
        driver.expression = original[1]
    for bone, (name, mix) in mixes.items():
        pose = rig.pose.bones.get(bone)
        constraint = pose.constraints.get(name) if pose is not None else None
        if constraint is not None:
            constraint.mix_mode = mix
    for bone, mode in modes.items():
        pose = rig.pose.bones.get(bone)
        if pose is not None:
            pose.rotation_euler = (0.0, 0.0, 0.0)
            pose.rotation_mode = mode
            pose.rotation_quaternion = Quaternion()
    for key in (_RECORD, _MODES, _MIXES, _VERSION, _FIT):
        rig.pop(key, None)
    return len(record)


def relaxed_values(rig, side):
    """{slider: value} for one relaxed hand (Q-17): Fist RELAXED_FIST, each finger's own slider set so its curl is
    _RELAXED_SHARE of a table fist (least for the index, most for the pinky) whatever its fitted fist; the thumb and
    Spread at 0 (the thumb comes in with Fist). For Relax Hands, and for Walk and Idle to key the hands they write
    (queue_relaxed / write_relaxed). Fist 0 still means the hand as modelled."""
    scale = fit_of(rig).get("scale", {}).get(side, {})
    out = {prop_name("fist", side): RELAXED_FIST, prop_name("thumb", side): 0.0, prop_name("spread", side): 0.0}
    for finger, share in _RELAXED_SHARE.items():
        value = share / max(scale.get(finger, 1.0), 1e-6) - RELAXED_FIST
        out[prop_name(finger, side)] = round(max(-1.0, min(1.0, value)), 4)
    return out


def relax(rig):
    """Relax Hands: every hand that has sliders gets relaxed_values (no keys; a keyed slider takes its keyed value
    again on the next frame change, as with any slider)."""
    for side in SIDES:
        for prop, value in relaxed_values(rig, side).items():
            home = home_of(rig, prop)
            if prop in home:
                home[prop] = value
    rig.update_tag()


def queue_relaxed(rig, writer, frames, sides=SIDES):
    """Queue the relaxed hands as keys on `writer` (the caller's own keyops.Writer, so its Clear takes them out)
    at `frames` (rising). For a caller that keys the rig's action (Walk). Returns the keys queued; 0 without
    sliders."""
    if not is_set_up(rig):
        return 0
    frames = list(frames)
    count = 0
    for side in sides:
        for prop, value in relaxed_values(rig, side).items():
            if prop in home_of(rig, prop):
                count += writer.keys(slider_path(rig, prop), 0, frames, [value] * len(frames), group="Hands")
    return count


def write_relaxed(rig, channelbag, frames, sides=SIDES):
    """Write the relaxed hands into a layer's channelbag (an NLA layer such as "Animate Idle") at `frames`. The
    sliders' default is 0, so in a Combine layer the value adds to what the user keyed. Returns the keys written;
    0 without sliders."""
    if not is_set_up(rig):
        return 0
    frames = list(frames)
    count = 0
    for side in sides:
        for prop, value in relaxed_values(rig, side).items():
            if prop not in home_of(rig, prop):
                continue
            path = slider_path(rig, prop)
            curve = channelbag.fcurves.find(path, index=0) or channelbag.fcurves.new(path, index=0, group_name="Hands")
            count += keyops.write_curve(curve, frames, [value] * len(frames))
    return count


def mirror(rig, to_right=True):
    """Copy one hand's sliders to the other. Returns how many."""
    source, target = ("L", "R") if to_right else ("R", "L")
    count = 0
    for kind in ("fist",) + FINGERS + ("spread",):
        old, new = prop_name(kind, source), prop_name(kind, target)
        if old in home_of(rig, old) and new in home_of(rig, new):
            home_of(rig, new)[new] = home_of(rig, old)[old]
            count += 1
    rig.update_tag()
    return count


def entries(rig):
    """[(home, prop, data path)] of every hand slider (for autokey.key_changes)."""
    found = []
    for prop in all_props():
        home = home_of(rig, prop)
        if prop in home:
            found.append((home, prop, slider_path(rig, prop)))
    return found


def key_all(rig, frame):
    """Keyframe every hand slider at a frame (in the rig's action, group "Hands")."""
    count = 0
    for prop in all_props():
        home = home_of(rig, prop)
        if prop in home:
            home.keyframe_insert('["%s"]' % bpy.utils.escape_identifier(prop), frame=frame, group="Hands")
            count += 1
    return count


# ---------------------------------------------------------------- operators
def _rig(context):
    return pm.current_rig(context)


class KYOUSHVI_OT_HandsSetUp(Operator):
    bl_idname = "kyoushvi.hands_set_up"
    bl_label = "Make Hand Sliders"
    bl_description = ("Add sliders that open and close each hand (Fist), each finger, and spread the fingers. "
                      "They work on top of the finger controls, and you can keyframe them. Takes a few seconds "
                      "(Esc stops it and changes nothing): each finger's fist is fitted to this character's hand, so "
                      "the fingertips rest on the palm and the thumb on the fingers")
    bl_options = {"REGISTER"}   # the job pushes its own undo step when it finishes

    @classmethod
    def poll(cls, context):
        if not hand_fingers(_rig(context)):
            return False
        if jobs.would_refuse():
            cls.poll_message_set(jobs.busy_text())
            return False
        return True

    def invoke(self, context, _event):
        return self._start(context, None)

    def execute(self, context):
        return self._start(context, False)

    def _start(self, context, modal):
        rig = _rig(context)
        again = is_set_up(rig)

        def summary(found):
            missing = [side for side in SIDES if side not in (found or {})]
            note = " (no %s hand fingers found)" % ("left" if missing == ["L"] else "right") if missing else ""
            if again:
                return "Hand sliders updated; their values and keys stay%s" % note
            return "Hand sliders made: Fist, %s and Spread%s" % (", ".join(f.title() for f in FINGERS), note)

        name = "Update Hand Sliders" if again else "Make Hand Sliders"
        job = jobs.Job(name, make_steps(rig), summary=summary, text="Fitting the fist to the hand")
        return jobs.start(context, job, operator=self, modal=modal)


class KYOUSHVI_OT_HandsRemove(Operator):
    bl_idname = "kyoushvi.hands_remove"
    bl_label = "Clear Hand Sliders"
    bl_description = "Remove the hand sliders and their keyframes; the finger controls work as before"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        remove(_rig(context))
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Hand sliders cleared")
        return {"FINISHED"}


class KYOUSHVI_OT_HandsKey(Operator):
    bl_idname = "kyoushvi.hands_key"
    bl_label = "Key Hands"
    bl_description = "Keyframe every hand slider on the current frame, so the hands play back this way"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        count = key_all(_rig(context), context.scene.frame_current)
        self.report({"INFO"}, "%d hand sliders keyed on frame %d" % (count, context.scene.frame_current))
        return {"FINISHED"}


class KYOUSHVI_OT_HandsMirror(Operator):
    bl_idname = "kyoushvi.hands_mirror"
    bl_label = "Mirror Hands"
    bl_description = ("Give the other hand the same slider values. With Auto-key on, the sliders that change are "
                      "keyed at this frame")
    bl_options = {"REGISTER", "UNDO"}

    to_right: bpy.props.BoolProperty(name="Left to Right", default=True,
                                     description="Copy the left hand to the right one (off: right to left)")

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        rig = _rig(context)
        autokey.changed_by(context, rig, entries(rig), "Hands", lambda: mirror(rig, self.to_right))
        self.report({"INFO"}, "Hand sliders copied %s" % ("left to right" if self.to_right else "right to left"))
        return {"FINISHED"}


class KYOUSHVI_OT_HandsRelax(Operator):
    bl_idname = "kyoushvi.hands_relax"
    bl_label = "Relax Hands"
    bl_description = ("Give both hands a relaxed pose: Fist a quarter closed, the pinky curled most and the index "
                      "least, the thumb a little in. Fist 0 is still the hand as modelled. With Auto-key on, the "
                      "sliders that move are keyed at this frame")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        rig = _rig(context)
        autokey.changed_by(context, rig, entries(rig), "Hands", lambda: relax(rig))
        self.report({"INFO"}, "Hands relaxed: Fist %g, the pinky curled most" % RELAXED_FIST)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_HandsSetUp, KYOUSHVI_OT_HandsRemove, KYOUSHVI_OT_HandsKey, KYOUSHVI_OT_HandsMirror,
            KYOUSHVI_OT_HandsRelax)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    from setup_wizard.kyoushvi import setup_chores
    setup_chores.register()   # U-07: Upgrade this file (Update Face / Hand Sliders in one button)


def unregister():
    from setup_wizard.kyoushvi import setup_chores
    setup_chores.unregister()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
