# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""PMX textures in an Endfield setup: every PMX part keeps its own textures (Kyoushvi's report, 1 Dec 2026).

小刻_运动服.pmx (Endfield textures, codename 'sweetpie') came out of setup with a broken face: the face (面), eyes
(目白, Pupil) and skin all showed the outfit's T_actor_sweetpie_cloth_01_D/N/P. PMX parts that are not a known
face/hair/eye name get the Endfield Body template, whose image nodes are labelled 'cloth_01_D/_N/_P', and the
Endfield texture import assigns files by those labels. The Endfield material replacer also copies the templates as
'Avatar_PMX_<part>.001' without the PMX tags, so the Genshin path's apply_pmx_textures never saw them.

mmd_model_adapter.apply_pmx_textures_endfield now gives each PMX material of the model the diffuse its PMX file
names and the other labelled maps from files with that diffuse's name; a missing map is left empty and the normal
map switched off. Synthetic (no game assets): small PNGs in a temp folder, materials shaped like the template.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/pmx_endfield_textures_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % detail if detail else ""))
    if not ok:
        failures.append(label)


folder = tempfile.mkdtemp(prefix="ky_pmx_tex_")
files = {}
for stem in ("T_actor_x_face_01_D", "T_actor_x_face_01_N", "T_actor_x_iris_01_D",
             "T_actor_x_cloth_01_D", "T_actor_x_cloth_01_N", "T_actor_x_cloth_01_P"):
    image = bpy.data.images.new(stem + ".png", 4, 4)
    image.filepath_raw = os.path.join(folder, stem + ".png")
    image.file_format = "PNG"
    image.save()
    files[stem.lower()] = image.filepath_raw
    files[stem.lower() + ".png"] = image.filepath_raw
cloth = {s: bpy.data.images[f"T_actor_x_cloth_01_{s}.png"] for s in ("D", "N", "P")}

group = bpy.data.node_groups.new("PBRToonBase", "ShaderNodeTree")
group.interface.new_socket("Use NormalTex?", in_out="INPUT", socket_type="NodeSocketBool")

model_id = "model-1"
scene = bpy.context.scene
scene["setup_wizard_pmx_model_id"] = model_id
scene["setup_wizard_pmx_materials"] = json.dumps({
    "Part面": {"kind": "Body", "image": "T_actor_x_face_01_D.png", "original": "面", "additive": False},
    "Pupil": {"kind": "Pupil", "image": "T_actor_x_iris_01_D.png", "original": "目", "additive": False},
    "Part目影": {"kind": "Body", "image": "", "original": "目影", "additive": False, "colour": [0, 0, 0, 0.2]},
    "Part外套": {"kind": "Body", "image": "T_actor_x_cloth_01_D.png", "original": "外套", "additive": False},
}, ensure_ascii=False)


def template_copy(name):
    """A material like the Endfield replacer's copy of the Body template, after the label-based texture import."""
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    for suffix in ("D", "N", "P", "E"):
        node = nodes.new("ShaderNodeTexImage")
        node.label = "cloth_01_" + suffix
        node.image = cloth.get(suffix)
    node = nodes.new("ShaderNodeGroup")
    node.node_tree = group
    node.inputs["Use NormalTex?"].default_value = True
    return mat


def mesh(name, mat, model):
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if model:
        obj["_setup_wizard_model_id"] = model
    return obj


face = template_copy("Avatar_PMX_Part面.001")
pupil = template_copy("Avatar_PMX_Pupil.001")
shadow = template_copy("Avatar_PMX_Part目影.001")
outfit = template_copy("Avatar_PMX_Part外套.001")
other = template_copy("Avatar_PMX_Part面.002")      # same name, but on another character's mesh
for name, mat in (("面", face), ("Pupil", pupil), ("目影", shadow), ("外套", outfit)):
    mesh(name, mat, model_id)
mesh("other", other, "model-2")


def maps(mat):
    return {n.label[-1]: (n.image.name if n.image else None) for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"}


def normal_on(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "GROUP").inputs["Use NormalTex?"].default_value


try:
    from setup_wizard.utils.mmd_model_adapter import apply_pmx_textures_endfield
except ImportError as error:
    check("mmd_model_adapter has apply_pmx_textures_endfield", False, str(error))
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1)

apply_pmx_textures_endfield(bpy.context, files)

m = maps(face)
check("the face (面, Body template) gets its own diffuse, not the outfit's", m["D"] == "T_actor_x_face_01_D.png", m)
check("... and the normal map next to that diffuse", m["N"] == "T_actor_x_face_01_N.png", m)
check("... and no borrowed outfit param map (no face _P file)", m["P"] is None, m)
check("... normal map stays on", normal_on(face))
m = maps(pupil)
check("the pupil gets its iris diffuse and no outfit maps",
      m["D"] == "T_actor_x_iris_01_D.png" and m["N"] is None and m["P"] is None, m)
check("... with the normal map switched off", not normal_on(pupil))
m = maps(shadow)
check("a part without a texture in the PMX gets no outfit texture",
      m["D"] != "T_actor_x_cloth_01_D.png" and m["N"] is None and m["P"] is None, m)
image = next(n.image for n in shadow.node_tree.nodes if n.type == "TEX_IMAGE" and n.label.endswith("_D"))
pixel = list(image.pixels[:4]) if image else []
check("... but its MMD colour and alpha (black at 0.2: a see-through eye shadow, not solid black)",
      len(pixel) == 4 and max(pixel[:3]) < 0.01 and abs(pixel[3] - 0.2) < 0.01, pixel)
m = maps(outfit)
check("the outfit keeps its cloth_01 D/N/P", m == {"D": "T_actor_x_cloth_01_D.png", "N": "T_actor_x_cloth_01_N.png",
                                                   "P": "T_actor_x_cloth_01_P.png", "E": None}, m)
m = maps(other)
check("another character's material with the same part name is untouched", m["D"] == "T_actor_x_cloth_01_D.png", m)

source = (ROOT / "setup_wizard" / "texture_import_setup" / "game_texture_importers.py").read_text(encoding="utf-8")
facade = source[source.index("class ArknightsEndfieldTextureImporterFacade"):]
facade = facade[:facade.index("\nclass ", 10)]
check("the Endfield texture import calls it after assigning by labels",
      "apply_pmx_textures_endfield(self.context, texture_file_map)" in facade)

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
