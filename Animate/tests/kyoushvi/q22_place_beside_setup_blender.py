# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-22 wiring: Set Up Character places a new character beside the ones it would stand inside.

Spec: docs/kyoushvi/specs/Q-22.md (L-shot handoff, UI wiring 1). Finding: PRODUCT-V1 (two characters set up in one
scene stand inside each other, so one hides the other in every shot).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/q22_place_beside_setup_blender.py

Synthetic finished setups (s1_10_scene.make_result with a body that has depth) are added to a fresh scene through
isolation_service._poll_job, as a real setup ends: Alpha first, then Bravo at the same spot (it must end up to
Alpha's right, the first character untouched), then Charlie after both were moved 5 m away by hand (nothing to
move).
"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import RESULTS, activity_texts, check, enable, make_result, run_setup  # noqa: E402

GAP = 0.3       # metres between the characters (the Q-22 handoff: "width + 0.3 m"), written here, not read
DEPTH = 0.3     # metres along Y of each synthetic body, so two of them at one spot overlap in X and Y


def box(rigs):
    """(min x, max x, min y, max y) of the rigs' meshes in world space."""
    from mathutils import Vector
    from setup_wizard.kyoushvi import performance_mode as pm
    bpy.context.view_layer.update()
    points = [mesh.matrix_world @ Vector(corner) for mesh in pm.character_meshes(bpy.context.scene, rigs)
              for corner in mesh.bound_box]
    return (min(p.x for p in points), max(p.x for p in points), min(p.y for p in points), max(p.y for p in points))


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


def matrices(rig):
    objects = [rig] + list(rig.users_collection[0].all_objects)
    return {obj.name: tuple(round(v, 6) for row in obj.matrix_world for v in row) for obj in objects}


def light_x(rig):
    return next(obj for obj in rig.users_collection[0].all_objects if obj.type == "EMPTY").matrix_world.translation.x


def report_status():
    from setup_wizard.kyoushvi import setup_report_ui
    report = setup_report_ui.load_report(bpy.context.scene)
    return report and report["status"], report and [(f["category"], f["name"]) for f in report["findings"]]


def main():
    enable()
    paths = {name: make_result(name, "WUTHERING_WAVES", depth=DEPTH) for name in ("Alpha", "Bravo", "Charlie")}
    bpy.ops.wm.read_homefile(use_empty=True)
    enable()

    alpha = run_setup("Alpha", "WUTHERING_WAVES", paths["Alpha"])
    check("Q-22 hook: the first character arrives where the setup left it",
          alpha is not None and abs(alpha.location.x) < 1e-6, alpha and tuple(alpha.location))
    check("Q-22 hook: a first character gets no placing line",
          not any("placed beside" in text for text in activity_texts()), activity_texts()[-2:])
    alpha_before = matrices(alpha)
    alpha_box = box([alpha])

    # ---- 2. a second character set up at the same spot
    bravo_light = light_x(alpha)   # Bravo's light empty arrives where Alpha's did
    bravo = run_setup("Bravo", "WUTHERING_WAVES", paths["Bravo"])
    check("Q-22 hook: the second character arrives", bravo is not None)
    bravo_box = box([bravo])
    check("Q-22 hook: the second character no longer stands inside the first",
          not overlap(alpha_box, bravo_box), (alpha_box, bravo_box))
    gap = bravo_box[0] - alpha_box[1]
    check("Q-22 hook: it stands to the first one's right, %.1f m apart" % GAP, abs(gap - GAP) < 1e-4, gap)
    check("Q-22 hook: its light direction empty moved with it",
          abs((light_x(bravo) - bravo_light) - bravo.location.x) < 1e-5, (light_x(bravo), bravo.location.x))
    check("Q-22 hook: the first character did not move", matrices(alpha) == alpha_before)
    lines = [text for text in activity_texts() if "placed beside" in text]
    check("Q-22 hook: Activity says where the new character went",
          len(lines) == 1 and "Bravo placed beside the other character" in lines[0], lines)
    status, findings = report_status()
    check("Q-22 hook: placing adds nothing to the Setup Report", status == "SUCCESS", findings)

    # ---- 3. a third character where nobody stands (both others moved 5 m to the right by hand)
    for obj in set(alpha.users_collection[0].all_objects) | set(bravo.users_collection[0].all_objects):
        if obj.parent is None:
            obj.location.x += 5.0
    before = len([text for text in activity_texts() if "placed beside" in text])
    charlie = run_setup("Charlie", "WUTHERING_WAVES", paths["Charlie"])
    check("Q-22 hook: a character with room where it arrives stays there",
          charlie is not None and abs(charlie.location.x) < 1e-6, charlie and tuple(charlie.location))
    check("Q-22 hook: and gets no placing line",
          len([text for text in activity_texts() if "placed beside" in text]) == before, activity_texts()[-2:])

    failed = [name for name, ok in RESULTS if not ok]
    print("Q-22 place beside hook: %d checks, %d failed" % (len(RESULTS), len(failed)), flush=True)
    sys.exit(1 if failed else 0)


try:
    main()
except SystemExit:
    raise
except Exception:  # noqa: BLE001 - any crash is a failed test with its traceback
    import traceback
    traceback.print_exc()
    sys.exit(1)
