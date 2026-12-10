# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-27: the VMD reader (setup_wizard/kyoushvi/vmd_format.py) without Blender.

Spec: docs/kyoushvi/specs/Q-27.md. A VMD file is built here byte by byte (bones, morphs, camera, light, self
shadow, IK properties) and read back; the Bezier curves, the slerp between bone keys, a camera cut and the IK state
are checked against values worked out here. When MMD Tools is installed (the upstream utility's reader) and
Kyoushvi's dance is on disk, both readers must give the same keys for it; both are skipped cleanly otherwise.

    python -m unittest tests/kyoushvi/q27_vmd_format_test.py
"""
import importlib.util
import math
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("vmd_format", ROOT / "setup_wizard" / "kyoushvi" / "vmd_format.py")
vmd_format = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vmd_format)

POSE_PACK = Path("E:/Keshii/Ngedit/3D Asset/ETC/MMD/Pose Pack")
DANCE = POSE_PACK / "NO BATIDÃO_by_花何百_d111df8934d042ce44ab9b267f23694c" / "NO BATIDÃO" / "Motion.vmd"
DANCE_CAMERA = DANCE.with_name("Camera.vmd")
MMD_TOOLS_VMD = Path(os.environ.get("APPDATA", "")) / "Blender Foundation" / "Blender" / "5.2" / "extensions" / \
    "blender_org" / "mmd_tools" / "core" / "vmd" / "__init__.py"


def _name(text, size):
    raw = text.encode("cp932")
    return raw + b"\x00" * (size - len(raw))


def _bone_key(name, frame, location, rotation, curves=None):
    """111 bytes: a bone key with per-curve (x1, y1, x2, y2) control points written in row 0 of the 64 bytes."""
    curves = curves or [vmd_format.LINEAR] * 4
    row = [0] * 16
    for c, (x1, y1, x2, y2) in enumerate(curves):
        row[c], row[4 + c], row[8 + c], row[12 + c] = x1, y1, x2, y2
    interp = (row * 4)[:64]
    return _name(name, 15) + struct.pack("<I3f4f64b", frame, *location, *rotation, *interp)


def _camera_key(frame, distance, location, rotation, fov, curves=None, ortho=False):
    curves = curves or [vmd_format.LINEAR] * 6
    interp = []
    for x1, y1, x2, y2 in curves:
        interp += [x1, x2, y1, y2]   # the file keeps x1 x2 y1 y2 per camera curve
    return struct.pack("<If3f3f24bIB", frame, distance, *location, *rotation, *interp, fov, 1 if ortho else 0)


def build_vmd(bones=(), morphs=(), cameras=(), properties=(), model="テスト"):
    data = b"Vocaloid Motion Data 0002\x00\x00\x00\x00\x00" + _name(model, 20)
    data += struct.pack("<I", len(bones)) + b"".join(bones)
    data += struct.pack("<I", len(morphs)) + b"".join(_name(n, 15) + struct.pack("<If", f, w) for n, f, w in morphs)
    data += struct.pack("<I", len(cameras)) + b"".join(cameras)
    data += struct.pack("<I", 1) + struct.pack("<I3f3f", 0, 0.6, 0.6, 0.6, -0.5, -1.0, 0.5)   # one light key
    data += struct.pack("<I", 0)                                                           # no self shadow
    data += struct.pack("<I", len(properties))
    for frame, states in properties:
        data += struct.pack("<IBI", frame, 1, len(states))
        for ik_name, on in states:
            data += _name(ik_name, 20) + struct.pack("<B", 1 if on else 0)
    return data


class Reader(unittest.TestCase):
    def test_header_and_sections(self):
        half = (0.0, 0.0, math.sin(math.radians(45)), math.cos(math.radians(45)))
        data = build_vmd(
            bones=[_bone_key("センター", 0, (0, 0, 0), (0, 0, 0, 1)), _bone_key("センター", 30, (1, 2, 3), half),
                   _bone_key("左足IK", 0, (0.5, 0, 0), (0, 0, 0, 0))],
            morphs=[("まばたき", 0, 0.0), ("まばたき", 10, 1.0), ("あ", 5, 0.4)],
            cameras=[_camera_key(0, -45.0, (0, 10, 0), (0.1, 0.2, 0.3), 30),
                     _camera_key(10, -30.0, (0, 12, 0), (0.2, 0.4, 0.6), 40)],
            properties=[(0, [("左足ＩＫ", True), ("右足ＩＫ", True)]), (20, [("左足ＩＫ", False)])])
        motion = vmd_format.parse(data)
        self.assertEqual(motion.model_name, "テスト")
        self.assertEqual(motion.version, 2)
        self.assertEqual([k.frame for k in motion.bones["センター"]], [0, 30])
        self.assertEqual(motion.bones["左足IK"][0].rotation, (0.0, 0.0, 0.0, 1.0), "an all-zero turn reads as none")
        self.assertEqual([k.frame for k in motion.morphs["まばたき"]], [0, 10])
        self.assertEqual(len(motion.camera), 2)
        self.assertEqual(motion.camera[1].fov, 40)
        self.assertTrue(motion.camera[0].perspective)
        self.assertEqual(motion.properties[1].ik, {"左足ＩＫ": False})
        self.assertEqual(motion.last_frame(), 30)
        self.assertFalse(motion.is_camera())
        self.assertTrue(vmd_format.ik_enabled(motion.properties, "右足ＩＫ", 25))
        self.assertFalse(vmd_format.ik_enabled(motion.properties, "左足ＩＫ", 25))
        self.assertTrue(vmd_format.ik_enabled(motion.properties, "左足ＩＫ", 19.5))
        self.assertEqual(vmd_format.ik_switch_frames(motion.properties, "左足ＩＫ"), [(0, True), (20, False)])

    def test_curves_and_blends(self):
        self.assertAlmostEqual(vmd_format.bezier_progress(vmd_format.LINEAR, 0.3), 0.3, places=12)
        # An ease-in curve (x1, y1) = (127, 0), (x2, y2) = (127, 127): y(s) = s^3 * ... below the line at the start
        slow = (127, 0, 127, 127)
        early = vmd_format.bezier_progress(slow, 0.25)
        self.assertLess(early, 0.25)
        # Check against the curve itself: x(s) = 3(1-s)^2 s + 3(1-s) s^2 + s^3, y(s) = 3(1-s) s^2 + s^3
        s = 0.37
        x = 3 * (1 - s) ** 2 * s + 3 * (1 - s) * s * s + s ** 3
        y = 3 * (1 - s) * s * s + s ** 3
        self.assertAlmostEqual(vmd_format.bezier_progress(slow, x), y, places=9)
        half = (0.0, 0.0, math.sin(math.radians(45)), math.cos(math.radians(45)))
        keys = [vmd_format.BoneKey(0, (0, 0, 0), (0, 0, 0, 1), [vmd_format.LINEAR] * 4),
                vmd_format.BoneKey(30, (3, 0, 0), half, [vmd_format.LINEAR] * 4)]
        location, rotation = vmd_format.bone_at(keys, 15)
        self.assertAlmostEqual(location[0], 1.5, places=9)
        self.assertAlmostEqual(math.degrees(2 * math.acos(rotation[3])), 45.0, places=6, msg="slerp halfway")
        self.assertEqual(vmd_format.bone_at(keys, 40)[0], (3, 0, 0), "after the last key it holds")
        self.assertAlmostEqual(vmd_format.morph_at([vmd_format.MorphKey(0, 0.0), vmd_format.MorphKey(10, 1.0)], 2.5),
                               0.25, places=9)

    def test_camera_cut(self):
        keys = [vmd_format.CameraKey(0, -45.0, (0, 10, 0), (0, 0, 0), [vmd_format.LINEAR] * 6, 30, True),
                vmd_format.CameraKey(10, -45.0, (0, 10, 0), (0, 0, 0), [vmd_format.LINEAR] * 6, 30, True),
                vmd_format.CameraKey(11, -20.0, (5, 10, 0), (0, 1, 0), [vmd_format.LINEAR] * 6, 50, True),
                vmd_format.CameraKey(21, -20.0, (5, 10, 0), (0, 1, 0), [vmd_format.LINEAR] * 6, 70, True)]
        self.assertEqual(vmd_format.camera_at(keys, 10.5)[0], -45.0, "keys one frame apart are a cut: no blend")
        self.assertEqual(vmd_format.camera_at(keys, 11)[0], -20.0)
        self.assertAlmostEqual(vmd_format.camera_at(keys, 16)[3], 60.0, places=9, msg="view angle blends")

    def test_short_files(self):
        with self.assertRaises(vmd_format.VMDError):
            vmd_format.parse(b"not a motion at all, sorry, not at all, no" * 2)
        data = build_vmd(bones=[_bone_key("頭", 0, (0, 0, 0), (0, 0, 0, 1))])
        with self.assertRaises(vmd_format.VMDError):
            vmd_format.parse(data[:50 + 4 + 60])   # cut inside the bone keys
        # A file that ends after the morphs (an old tool) still reads
        head = b"Vocaloid Motion Data 0002\x00\x00\x00\x00\x00" + _name("x", 20)
        old = head + struct.pack("<I", 1) + _bone_key("頭", 0, (0, 0, 0), (0, 0, 0, 1)) + struct.pack("<I", 0)
        motion = vmd_format.parse(old)
        self.assertEqual(list(motion.bones), ["頭"])
        self.assertEqual(motion.camera, [])

    def test_file_on_disk(self):
        data = build_vmd(cameras=[_camera_key(0, -45.0, (0, 10, 0), (0, 0, 0), 30)])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Camera.vmd")
            with open(path, "wb") as handle:
                handle.write(data)
            self.assertTrue(vmd_format.read(path).is_camera())


@unittest.skipUnless(DANCE.is_file() and MMD_TOOLS_VMD.is_file(),
                     "Kyoushvi's NO BATIDÃO files or MMD Tools are not on this machine")
class SameAsMMDTools(unittest.TestCase):
    """The upstream utility's reader (MMD Tools core.vmd, plain Python) and Animate's give the same keys."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("mmd_tools_vmd", MMD_TOOLS_VMD)
        cls.mmd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mmd)

    def _theirs(self, path):
        motion = self.mmd.File()
        motion.load(filepath=str(path))
        return motion

    def test_dance(self):
        ours, theirs = vmd_format.read(str(DANCE)), self._theirs(DANCE)
        self.assertEqual(sorted(ours.bones), sorted(theirs.boneAnimation))
        compared = 0
        for name, keys in theirs.boneAnimation.items():
            by_frame = {}
            for key in keys:
                by_frame[key.frame_number] = key
            mine = {key.frame: key for key in ours.bones[name]}
            self.assertEqual(sorted(mine), sorted(by_frame), name)
            for frame, key in by_frame.items():
                self.assertEqual(tuple(mine[frame].location), tuple(key.location))
                self.assertEqual(tuple(mine[frame].rotation), tuple(key.rotation))
                interp = key.interp
                for c in range(4):
                    expected = tuple(min(127, max(0, v)) for v in (interp[c], interp[4 + c], interp[8 + c],
                                                                   interp[12 + c]))
                    self.assertEqual(mine[frame].curves[c], expected)
                compared += 1
        self.assertGreater(compared, 1000)
        self.assertEqual(sorted(ours.morphs), sorted(theirs.shapeKeyAnimation))
        for name, keys in theirs.shapeKeyAnimation.items():
            self.assertEqual({k.frame_number: k.weight for k in keys}, {k.frame: k.weight for k in ours.morphs[name]})
        self.assertEqual(len(ours.properties), len(theirs.propertyAnimation))
        for mine, key in zip(ours.properties, sorted(theirs.propertyAnimation, key=lambda k: k.frame_number)):
            self.assertEqual(mine.ik, {name: bool(on) for name, on in key.ik_states})

    def test_camera(self):
        ours, theirs = vmd_format.read(str(DANCE_CAMERA)), self._theirs(DANCE_CAMERA)
        self.assertTrue(ours.is_camera())
        keys = sorted(theirs.cameraAnimation, key=lambda k: k.frame_number)
        self.assertEqual(len(ours.camera), len(keys))
        for mine, key in zip(ours.camera, keys):
            self.assertEqual((mine.frame, mine.distance, tuple(mine.location), tuple(mine.rotation), mine.fov,
                              mine.perspective),
                             (key.frame_number, key.distance, tuple(key.location), tuple(key.rotation), key.angle,
                              key.persp))
            for c in range(6):
                i = 4 * c   # MMD Tools reads x1 = b[i], y1 = b[i + 2], x2 = b[i + 1], y2 = b[i + 3]
                self.assertEqual(mine.curves[c], tuple(min(127, max(0, v)) for v in (
                    key.interp[i], key.interp[i + 2], key.interp[i + 1], key.interp[i + 3])))


if __name__ == "__main__":
    sys.exit(unittest.main())
