# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-09: the Damped Tracking button, MikuMikuRig's damped tracking baked (4 Dec 2026).

Kyoushvi: "disini buat 2 tombol ... physics dan damped tracking"; "damped tracking nya ini pakai punya MMR lho".
MMR puts a Damped Track constraint on each free hair bone, aimed at the next bone (influence 0.4 on the hair of
Kyoushvi's friend's file, read only, never saved). The constraint makes a dependency cycle, so Blender reads the next
bone's head from the frame shown before: each frame the bone turns, by the influence, towards where its chain was a
frame ago, and the hair lags behind the motion. A bake of that rule matched the friend's file played in order (p50 and
p90 0.0 degrees, W-09 spec); jumping to a frame there gave up to 54 degrees else, as the live constraint depends on the
frames shown before. On one armature without that cycle a Damped Track does nothing in Blender 5.2 (0.002 degrees).
So nothing is put on the rig: the rule is baked here, with its own code (MMR has no licence: concept only, CLAUDE.md
code rule 7), into the spring layer (sway_spring.write_layer: Clear, Update after Motion and Breeze work on it):

- each frame, parents first, a chain bone is put where its parent and its own animation put it, then turned about its
  head towards where its own tail was on the frame before (in a connected chain the next bone's head, MMR's target),
  by its share of the shortest turn (as the constraint does); that tail first moves with the chain's anchor (the
  bone above the chain, the head for hair) by the anchor's mean move a frame over the ANCHOR_SECONDS around that
  frame (the bake reads the anchor's path first and looks ahead), so walking forward, and speeding up and slowing
  down, do not drag the hair back (_Tracker);
- with Limit Distance on, what the tracking gives is then turned off the face (pmx_physics._Keep, the same keeper as
  PMX physics) and the turn fades with FADE_SECONDS; the tracking itself carries on from its own frame before;
- the share is Tracking Softness at 30 fps (MMR's influence); at another rate it keeps the same lag (share());
- a pre-roll runs on the animation before the first frame until a bone remembers less than SETTLED of its turn (and
  of a kept turn): the first frame is the animation, and a re-bake of part of the frames (X-01) carries on from the
  frames before it. When the animation holds one pose before the first frame (standing, or Make Walk's lead-in key
  before a cut) there is nothing to carry on from: no pre-roll, the first frame is the animation (_held);
- no collision: Collide with Body and Objects are the Physics button's.

Round 2 (Kyoushvi, 4 Dec 2026 night: "Gunakan mmr setelah physics"): with After Physics (Part.on_physics) the
Physics button's bake runs first (sway_spring.engine_steps) and the tracking starts from its result: a bone's own
"animation" is the rotation Physics gave it on that frame (damped_steps `base`). Only the bones Physics moved are
tracked; the others (clothes with no PMX physics that follow the body) stay as Physics left them. No pre-roll: the
first frame is the Physics result. In the friend's file the order is the other way (Damped Track, then Copy
Transforms from the rigid body), so there physics overrides the tracking and it barely shows.

W-10 (Kyoushvi, 4 Dec 2026: "aku ingin dibuat lebih sempurna lagi hasilnya"):
- After Physics leaves tails and clothes as Physics made them (_physics_only): the friend gives them physics and keeps
  damped tracking for bangs, ears and short hair, and on Physics the tracking made Yvonne's tail whip;
- a bone's share goes by the bones of its chain (share, chain_factor): in MMR the lag of every bone adds up, and
  a 7- to 11-bone chain (Yvonne's PMX hair) trailed 2 to 6 times as far at the tip as MMR hair of 4 bones; chains
  of 4 bones or fewer track as before;
- the anchor's mean move stays within what the anchor did over the PAST_SECONDS before (_Tracker._moves), so the hair
  does not go before the body when a walk starts from standing.
"""

import math
import time

from mathutils import Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import bake, jobs, pmx_physics

REFERENCE_FPS = 30.0            # Tracking Softness is MMR's influence at this rate (MMD runs at 30 fps) ...
REFERENCE_BONES = 4             # ... on a chain of this many bones (W-10: MMR-like hair; share())
CHAIN_POWER = 2.0               # a chain of n bones lags ((REFERENCE_BONES + 1) / (n + 1)) ** this a bone (share())
SETTLED = 0.001                 # the pre-roll runs until a bone remembers less than this share of its turn ...
PREROLL_MAX_SECONDS = 2.0       # ... or this long at most
ANCHOR_SECONDS = 1.0            # a chain moves with its anchor's mean move over this long, around the frame (_Tracker)
PAST_SECONDS = 0.5              # W-10: ... kept within the anchor's moves over this long before the frame (_moves)
FADE_SECONDS = 0.25             # Limit Distance's turn on a bone fades with this time constant (_Tracker)
_Y = Vector((0.0, 1.0, 0.0))


def share(softness, fps, bones=REFERENCE_BONES):
    """The share of the turn towards last frame's tail a bone takes each frame at `fps`, for Tracking Softness
    `softness` (MMR's influence at 30 fps), on a chain of `bones` bones. A bone that moves steadily lags s / (1 - s)
    times its move per frame, so at 30 fps its lag is softness / (1 - softness) x the move in 1/30 s; the share keeps
    that lag (in degrees) at any rate. 0 and 1 stay as they are.

    W-10: each bone lags on top of the bones above it, so in MMR a chain's tip lags the more the more bones the chain
    has (a 7-bone chain 2.1 to 2.7 times as far as a 4-bone chain of the same length when the head turns or nods, an
    11-bone chain 3.4 to 5.7 times; Yvonne's PMX hair has 3, 8 and 11). A bone of a longer chain lags
    chain_factor(n) of that, so its tip lags about as far as the tip of a REFERENCE_BONES chain (hair as MMR rigs
    it), which keeps MMR's influence; a shorter chain keeps it as it is."""
    s = min(1.0, max(0.0, float(softness)))
    if s <= 0.0 or s >= 1.0:
        return s
    fps = max(1e-6, float(fps))
    lag = s / (1.0 - s) * fps / REFERENCE_FPS * chain_factor(bones)
    return lag / (1.0 + lag)


def chain_factor(bones):
    """What a bone of a chain of `bones` bones lags, as a share of a bone of a REFERENCE_BONES chain, so both tips
    lag about alike. Worked out on the tracking itself: one bone that turns steadily lags lag = s / (1 - s) x its
    turn, and the bones under it add up, a chain's tip by about (n + 1)(n + 2) / 6 times that when the head turns
    about the root, n (n + 1) / 2 when the root moves; ((REFERENCE_BONES + 1) / (n + 1)) ** CHAIN_POWER keeps the tip
    of a chain of 5 to 11 bones at 0.9 to 1.17 times a 4-bone chain's when the head turns or nods, at Softness 0.2
    to 0.7 and chains 25 to 80 cm long. Chains of REFERENCE_BONES or fewer stay at 1 (their tip lags less than a
    4-bone chain's, as in MMR): more lag on them made Yvonne's 3-bone bangs trail 4.6 cm when a walk starts (3.4 cm
    without) and her 1-bone sleeves sink into the body (W-10)."""
    count = max(1, int(bones))
    return min(1.0, ((REFERENCE_BONES + 1.0) / (count + 1.0)) ** CHAIN_POWER)


def chain_bones(bones):
    """{bone name: how many bones the chain through it has}: its parents among `bones` up to the chain's anchor,
    itself, and its longest line of children among `bones` (a fork counts the longer way)."""
    by_name = {bone.name: bone for bone in bones}
    up, down = {}, {}

    def above(bone):
        if bone.name not in up:
            parent = bone.parent
            up[bone.name] = above(parent) + 1 if parent is not None and parent.name in by_name else 0
        return up[bone.name]

    def below(bone):
        if bone.name not in down:
            down[bone.name] = max((below(child) + 1 for child in bone.children if child.name in by_name), default=0)
        return down[bone.name]

    return {name: above(bone) + 1 + below(bone) for name, bone in by_name.items()}


def preroll(shares, fps):
    """Frames before the first baked frame for the largest share to settle below SETTLED (at most
    PREROLL_MAX_SECONDS)."""
    most = max(shares, default=0.0)
    longest = int(math.ceil(PREROLL_MAX_SECONDS * max(1.0, float(fps))))
    if most <= 0.0:
        return 0
    if most >= 1.0:
        return longest
    return min(longest, int(math.ceil(math.log(SETTLED) / math.log(most))))


def tracked(rotation, head, goal, amount):
    """Armature-space `rotation` of a bone whose head is at `head`, turned towards point `goal` by `amount` of the
    shortest turn that aims its Y axis there (a Damped Track constraint with influence `amount`). Returns the new
    rotation and the turn's angle (radians)."""
    aim = rotation @ _Y
    to = goal - head
    if amount <= 0.0 or to.length < 1e-7 or aim.length < 1e-9:
        return rotation, 0.0
    turn = Quaternion().slerp(aim.rotation_difference(to), amount)
    return turn @ rotation, turn.angle


class DampedSim(pmx_physics.BulletSim):
    """What sway_spring.write_layer reads from a finished bake (the Spring interface), filled by damped tracking."""

    def __init__(self, scene, rig, parts, skip=()):
        super().__init__(scene, rig, parts, skip)
        self.engine = "DAMPED"


class _Tracker:
    """Each chain bone's rotation (its quaternion channel, local) on the frame shown, root bones first.

    The tracking: the bone's animation, turned towards last frame's tail by its share (MMR), that tail moved first by
    the chain's anchor's mean move a frame over the ANCHOR_SECONDS around the frame (the anchor: the nearest bone
    above the bone that is not tracked, the head for hair; its path is read first, follow()). MMR aims at last frame's
    tail where it was, so a steady walk forward drags the hair back by softness / (1 - softness) of its move a frame
    on every bone, on every frame of the walk: Yvonne's bangs went up to 9.9 cm into her face on Walk Forward. With
    the mean move taken out a steady walk leaves the hair hanging, and so do its speeding up and slowing down: a mean
    over the second before is half a second late, and Make Walk Forward, which speeds up from standing over its first
    1.3 s, then dragged her bangs and locks back 10 cm on average (29 cm at most) while it did (what the mean left
    of the head's speed: rms 1.38 cm a frame, 0.35 around the frame). The steps' bob and sway and every turn of the
    head still swing the hair as in MMR (In Place the mean move is about nothing: MMR's tracking). A mean over a
    whole second leaves out the walk's steps; the path is the animation's, so a re-bake of part of the frames reads
    the same means (damped_steps).

    Limit Distance (`keep`, a pmx_physics._Keep, or None): what the tracking gives is then turned off the face about
    the bone's head, and the tracking carries on from its own last frame, as PMX physics keeps Bullet's (fed back, the
    kept turn made Yvonne's side locks jump 30 to 40 degrees on and off: hair p99 28.6 degrees per 1/60 s). Each bone
    keeps its turn (in its parent's space) and the turn fades with FADE_SECONDS, the keeper adding what the faded turn
    leaves in the face; dropped at once, a lock the face let go jumped back (max 21 degrees per 1/60 s, faded 11.6).
    When no turn up to a right angle clears a bone, it keeps the turn of the frame before."""

    def __init__(self, rig, sim, fps, keep=None, physics=None, bones=None):
        self.keep = keep if keep else None
        self.physics = physics or {}   # {bone name: {frame: Quaternion}}: what Physics gave it (After Physics)
        count = chain_bones(sim.bones)   # W-10: a bone's share goes by its chain's bones (share())
        bones = sim.bones if bones is None else bones
        names = {bone.name for bone in bones}
        depth = {bone.name: len(bone.parent_recursive) for bone in bones}
        share_of = {bone.name: share(part.softness, fps, count[bone.name]) for part in sim.parts for bone in part.bones}
        self.rows = []
        for bone in sorted(bones, key=lambda bone: depth[bone.name]):
            parent = bone.parent
            to_rest = (parent.bone.matrix_local.inverted() @ bone.bone.matrix_local if parent is not None
                       else bone.bone.matrix_local.copy())
            anchor = parent
            while anchor is not None and anchor.name in names:
                anchor = anchor.parent
            self.rows.append((bone, to_rest, share_of[bone.name], bone.bone.length,
                              anchor.name if anchor is not None else None))
        self.anchors = {name: rig.pose.bones[name] for *_row, name in self.rows if name is not None}
        self.half = max(1, int(round(ANCHOR_SECONDS * float(fps) / 2.0)))   # frames each side of the mean move
        self.past = min(self.half, max(1, int(round(PAST_SECONDS * float(fps)))))   # frames of moves it stays within
        self.path = {}          # {frame: {anchor: its head, armature space}} (follow)
        self.fade = math.exp(-1.0 / (FADE_SECONDS * max(1.0, float(fps))))   # what a kept turn keeps a frame
        self.shares = sorted({amount for _bone, _to_rest, amount, _length, _anchor in self.rows})
        self.before = None      # {bone name: armature-space matrix} of the tracking alone, the frame before
        self.held = {}          # {bone name: Limit Distance's turn, parent space}
        self.most = 0.0         # the largest turn of one frame, degrees

    def follow(self, scene, first, last, start=None, total=0):
        """The steps that read where each anchor is, from `first` - half to `last` (the mean move around a frame
        needs half a window before and after it). After `last` the anchors go on with their steady move there
        (_speeds): what the animation does after the last frame is never seen, and a walk that ends while walking
        is not dragged in its last half second by a stop after it. With `start` (the animation holds one pose before
        it: _held) the frames before `start` are not read either: the anchors go on backwards from it, so a walk
        cycle that walks from its first frame is not dragged in its first half second."""
        begin = first - self.half if start is None else start
        for frame in range(begin, last + 1):
            bake.set_frame(scene, frame)
            self.path[frame] = {name: bone.matrix.to_translation() for name, bone in self.anchors.items()}
            yield jobs.Progress(0, total, "Damped Tracking: following the body, frame %d" % frame)
        ends = [(last, max(begin, last - 2 * self.half), range(last + 1, last + self.half + 1))]
        if start is not None:
            ends.append((start, min(last, start + 2 * self.half), range(first - self.half, start)))
        for at, other, frames in ends:
            speeds = self._speeds(at, other)
            for frame in frames:
                self.path[frame] = {name: self.path[at][name] + speeds[name] * (frame - at) for name in self.anchors}

    def _speeds(self, at, other):
        """{anchor: its steady move a frame at frame `at`}: its mean move between `at` and `other` (a second on or
        back), as far as its move over the frame next to `at` goes that way (a walk cycle walks from its first frame
        and to its last; a body that starts from standing, stops, or walks in place has none)."""
        if other == at:
            return {name: Vector() for name in self.anchors}
        near = at + (1 if other > at else -1)
        speeds = {}
        for name in self.anchors:
            here = self.path[at][name]
            mean = (self.path[other][name] - here) / (other - at)
            step = (self.path[near][name] - here) / (near - at)
            size = mean.length_squared
            speeds[name] = mean * (0.0 if size < 1e-12 else min(1.0, max(0.0, step.dot(mean) / size)))
        return speeds

    def _moves(self, frame):
        """{anchor: its mean move a frame (armature space) over the frames around `frame`}, along its way no faster
        than its fastest move and no slower than its slowest over the PAST_SECONDS up to `frame` (W-10). The mean
        around the frame sees ahead: Make Walk Forward speeds up from standing, and Yvonne's bangs led the head by
        2.7 cm on its 4th frame (they went forward before the body did). Kept within what the anchor has just done,
        the hair does not go before a move, nor fall back before a stop; when the body starts or stops all at once it
        still trails or swings on (the mean around the frame, once the move is in the half second before)."""
        before, after = self.path[frame - self.half], self.path[frame + self.half]
        moves = {}
        for name in self.anchors:
            mean = (after[name] - before[name]) / (2.0 * self.half)
            size = mean.length
            if size < 1e-9:
                moves[name] = mean
                continue
            way = mean / size
            done = [(self.path[at][name] - self.path[at - 1][name]).dot(way)
                    for at in range(frame - self.past + 1, frame + 1)]
            moves[name] = way * min(max(size, min(done)), max(done))
        return moves

    def read(self, frame):
        """The tracked rotations on `frame` (the frame shown), {bone name: (w, x, y, z)}."""
        moves = self._moves(frame)
        before, alone, posed, out = self.before, {}, {}, {}
        for bone, to_rest, amount, length, anchor in self.rows:
            parent = bone.parent
            location, rotation, scale = bone.matrix_basis.decompose()
            moved = self.physics.get(bone.name)
            if moved is not None:   # After Physics: the tracking starts from what Physics gave the bone
                rotation = moved.get(frame, rotation)
            # the tracking alone: under its parent's tracking (or its parent's pose), turned towards last frame's tail
            above = Matrix.Identity(4) if parent is None else alone.get(parent.name, parent.matrix)
            base = above @ to_rest
            spin = pmx_physics._rotation(base)
            want = spin @ rotation   # the animation, armature space
            head = (base @ Matrix.Translation(location)).to_translation()
            if before is not None and bone.name in before:
                goal = before[bone.name] @ Vector((0.0, length, 0.0))
                if anchor is not None:
                    goal = goal + moves[anchor]
                want, angle = tracked(want, head, goal, amount)
                self.most = max(self.most, math.degrees(angle))
            local = spin.inverted() @ want
            alone[bone.name] = base @ Matrix.LocRotScale(location, local, scale)
            # what is written: under its parent as written, turned off the face (Limit Distance)
            above = Matrix.Identity(4) if parent is None else posed.get(parent.name, parent.matrix)
            base = above @ to_rest
            last = self.held.get(bone.name)
            hold = Quaternion() if last is None else Quaternion().slerp(last, self.fade)
            matrix = base @ Matrix.LocRotScale(location, hold @ local, scale)
            if self.keep is not None:
                turn = self.keep.turn(bone.name, matrix, length)
                if turn is not None:   # about its head: the head stays where its parent put it
                    spin = pmx_physics._rotation(base)
                    hold = (spin.inverted() @ turn @ spin) @ hold
                elif last is not None and not self.keep.clear(bone.name, matrix, length):
                    hold = last        # no turn up to a right angle clears it: as on the frame before
                matrix = base @ Matrix.LocRotScale(location, hold @ local, scale)
            if hold.angle > 1e-6:
                self.held[bone.name] = hold
            else:
                self.held.pop(bone.name, None)
            local = hold @ local
            posed[bone.name] = matrix
            out[bone.name] = (local.w, local.x, local.y, local.z)
        self.before = alone
        return out


SAME = 1e-6     # a channel or matrix value within this of another is the same pose (_held)


def _pose(tracker):
    """What the tracking reads of the animation on the frame shown: each anchor's matrix and each tracked bone's
    channels, as numbers."""
    values = []
    for bone in tracker.anchors.values():
        values.extend(value for row in bone.matrix for value in row)
    for bone, *_rest in tracker.rows:
        values.extend(value for row in bone.matrix_basis for value in row)
    return values


def _held(scene, tracker, start, lead):
    """True when the animation holds one pose on the frame before `start` and `lead` frames before it: the frames
    before are a still pose, or another shot before a cut into the first frame. Make Walk keys the pose it started
    from on the frame before the walk; Yvonne's head comes 6 cm from it in a frame, and her bangs swung 52 to 57
    degrees in the walk's first frames when the pre-roll ran over it (Physics 15)."""
    bake.set_frame(scene, start - 1)
    before = _pose(tracker)
    bake.set_frame(scene, start - lead)
    return all(abs(a - b) <= SAME for a, b in zip(before, _pose(tracker)))


def _physics_rows(sim, base):
    """{bone name: {frame: Quaternion}}: the rotation `base` (a finished Physics bake) gave each bone of the parts with
    After Physics."""
    onto = {bone.name for part in sim.parts if getattr(part, "on_physics", False) for bone in part.bones}
    rows = {}
    for name, (frames, quats) in (getattr(base, "sample_arrays", None) or {}).items():
        if name in onto and len(frames):
            rows[name] = {int(round(frame)): Quaternion(quat) for frame, quat in zip(frames.tolist(), quats.tolist())}
    return rows


def _physics_only(rig, sim):
    """W-10: the bones After Physics leaves as Physics made them: the clothes, and the tails among the hair (the
    chain classes of sway_spring, spring_solver.classify). Kyoushvi's friend gives tails and clothes physics and keeps
    damped tracking for bangs, ears and short hair; on top of Physics the tracking made Yvonne's tail whip (tip
    flicker p99 14.5-16.7 degrees per 1/60 s, Physics 0.6-8.1) and her clothes' edges shake (4.5-4.7, Physics 2.5)."""
    from setup_wizard.kyoushvi import spring_solver, sway_spring
    head = sway_spring._head_reference(rig)
    kept = set()
    for part in sim.parts:
        if not getattr(part, "on_physics", False):
            continue
        for chain in part.chains:
            kind = chain[0].get(sway_spring.CLASS_PROP)
            if not (isinstance(kind, str) and kind in spring_solver.CLASSES):
                points = [tuple(bone.bone.head_local) for bone in chain] + [tuple(chain[-1].bone.tail_local)]
                kind = spring_solver.classify(part.name, points, head, chain[0].name)
            if part.name != "HAIR" or kind == "TAIL":
                kept.update(bone.name for bone in chain)
    return kept


def damped_steps(scene, rig, parts, *, text="frame", skip=(), base=None):
    """The steps of a Make Spring job with Damped Tracking; returns a finished DampedSim (nothing written: the job's
    commit calls sway_spring.write_layer). base: the finished Physics bake of the parts with After Physics
    (Part.on_physics, round 2): their bones are tracked from it, and only the bones it moved. The scene is left as
    before, also on Esc."""
    from setup_wizard.kyoushvi import sway_spring, timebase
    Progress = jobs.Progress
    sim = DampedSim(scene, rig, parts, skip)
    if not sim.parts:
        return sim
    total = len(sim.frames)
    fps = timebase.fps(scene)
    physics = _physics_rows(sim, base)
    onto = {bone.name for part in sim.parts if getattr(part, "on_physics", False) for bone in part.bones}
    as_physics = _physics_only(rig, sim)   # W-10: tails and clothes keep the Physics result
    bones = [bone for bone in sim.bones if bone.name not in onto or (bone.name in physics and
                                                                       bone.name not in as_physics)]
    names = {bone.name for bone in bones}
    limited = {bone.name for part in sim.parts if part.limit for bone in part.bones} & names
    keep = None
    if limited:
        yield Progress(0, total, "Damped Tracking: reading the face")
        started = time.perf_counter()
        keep = pmx_physics._Keep(scene, rig, sim, limited)
        sim.report.update(keep_seconds=round(time.perf_counter() - started, 2),
                          keep_face=sum(len(needs) for _shell, needs in keep.shells))
    tracker = _Tracker(rig, sim, fps, keep, physics, bones)
    # the frames before, until the tracking (and a kept turn) settles; none on a Physics result (it starts there)
    lead = 0 if onto else preroll(tracker.shares + ([tracker.fade] if tracker.keep is not None else []), fps)
    sim.report.update(on_physics=bool(onto), physics_bones=len(physics),
                      physics_kept=len(as_physics & set(physics)))
    with bake.stepping(scene, [rig]), sway_spring._sampling(rig, sim):
        held = _held(scene, tracker, sim.frames[0], max(lead, tracker.half))
        if held:   # nothing to carry on from: the hair starts on the first frame's animation
            lead = 0
        first = sim.frames[0] - lead
        yield from tracker.follow(scene, first, sim.frames[-1], start=sim.frames[0] if held else None, total=total)
        sim.report.update(baked_bones=len(tracker.rows), preroll=lead, held=held, window=2 * tracker.half,
                          anchors=sorted(tracker.anchors),
                          softness=sorted({round(part.softness, 3) for part in sim.parts}),
                          share=[round(amount, 4) for amount in tracker.shares])
        frames = []
        for frame in range(first, sim.frames[-1] + 1):
            clock = time.perf_counter()
            bake.set_frame(scene, frame)
            values = tracker.read(frame)
            if frame >= sim.frames[0]:
                for name, value in values.items():
                    sim._rows.setdefault(name, []).append(value)
                frames.append(frame)
                sim.stepped += 1
            sim.step_seconds += time.perf_counter() - clock
            done = max(0, frame - sim.frames[0] + 1)
            yield Progress(done, total, "%s %d (Damped Tracking%s)" % (text, frame,
                                                                       ", the frames before" if done == 0 else ""))
    sim.finish(frames)
    sim.report.update(kept=keep.turned if keep is not None else 0,
                      kept_most=round(keep.most, 1) if keep is not None else 0.0,
                      kept_bones=len(tracker.held), most_turn=round(tracker.most, 2))
    return sim
