# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Frame stepping for every Animate bake: only what the rigs need is evaluated (ROADMAP-10 S1-03).

Audit PERF-01 (part), PERF-V1, ENG-08. A bake steps the scene frame by frame and reads the rig. Every visible mesh was
evaluated on every frame (a WuWa body ~45 ms, Geometry Nodes and outlines included), and the eight copies of "hide
the meshes" hid only the baked character's own meshes: Copy Motion's re-bake still evaluated the source character.
stepping() hides every geometry object the rigs do not need, for as long as the frames are stepped, and puts every
one back exactly, also when the bake stops with an error or with Esc (a job's generator closed at its yield).

What the rigs need (needs()): the rigs, their parents, every object a constraint of theirs (object or pose bone)
points at, the objects behind their drivers' targets (a shape key's mesh, an object's data), and the same again for
each object found, including the objects the modifiers of a kept mesh point at (Armature, Shrinkwrap, Geometry Nodes
object and collection inputs, ...). Those stay visible, so the rigs evaluate exactly as before: the Blender test
compares bone matrices with and without stepping bit for bit.

API
    GEOMETRY_TYPES   object types that are hidden: everything that evaluates geometry (meshes, curves, hair curves,
                     text, metaballs, point clouds, volumes, Grease Pencil); collection instancers are hidden too
    needs(objects, scene=None) -> set of Objects       the objects plus everything their evaluation depends on
    stepping(scene, rigs, *, keep=(), bare=(), types=GEOMETRY_TYPES, restore_frame=True)  (context manager)
        keep: more objects whose evaluated result the bake reads (a floor for ray casts, a face reader mesh)
        bare: objects kept evaluated with their viewport modifiers off and their shape keys muted (driver values
              are still worked out, the mesh is not reshaped: Copy Motion's face reader)
        restore_frame: go back to the frame (and subframe) the scene was on, once everything is visible again
        Yields a Stepping record: .hidden (objects it hid), .kept (geometry left visible because needed, kept or
        not in Object Mode), .locked (linked objects it cannot change), .bared, .frame, .gone (objects removed
        during the block, so not shown again: the bake removed them itself).
        Never shows an object: one hidden before (by the user, or by an outer stepping) stays hidden. Objects in
        Edit, Sculpt or Paint Mode stay visible. Nesting works; each level restores what it changed. Blender
        deselects an object disabled in viewports, so the selection (per view layer) and the active object come
        back too.
    sample(scene, frames, read, *, text="frame") -> generator; `yield from` it in a job
        For each frame (whole or fractional, in the given order): set the scene to it, call read(frame), yield a
        jobs.Progress. Returns the list of read() results. Closed early (Esc), it stops before the next frame.
    set_frame(scene, frame)    frame_set with the fraction as subframe (-1.25 -> frame -2, subframe 0.75)

This module imports bpy only inside the functions that need Blender. Spec: docs/kyoushvi/specs/S1-03.md.
"""
import math
from contextlib import contextmanager

GEOMETRY_TYPES = frozenset({"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME",
                            "GREASEPENCIL"})

_POINTERS = {}   # RNA struct identifier -> names of its Object / Collection pointer properties


class Stepping:
    """What one stepping() block changed, and so must put back."""

    def __init__(self, frame):
        self.frame = frame          # (frame_current, frame_subframe) when the block began
        self.hidden = []            # objects whose hide_viewport it set
        self.kept = []              # geometry left visible: needed, kept, or not in Object Mode
        self.locked = []            # linked objects whose visibility cannot be changed
        self.bared = []             # objects whose modifiers / shape keys it switched off
        self.gone = 0               # objects (or the scene) removed during the block: nothing to put back there
        self._modifiers = []        # modifiers it switched off in the viewport
        self._blocks = []           # shape keys it muted
        self._selected = []         # (object, view layer) it hid while selected: Blender deselects a hidden object
        self._active = []           # (view layer, active object) when the block began

    def __repr__(self):
        return "<Stepping hidden=%d kept=%d locked=%d bared=%d>" % (len(self.hidden), len(self.kept),
                                                                    len(self.locked), len(self.bared))


# ---------------------------------------------------------------- what the rigs need
def _fixed(prop):
    return getattr(getattr(prop, "fixed_type", None), "identifier", "")


def _pointer_objects(struct, cache=True):
    """Objects a struct's Object / Collection pointer properties point at (a collection gives all its objects)."""
    import bpy
    key = struct.bl_rna.identifier
    names = _POINTERS.get(key) if cache else None
    if names is None:
        names = tuple(prop.identifier for prop in struct.bl_rna.properties
                      if prop.type == "POINTER" and _fixed(prop) in ("Object", "Collection"))
        if cache:
            _POINTERS[key] = names
    for name in names:
        value = getattr(struct, name, None)
        if isinstance(value, bpy.types.Object):
            yield value
        elif isinstance(value, bpy.types.Collection):
            yield from value.all_objects


def _constraint_objects(constraint):
    yield from _pointer_objects(constraint)
    for target in getattr(constraint, "targets", ()):   # Armature constraint: one target per bone
        if getattr(target, "target", None) is not None:
            yield target.target


class _DataOwners:
    """Which objects use a data-block (mesh, curve, shape keys, ...): a driver may read the data, not the object."""

    def __init__(self, scene):
        self.scene = scene
        self._by_pointer = None

    def objects_of(self, block):
        import bpy
        if isinstance(block, bpy.types.Object):
            return (block,)
        if self._by_pointer is None:
            self._by_pointer = {}
            objects = self.scene.objects if self.scene is not None else bpy.data.objects
            for obj in objects:
                data = obj.data
                if data is None:
                    continue
                self._by_pointer.setdefault(data.as_pointer(), []).append(obj)
                keys = getattr(data, "shape_keys", None)
                if keys is not None:
                    self._by_pointer.setdefault(keys.as_pointer(), []).append(obj)
        return self._by_pointer.get(block.as_pointer(), ())


def _direct_needs(obj, owners):
    if obj.parent is not None:
        yield obj.parent
    for constraint in obj.constraints:
        yield from _constraint_objects(constraint)
    pose = obj.pose if obj.type == "ARMATURE" else None
    if pose is not None:   # a freshly made armature has no pose yet
        for bone in pose.bones:
            for constraint in bone.constraints:
                yield from _constraint_objects(constraint)
    data = obj.data
    for holder in (obj, data, getattr(data, "shape_keys", None) if data is not None else None):
        animation = getattr(holder, "animation_data", None) if holder is not None else None
        if animation is None:
            continue
        for curve in animation.drivers:
            for variable in curve.driver.variables:
                for target in variable.targets:
                    if target.id is not None:
                        yield from owners.objects_of(target.id)
    for modifier in obj.modifiers:
        yield from _pointer_objects(modifier)
        if modifier.type == "NODES":
            yield from _node_inputs(modifier)
            if modifier.node_group is not None:
                yield from _tree_objects(modifier.node_group, set())


def _node_inputs(modifier):
    """A Geometry Nodes modifier's Object / Collection inputs. Blender 5 keeps them in modifier.properties.inputs:
    one struct per socket (made for each node tree, so not cached), its .value the object."""
    inputs = getattr(getattr(modifier, "properties", None), "inputs", None)
    if inputs is None:
        return
    for prop in inputs.bl_rna.properties:
        if prop.type != "POINTER" or prop.identifier == "rna_type":
            continue
        socket = getattr(inputs, prop.identifier, None)
        if socket is not None:
            yield from _pointer_objects(socket, cache=False)


def _tree_objects(tree, seen):
    """Objects a node tree names itself: a socket's own value (Object Info), a node's object, nested groups too."""
    if tree in seen:
        return
    seen.add(tree)
    for node in tree.nodes:
        yield from _pointer_objects(node)
        for socket in node.inputs:
            if socket.type in ("OBJECT", "COLLECTION"):
                yield from _pointer_objects(socket)
        if node.type == "GROUP" and node.node_tree is not None:
            yield from _tree_objects(node.node_tree, seen)


def needs(objects, scene=None):
    """`objects` plus every object their evaluation depends on (see the module docstring)."""
    owners = _DataOwners(scene)
    found = set()
    todo = [obj for obj in objects if obj is not None]
    while todo:
        obj = todo.pop()
        if obj in found:
            continue
        found.add(obj)
        todo.extend(other for other in _direct_needs(obj, owners) if other not in found)
    return found


# ---------------------------------------------------------------- stepping
def _hideable(obj, types):
    if obj.type in types:
        return True
    return obj.type == "EMPTY" and obj.instance_type == "COLLECTION" and obj.instance_collection is not None


def _bare(obj, state):
    state.bared.append(obj)
    for modifier in obj.modifiers:
        if modifier.show_viewport:
            modifier.show_viewport = False
            state._modifiers.append(modifier)
    keys = getattr(obj.data, "shape_keys", None) if obj.data is not None else None
    for block in keys.key_blocks if keys is not None else ():
        if not block.mute:
            block.mute = True
            state._blocks.append(block)


def _put_back(scene, state, restore_frame):
    """Undo what one stepping block did, in reverse order. A removed object only counts as gone."""
    for block in reversed(state._blocks):
        try:
            block.mute = False
        except ReferenceError:   # its mesh was removed during the block
            state.gone += 1
    for modifier in reversed(state._modifiers):
        try:
            modifier.show_viewport = True
        except ReferenceError:
            state.gone += 1
    for obj in reversed(state.hidden):
        try:
            obj.hide_viewport = False
        except ReferenceError:   # removed during the block (by the bake itself): nothing to show again
            state.gone += 1
    for obj, layer in state._selected:
        try:
            obj.select_set(True, view_layer=layer)
        except ReferenceError:
            state.gone += 1
    for layer, obj in state._active:
        try:
            if layer.objects.active != obj:
                layer.objects.active = obj
        except ReferenceError:   # the active object was removed during the block: it stays unset
            state.gone += 1
    if restore_frame:
        frame, subframe = state.frame
        try:
            scene.frame_set(frame, subframe=subframe)
        except ReferenceError:   # a scene of its own (a ragdoll lab) that the bake already removed
            state.gone += 1


@contextmanager
def stepping(scene, rigs, *, keep=(), bare=(), types=GEOMETRY_TYPES, restore_frame=True):
    """While frames are stepped, only the rigs and what they need are evaluated. See the module docstring."""
    rigs, keep, bare = list(rigs), list(keep), list(bare)
    wanted = needs(rigs + keep + bare, scene)
    state = Stepping((scene.frame_current, scene.frame_subframe))
    layers = list(scene.view_layers)
    state._active = [(layer, layer.objects.active) for layer in layers]
    try:
        for obj in bare:
            _bare(obj, state)
        for obj in scene.objects:
            if obj.hide_viewport or not _hideable(obj, types):
                continue
            if obj in wanted or obj.mode != "OBJECT":
                state.kept.append(obj)
            elif not obj.is_editable:
                state.locked.append(obj)
            else:
                state._selected.extend((obj, layer) for layer in layers if obj.select_get(view_layer=layer))
                obj.hide_viewport = True
                state.hidden.append(obj)
        yield state
    finally:
        _put_back(scene, state, restore_frame)


# ---------------------------------------------------------------- frame loops as generators
def set_frame(scene, frame):
    """Go to a whole or fractional frame (the fraction becomes the subframe, always 0 <= subframe < 1)."""
    whole = math.floor(frame)
    scene.frame_set(int(whole), subframe=float(frame - whole))


def _label(frame):
    return "%d" % frame if float(frame).is_integer() else "%.2f" % frame


def sample(scene, frames, read, *, text="frame"):
    """Step `frames` one by one and read the rig on each. A generator for jobs: `yield from` it."""
    from setup_wizard.kyoushvi.jobs import Progress
    frames = list(frames)
    total = len(frames)
    samples = []
    for done, frame in enumerate(frames, 1):
        set_frame(scene, frame)
        samples.append(read(frame))
        yield Progress(done, total, "%s %s" % (text, _label(frame)) if text else "")
    return samples
