# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Pose & Motion Library files: plain JSON in the user's folder. No Blender imports here.

An item holds, per control, the turn of its bone away from the rest pose in rig space
(a quaternion w, x, y, z), the bone's rest direction, and the hip offset as a share of
the hip height. A pose has one frame, a motion has one per frame. Spec: docs/kyoushvi/specs/F2.6.md.
Since R5 (Copy Motion, docs/kyoushvi/specs/R5-copy-motion.md) an item may also hold, all optional:
- "face": {"names": every shape key name of the character, "values": {name: [value per frame]}} (only keys
  that move or are not 0);
- "move": {"object": [[dx, dy, dz, w, x, y, z] per frame] or None, "root": [...] or None}: the rig object's
  movement from its first frame (in its own facing, as a share of the hip height) and the root bone's;
- "secondary": {"spring": {part: settings}, "chest": strength or None}: what to bake again on the character.
Since Q-05 (docs/kyoushvi/specs/Q-05.md), also optional:
- "contacts": {"schema": 1, "feet": {".L": {"heel": [weight per frame], "ball": [...]}, ".R": ...},
  "hands": {".L": {"weight": [...], "offset": [[x, y, z] per frame]}, ...}}: how firmly each heel and ball is
  planted and each palm rests on its hip (0..1), and where the palm sits from the hip joint, in the rig's axes as
  the hips turn (across in half hip widths, up and front to back in hip heights). Items without it still load;
  the feet are then read off the target's own result.
"""
import json
import math
import os
import re
import shutil

VERSION = 1
KINDS = ("pose", "motion")


class LibraryError(Exception):
    """A library item could not be read or written; the message is safe to show to the user."""


def slug(name):
    """File-safe form of an item name ('' when nothing usable is left)."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 _\-]", "", name or "")).strip()[:60]


def kind_dir(root, kind):
    return os.path.join(root, "library", kind + "s")


def item_path(root, kind, name):
    if kind not in KINDS:
        raise LibraryError("Unknown library item type: %s" % kind)
    safe = slug(name)
    if not safe:
        raise LibraryError("Give the item a name (letters, numbers, spaces, - or _)")
    return os.path.join(kind_dir(root, kind), safe + ".json")


def thumbnail_path(path):
    return os.path.splitext(path)[0] + ".png"


def new_item(kind, name, category, fps, rest, frames, root, source=""):
    return {"version": VERSION, "kind": kind, "name": slug(name), "category": (category or "").strip() or "General",
            "source": source, "fps": fps, "rest": rest, "root": root, "frames": frames}


def save_item(root, item):
    """Write an item, keeping the file it replaces as .bak. Returns the path."""
    path = item_path(root, item["kind"], item["name"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(item, handle, separators=(",", ":"))
    return path


def load_item(path):
    try:
        with open(path, encoding="utf-8") as handle:
            item = json.load(handle)
    except (OSError, ValueError) as error:
        raise LibraryError("Could not read %s: %s" % (os.path.basename(path), error))
    if not isinstance(item, dict) or item.get("kind") not in KINDS or not item.get("frames"):
        raise LibraryError("%s is not an Animate library item" % os.path.basename(path))
    if item.get("version", 0) > VERSION:
        raise LibraryError("%s was saved by a newer Animate" % os.path.basename(path))
    return item


def delete_item(path):
    """Take an item out of the library. The file stays next to it as .bak."""
    if not os.path.exists(path):
        raise LibraryError("That item is no longer in the library")
    os.replace(path, path + ".bak")
    thumbnail = thumbnail_path(path)
    if os.path.exists(thumbnail):
        os.remove(thumbnail)


def list_items(root):
    """Every readable item, sorted by category then name. Unreadable files are returned in `problems`."""
    entries, problems = [], []
    for kind in KINDS:
        folder = kind_dir(root, kind)
        if not os.path.isdir(folder):
            continue
        for filename in sorted(os.listdir(folder)):
            if not filename.endswith(".json"):
                continue
            path = os.path.join(folder, filename)
            try:
                item = load_item(path)
            except LibraryError as error:
                problems.append(str(error))
                continue
            thumbnail = thumbnail_path(path)
            entries.append({"id": "%s/%s" % (kind, filename[:-5]), "kind": kind,
                            "name": item.get("name") or filename[:-5],
                            "category": item.get("category") or "General", "path": path,
                            "thumbnail": thumbnail if os.path.exists(thumbnail) else None,
                            "frames": len(item["frames"]), "fps": item.get("fps", 24)})
    entries.sort(key=lambda entry: (entry["category"].lower(), entry["name"].lower(), entry["kind"]))
    return entries, problems


def matches(entry, search):
    words = (search or "").lower().split()
    text = ("%s %s %s" % (entry["name"], entry["category"], entry["kind"])).lower()
    return all(word in text for word in words)


# ---------------------------------------------------------------- left/right mirror
def mirror_name(name):
    for one, other in ((".L", ".R"), (".R", ".L")):
        if name.endswith(one):
            return name[:-2] + other
    return name


def mirror_quat(quat):
    w, x, y, z = quat
    return [w, x, -y, -z]


def mirror_vec(vector):
    x, y, z = vector
    return [-x, y, z]


def mirror_item(item):
    """The same pose or motion with left and right swapped (mirrored across the character's middle)."""
    flipped = dict(item)
    flipped["rest"] = {mirror_name(name): mirror_vec(direction) for name, direction in item["rest"].items()}
    flipped["frames"] = [{mirror_name(name): mirror_quat(quat) for name, quat in frame.items()}
                         for frame in item["frames"]]
    flipped["root"] = [mirror_vec(offset) for offset in item["root"]]
    face = item.get("face")
    if face:
        flipped["face"] = {
            "names": [mirror_face_name(name) for name in face.get("names", [])],
            "values": {mirror_face_name(name): values for name, values in face.get("values", {}).items()},
        }
        if face.get("look"):
            flipped["face"]["look"] = [mirror_face_name(name) for name in face["look"]]
    if item.get("gaze"):   # (sideways, up) in the rig's axes: sideways flips
        flipped["gaze"] = [[-sideways, up] for sideways, up in item["gaze"]]
    move = item.get("move")
    if move:
        flipped["move"] = {part: [mirror_vec(row[:3]) + mirror_quat(row[3:]) for row in rows] if rows else rows
                           for part, rows in move.items()}
    contacts = item.get("contacts")
    if contacts:
        flipped["contacts"] = mirror_contacts(contacts)
    return flipped


def mirror_contacts(contacts):
    """The "contacts" of an item with left and right swapped: a palm's offset and surface direction are mirrored."""
    other = {".L": ".R", ".R": ".L"}
    feet = {other.get(side, side): parts for side, parts in (contacts.get("feet") or {}).items()}
    hands = {}
    for side, entry in (contacts.get("hands") or {}).items():
        mirrored = {"weight": entry["weight"], "offset": [mirror_vec(o) for o in entry["offset"]]}
        if entry.get("surface"):
            mirrored["surface"] = [[row[0], row[1], row[2], -row[3], row[4], row[5]] for row in entry["surface"]]
        hands[other.get(side, side)] = mirrored
    return dict(contacts, feet=feet, hands=hands)


_FACE_SIDES = ((".L", ".R"), ("_L", "_R"), ("_l", "_r"), ("Left", "Right"), ("左", "右"))


def mirror_face_name(name):
    """A shape key's name for the other side ("M_Smile_L" -> "M_Smile_R", "eyeBlinkLeft" -> "eyeBlinkRight")."""
    for one, other in _FACE_SIDES:
        for this, that in ((one, other), (other, one)):
            if name.endswith(this):
                return name[:-len(this)] + that
    return name


# ---------------------------------------------------------------- timing
def resample(count, fps_from, fps_to):
    """Source frame positions (fractions allowed) that play `count` frames at another frame rate."""
    if count <= 1:
        return [0.0]
    steps = max(1, int(round((count - 1) * fps_to / fps_from)))
    return [index * (count - 1) / steps for index in range(steps + 1)]


def blend_weight(index, count, ease):
    """How much of the motion shows on frame `index`: eases 0 -> 1 over `ease` frames at both ends."""
    if count <= 2 or ease <= 0:
        return 1.0
    ease = min(ease, (count - 1) // 2)
    if ease <= 0:
        return 1.0
    distance = min(index, count - 1 - index)
    if distance >= ease:
        return 1.0
    step = distance / ease
    return step * step * (3.0 - 2.0 * step)


def slerp(first, second, factor):
    """Shortest-way blend of two quaternions given as [w, x, y, z]."""
    dot = sum(a * b for a, b in zip(first, second))
    if dot < 0.0:
        second, dot = [-value for value in second], -dot
    if dot > 0.9995:
        mixed = [a + (b - a) * factor for a, b in zip(first, second)]
    else:
        angle = math.acos(dot)
        one, two = math.sin((1.0 - factor) * angle) / math.sin(angle), math.sin(factor * angle) / math.sin(angle)
        mixed = [a * one + b * two for a, b in zip(first, second)]
    length = math.sqrt(sum(value * value for value in mixed)) or 1.0
    return [value / length for value in mixed]


def frame_at(item, position):
    """Pose and hip offset at a fractional frame position of an item."""
    frames, root = item["frames"], item["root"]
    low = max(0, min(int(math.floor(position)), len(frames) - 1))
    high = min(low + 1, len(frames) - 1)
    factor = position - low
    if high == low or factor < 1e-6:
        return frames[low], root[low]
    pose = {name: slerp(quat, frames[high][name], factor) for name, quat in frames[low].items() if name in frames[high]}
    offset = [a + (b - a) * factor for a, b in zip(root[low], root[high])]
    return pose, offset


def transform_at(rows, position):
    """[dx, dy, dz, w, x, y, z] at a fractional frame position of a "move" list (straight line, shortest turn)."""
    low = max(0, min(int(math.floor(position)), len(rows) - 1))
    high = min(low + 1, len(rows) - 1)
    factor = position - low
    if high == low or factor < 1e-6:
        return list(rows[low])
    first, second = rows[low], rows[high]
    return [a + (b - a) * factor for a, b in zip(first[:3], second[:3])] + slerp(first[3:], second[3:], factor)
