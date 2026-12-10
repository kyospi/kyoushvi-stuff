# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Setup Report: turn a finished setup's status and log into an honest result.

Upstream reports "Setup completed successfully." whenever the worker did not crash, even
when textures were missing or a step failed quietly. This module reads what the worker
knew (its status file, with step progress and a data audit) and what only the log shows
(swallowed errors, Blender's own warnings) and decides the final status.

Pure Python on purpose: no `bpy`, so the test harness can load it without Blender.
Rules and categories: docs/kyoushvi/specs/F0.2.md.

Q-21 (docs/kyoushvi/specs/Q-21.md): every finding has a tier by what the user would see (tier_of): "Looks broken"
(a used image is missing or unreadable, a part has no material data or no colour texture: black, pink or another
part's texture), "May look different" (an effect is missing, a stand-in colour or another outfit's texture is in
use, or a step that may change the result did not run) and "Info" (notes). A texture the setup looked for and did not
find becomes a note only on evidence that the character looks the same without it: the finished character already
holds a readable copy of it, or a render compare (tools/kyoushvi/qa/q21_render_compare.py) showed the same render
with and without it (_RENDER_SAME). "No material samples it" alone is no such evidence: the setup only builds the
node of a texture whose file exists (Jinhsi's T_HDMF_EM.png).
"""
import re

SUCCESS = "SUCCESS"
SUCCESS_WITH_WARNINGS = "SUCCESS_WITH_WARNINGS"
FAILED = "FAILED"

ERROR = "error"
WARNING = "warning"
NOTE = "note"
_LEVEL_ORDER = {ERROR: 0, WARNING: 1, NOTE: 2}

CATEGORY_LABELS = {
    "setup_error": "Setup stopped",
    "character_texture": "Character texture missing",
    "shader_texture": "Shader texture missing",
    "setup_texture": "Texture the setup asked for is missing",
    "skipped_step": "Step skipped after an error",
    "blender_data_error": "Blender data error",
    "compositor_import": "Harmless Blender message while copying a compositor",
    "python_traceback": "Python error in the log",
    "invalid_driver": "Invalid drivers in the result",
    "audit_error": "Result check did not run",
    "readiness_error": "Readiness check did not run",
    "log_unreadable": "Setup log not readable",
    "importer_error": "Model importer failed",
    "borrowed_file": "File taken from another folder",
    "material_without_data": "Material without data: shows the shader's sample textures",
    "made_material": "Material data made from texture file names",
    "texture_search": "Texture searched for but not used",
    "importer_material": "Material file not found by the importer",
    "importer_fallback": "Fallback importer used",
    "transient_driver": "Driver warning while building the rig",
    "optional_bone": "Optional bone not present",
    # S1-11: what only shows once the character is in the user's own scene (the second audit), and the
    # textures that exist but cannot be read (ENG-V3).
    "texture_unreadable": "Texture file cannot be read",
    "texture_load_failed": "Texture failed to load",
    "append_error": "Adding the character to your scene failed",
    "no_character": "No character arrived in your scene",
    "unmarked_rig": "Character not marked as set up",
    "outline_missing": "Outline missing",
    "light_missing": "Light direction missing",
    "scene_colour": "Scene colour is not the game's",
    "scene_kept": "Your scene's settings were kept",
    "scene_step": "Step in your scene did not finish",
    "rig_ui": "Rig panel could not be loaded",
    # Q-21 / Q-20
    "no_base_colour": "Part without its colour texture",
    "texture_unused": "Texture not in the rip, and the character looks the same without it",
    "stand_in": "Stand-in colour where the rip has no texture",
    "outfit_texture": "Texture borrowed from another outfit",
    "rip_texture": "Colour texture found elsewhere in the rip",
}

BROKEN = "broken"
DIFFERENT = "different"
INFO = "info"
TIER_LABELS = {BROKEN: "Looks broken", DIFFERENT: "May look different", INFO: "Info"}
# Warnings whose absence the user sees on the character: black, pink or another part's texture.
_BROKEN_CATEGORIES = ("character_texture", "shader_texture", "texture_unreadable", "texture_load_failed",
                      "material_without_data", "no_base_colour", "light_missing", "outline_missing", "no_character",
                      "unmarked_rig", "append_error")
# What a missing texture's name says it adds, for "May look different" ('the eye highlight'). The name's last word
# decides first ('T_DefaultNormalMask_M' is a mask, not a normal map).
_EFFECTS = ((r"(^|_)(m|lightmap|ilm)$", "the shading mask"), (r"(^|_)em\d*$|emissive|glow", "the glow"),
            (r"heightlight|highlight|gaoguang", "the eye highlight"), (r"sdf", "the face shadow shape"),
            (r"normal", "the surface detail (normal map)"), (r"matcap", "the shine (matcap)"),
            (r"ramp", "the shadow colours"), (r"(^|_)(d|diffuse|basecolor)(_\d+)?$", "the colour"))
# RELIABILITY-15: textures a render compare (tools/kyoushvi/qa/q21_render_compare.py, 26 Nov 2026, the default WuWa
# shader) showed the character never uses: put where the setup looked for them, the setup finds them, no material
# samples them and the renders are identical (0 pixels changed). WuWa's second eye highlight: ..04_EG on Changli
# and Carlotta, ..03_EG on Jinhsi. Matched on the name without extension, any case.
_RENDER_SAME = (re.compile(r"^t_eyessecondheightlight\d*_eg$"),)


def tier_of(finding):
    """BROKEN, DIFFERENT or INFO for a finding (errors are BROKEN: the setup did not give a usable result). A
    finding may carry its own "tier" (a missing texture whose slot only adds an effect)."""
    if finding["level"] == NOTE:
        return INFO
    if finding["level"] == ERROR:
        return BROKEN
    if finding.get("tier") in TIER_LABELS:
        return finding["tier"]
    return BROKEN if finding["category"] in _BROKEN_CATEGORIES else DIFFERENT


def effect_of(texture_name):
    """What the user would miss without this texture ('the eye highlight'), or '' when its name does not say."""
    stem = re.sub(r"\.\w+$", "", _basename(str(texture_name))).casefold()
    return next((effect for pattern, effect in _EFFECTS if re.search(pattern, stem)), "")


# What a texture is for, by the last word of its name ('T_HDMF_EM' -> fx): a missing colour texture leaves a part
# black or pink, any other kind only an effect. Words the game shaders use: WuWa _D _N _ID _RGID _HM _HN _LD _FTM
# _HET _FX/_EG/_EM _SDF _Skin, NTE _d _m _id _n.
_ROLE_WORDS = {
    "colour": ("d", "diffuse", "basecolor", "albedo", "color", "colour", "maintex"),
    "normal": ("n", "hn", "normal", "normalmap"),
    "mask": ("m", "id", "rgid", "hm", "ld", "ilm", "ftm", "het", "mask", "lightmap", "typemask"),
    "fx": ("eg", "em", "fx", "emissive", "glow", "heightlight", "highlight", "gaoguang"),
    "sdf": ("sdf",),
    "ramp": ("ramp", "skin", "skinramp"),
    "matcap": ("matcap",),
}
_ROLE_OF_WORD = {word: role for role, words in _ROLE_WORDS.items() for word in words}


def _words(text):
    """'T_EyesSecondHeightLight04_EG' -> ['eg', 'eyessecondheightlight', 't'] (last word first, digits off)."""
    text = re.sub(r"\.\w{2,4}$", "", re.sub(r"\(.*?\)", " ", str(text or ""))).casefold()
    words = [re.sub(r"\d+$", "", word) for word in re.split(r"[^0-9a-z一-鿿]+", text) if word]
    return [word for word in reversed(words) if word]


def texture_role(name):
    """'colour', 'normal', 'mask', 'fx', 'sdf', 'ramp', 'matcap' or '' (the name does not say)."""
    words = _words(_basename(str(name)))
    if words and words[0] in _ROLE_OF_WORD:
        return _ROLE_OF_WORD[words[0]]
    for word in words:
        for key, role in (("heightlight", "fx"), ("highlight", "fx"), ("sdf", "sdf"), ("matcap", "matcap"),
                          ("ramp", "ramp"), ("normal", "normal"), ("mask", "mask"), ("diffuse", "colour")):
            if key in word:
                return role
    return ""

_PLACEHOLDER_STEP = "IMPORTANT_PLACEHOLDER"
_FBX_FAILED = re.compile(r"Failed to import FBX file|FBX Import: Cannot import file|Native importer failed")
_FBX_FALLBACK_OK = "Imported with Python FBX fallback"


def _basename(path):
    return re.split(r"[\\/]", path.strip())[-1]


def _image_key(name):
    """Image names compare without Blender's .001 suffix and without case."""
    return re.sub(r"\.\d{3}$", "", name.strip()).casefold()


# (pattern, level, category, name builder, detail builder)
_LINE_RULES = (
    (re.compile(r"\[MAT\] PNG NOT FOUND: (.+)"), WARNING, "character_texture",
     lambda m: _basename(m.group(1)), lambda m: "looked for " + m.group(1).strip()),
    (re.compile(r"\[MAT\] NOT FOUND: (.+)"), NOTE, "importer_material",
     lambda m: m.group(1).strip(), lambda m: ""),
    (re.compile(r"Could not find '([^']+)' in '([^']*)'"), NOTE, "texture_search",
     lambda m: m.group(1), lambda m: "searched in " + m.group(2)),
    (re.compile(r"\[TEXTURE UTILS\] Texture file not found: (.+)"), WARNING, "setup_texture",
     lambda m: _basename(m.group(1)), lambda m: "looked for " + m.group(1).strip()),
    # ENG-V3: the file is there but Blender read it as a 0 x 0 image (zero bytes, damaged, renamed).
    (re.compile(r"\[TEXTURE UTILS\] Texture unreadable: (.+)"), WARNING, "texture_unreadable",
     lambda m: _basename(m.group(1)), lambda m: "Blender could not read " + m.group(1).strip()),
    (re.compile(r"\[TEXTURE UTILS\] Failed to (?:re)?load '(.+?)': (.*)"), WARNING, "texture_load_failed",
     lambda m: _basename(m.group(1)), lambda m: m.group(2).strip()),
    (re.compile(r"\[([^\]]+)\] Notice ([^:]+): (.*)"), WARNING, "skipped_step",
     lambda m: "%s: %s" % (m.group(1), m.group(2).strip()), lambda m: m.group(3).strip()),
    # B-11: copying a compositor from an older shader file loads a temporary scene whose node tree
    # Blender counts with 0 users; deleting that scene logs this. The tree only belongs to the
    # temporary scene, so nothing in the result is affected (traced in docs/kyoushvi/BUGS.md).
    (re.compile(r"ERROR ID user decrement error: (NTCompositing Nodetree)(?:\.\d{3})? \(from"), NOTE,
     "compositor_import", lambda m: m.group(1), lambda m: "user count of a temporary scene's node tree"),
    (re.compile(r"ERROR ID user decrement error: (.+?) \(from"), WARNING, "blender_data_error",
     lambda m: re.sub(r"\.\d{3}$", "", m.group(1).strip()), lambda m: "datablock user count went wrong"),
    (re.compile(r"Invalid driver on \w+ '([^']+)'"), NOTE, "transient_driver",
     lambda m: m.group(1), lambda m: ""),
    (re.compile(r"\b(DEF-[\w.]+) not found in <bpy_struct, Armature"), NOTE, "optional_bone",
     lambda m: m.group(1), lambda m: ""),
    (re.compile(r"Traceback \(most recent call last\)"), WARNING, "python_traceback",
     lambda m: "Python error in the log", lambda m: "open the setup log for the full traceback"),
)


class _Findings:
    """Findings keyed by (category, name); repeats add to the count."""

    def __init__(self):
        self._items = {}

    def add(self, level, category, name, detail="", count=1):
        item = self._items.get((category, name))
        if item is None:
            self._items[(category, name)] = {
                "level": level, "category": category, "name": name, "detail": detail, "count": count}
        else:
            item["count"] += count
            item["detail"] = item["detail"] or detail

    def drop_image(self, category, image_name):
        key = _image_key(image_name)
        for item_key in [k for k in self._items if k[0] == category and _image_key(k[1]) == key]:
            del self._items[item_key]

    def texture_findings(self):
        """The missing-texture warnings found so far (the setup's and the importer's)."""
        return [item for item in self._items.values()
                if item["category"] in ("setup_texture", "character_texture") and item["level"] == WARNING]

    def replace(self, item, level, category, detail):
        """Turn one finding into another (same name and count)."""
        del self._items[(item["category"], item["name"])]
        self.add(level, category, item["name"], detail, count=item["count"])

    def sorted(self):
        return sorted(self._items.values(), key=lambda f: _LEVEL_ORDER[f["level"]])


def _scan_into(findings, log_text):
    fbx_failed = False
    fbx_fallback_ok = False
    for line in log_text.splitlines():
        if _FBX_FALLBACK_OK in line:
            fbx_fallback_ok = True
            continue
        if _FBX_FAILED.search(line):
            fbx_failed = True
            continue
        for pattern, level, category, name, detail in _LINE_RULES:
            match = pattern.search(line)
            if match:
                findings.add(level, category, name(match), detail(match))
                break
    if fbx_failed and fbx_fallback_ok:
        findings.add(NOTE, "importer_fallback", "Blender's FBX importer failed; the Python importer was used")
    elif fbx_failed:
        findings.add(WARNING, "importer_error", "The FBX importer failed")


def scan_log(log_text):
    """Return the findings a worker log contains, one per (category, name)."""
    findings = _Findings()
    _scan_into(findings, log_text or "")
    return findings.sorted()


# What upstream prints in the user's own Blender while it adds the character (append_result and its scene sync,
# isolation_service.py): each "... notice: <error>" is a step that stopped. Only read from the main process's output:
# the worker logs have notices of their own that the worker rules already judge.
_SCENE_NOTICE = re.compile(r"\[GACHA SETUP\] ([^\]\n]*?) notice: (.*)", re.IGNORECASE)
_HARMLESS_NOTICES = ("cleanup",)   # removing the temporary job folder


def scan_scene_log(log_text):
    """Findings in what the main process printed while the character was added to the user's scene."""
    findings = _Findings()
    _scan_into(findings, log_text or "")
    for line in (log_text or "").splitlines():
        match = _SCENE_NOTICE.search(line)
        if match:
            step = match.group(1).strip()
            level = NOTE if step.lower() in _HARMLESS_NOTICES else WARNING
            findings.add(level, "scene_step", step, match.group(2).strip())
    return findings.sorted()


def steps_from_progress(planned, done, failures):
    """Describe each planned step as done, failed or not_run.

    `failures` holds "step_name: reason" strings, as collected by checked_workflow.
    """
    failed = {failure.split(":", 1)[0].strip() for failure in failures}
    done = set(done)
    steps = []
    for name in planned:
        if name.startswith(_PLACEHOLDER_STEP):
            continue
        state = "failed" if name in failed else "done" if name in done else "not_run"
        steps.append({"name": name, "state": state})
    return steps


def _add_audit(findings, status):
    audit = status.get("audit") or {}
    for image in audit.get("missing_images", []):
        # The audit knows this image is really used, so it outranks the log's search note.
        findings.drop_image("texture_search", image["name"])
        category = "character_texture" if image.get("origin") == "character" else "shader_texture"
        detail = "used by %s; expected at %s" % (
            ", ".join(image.get("materials", [])) or "a material", image.get("filepath", "?"))
        findings.add(WARNING, category, re.sub(r"\.\d{3}$", "", image["name"]), detail)
    for image in audit.get("unreadable_images", []):
        # ENG-V3: the file is there, so it is not "missing"; the material still shows pink.
        findings.drop_image("texture_search", image["name"])
        findings.add(WARNING, "texture_unreadable", re.sub(r"\.\d{3}$", "", image["name"]),
                     "%s; used by %s; file %s" % (image.get("reason", "Blender could not read it"),
                                                  ", ".join(image.get("materials", [])) or "a material",
                                                  image.get("filepath", "?")))
    drivers = audit.get("invalid_drivers") or {}
    if drivers.get("count"):
        findings.add(WARNING, "invalid_driver", "Invalid drivers in the result",
                     "; ".join(drivers.get("examples", [])), count=drivers["count"])
    for borrowed in status.get("borrowed_textures") or []:
        if borrowed.get("kind") == "made":
            # B-16: the importer's "material not found" is answered by a stand-in made from texture names.
            findings.drop_image("importer_material", borrowed["name"])
            findings.add(NOTE, "made_material", borrowed["name"], "made from " + borrowed["from"])
            continue
        # Found in another folder after all, so the importer's "not found" no longer applies.
        findings.drop_image("character_texture", borrowed["name"])
        findings.add(NOTE, "borrowed_file", borrowed["name"], "taken from " + borrowed["from"])
    parts = audit.get("parts") or {}
    without_data = {_image_key(name) for name in status.get("materials_without_data") or []}
    for material in status.get("materials_without_data") or []:
        # B-16: no material file and no textures to make one from. The character still shows,
        # but this part wears the shader's sample textures (another character's face, on NTE).
        findings.drop_image("importer_material", material)
        findings.add(WARNING, "material_without_data", material,
                     _part_detail(parts, material) + "the rip has no material file and no texture named like it; "
                     "Repair Look gives it a stand-in colour, or pick another outfit folder")
    textures_before = findings.texture_findings()
    for material, item in parts.items():
        if item.get("base_colour") != "missing" or _image_key(material) in without_data:
            continue
        # The colour texture its material file names, when the setup also reported it missing: one line, the part's.
        wanted = [f for f in textures_before if item.get("wanted")
                  and _image_key(re.sub(r"\.\w+$", "", f["name"])) == _image_key(item["wanted"])]
        for finding in wanted:
            findings.drop_image(finding["category"], finding["name"])
        why = ("its colour texture %s is not in the rip" % wanted[0]["name"] if wanted
               else "its colour slot holds no readable texture")
        findings.add(WARNING, "no_base_colour", material, _part_detail(parts, material) + why +
                     ", so it renders black or pink; Repair Look gives it a stand-in colour")
    _rule_out_unused(findings, audit)
    if status.get("audit_error"):
        findings.add(WARNING, "audit_error", "The result could not be checked", status["audit_error"])
    if status.get("log_error"):
        findings.add(WARNING, "log_unreadable", "The setup log could not be read", status["log_error"])


def _part_detail(parts, material):
    """'hair female_hair_a on player_010_nanally_skin_LOD0: ' when the audit knows the meshes, else ''."""
    item = next((value for name, value in parts.items() if _image_key(name) == _image_key(material)), None)
    if not item or not item.get("meshes"):
        return ""
    words = " ".join(word for word in (item.get("part", ""), item.get("short", "")) if word)
    return "%s on %s: " % (words or material, ", ".join(item["meshes"]))


def render_same(texture_name):
    """True for a texture a render compare showed the character never uses (_RENDER_SAME)."""
    stem = re.sub(r"\.\w+$", "", _basename(str(texture_name))).casefold()
    return any(pattern.match(stem) for pattern in _RENDER_SAME)


def _rule_out_unused(findings, audit):
    """RELIABILITY-15: a texture the setup looked for and did not find becomes a note only on evidence that the
    character looks the same without it:
    - the finished character already holds a readable copy of it (a material samples an image of that name that is
      neither missing nor unreadable): nothing is missing;
    - a render compare showed the same render with and without it (render_same).
    Whether the setup would have built a node for the texture had its file been there cannot be read from the result
    (Jinhsi's T_HDMF_EM.png: no node without the file, the eye material samples it with the file), so "no material
    samples it" is not evidence. A kept texture whose name says it only adds an effect (mask, glow, normal map,
    highlight) is 'May look different' and names the effect; a colour texture keeps its category's tier.
    Reports from a worker without these audit fields keep their warnings as they were."""
    if "sampled_images" not in audit:
        return
    sampled = {_image_key(name) for name in audit.get("sampled_images") or []}
    sampled_stems = {_image_key(re.sub(r"\.\w+$", "", name)) for name in sampled}
    broken = {_image_key(item["name"]) for item in (audit.get("missing_images") or [])
              + (audit.get("unreadable_images") or []) if isinstance(item, dict) and item.get("name")}
    broken_stems = {_image_key(re.sub(r"\.\w+$", "", name)) for name in broken}
    for item in findings.texture_findings():
        name = _image_key(item["name"])
        stem = _image_key(re.sub(r"\.\w+$", "", item["name"]))
        if name in broken or stem in broken_stems:
            continue
        effect = effect_of(item["name"])
        if name in sampled or stem in sampled_stems:
            # The worker looked in the character folder, did not find it there, and the finished character already
            # holds a readable (e.g. shader-packed) copy of it, so nothing is missing.
            findings.replace(item, NOTE, "texture_unused",
                             "%s; the character already has a readable copy of it (packed in the shader), "
                             "so nothing is missing" % item["detail"])
            continue
        if render_same(item["name"]):
            findings.replace(item, NOTE, "texture_unused",
                             "%s; a render compare shows the character the same without it%s"
                             % (item["detail"], " (it would have been %s)" % effect if effect else ""))
            continue
        role = texture_role(item["name"])
        if role and role != "colour":
            item["tier"] = DIFFERENT
            item["detail"] += " (%s may be missing)" % (effect or "an effect")


TEXTURE_CATEGORIES = ("character_texture", "shader_texture", "setup_texture", "texture_unreadable",
                      "texture_load_failed")


def _summarize(listed):
    counts = {
        "warning": sum(1 for f in listed if f["level"] == WARNING),
        "note": sum(1 for f in listed if f["level"] == NOTE),
    }
    if any(f["level"] == ERROR for f in listed):
        return None, counts
    if counts["warning"]:
        return SUCCESS_WITH_WARNINGS, counts
    return SUCCESS, counts


def texture_warning_count(report):
    return sum(1 for f in (report or {}).get("findings", []) if f["category"] in TEXTURE_CATEGORIES)


def without_textures(report, image_names):
    """The report after Fix Textures linked these images: their missing-texture findings go."""
    keys = {_image_key(name) for name in image_names}
    findings = [f for f in report["findings"]
                if not (f["category"] in TEXTURE_CATEGORIES and _image_key(f["name"]) in keys)]
    return _restated(report, findings)


REPAIR_CATEGORIES = ("stand_in", "outfit_texture", "rip_texture")
_PART_BROKEN = ("material_without_data", "no_base_colour")
PART_CATEGORIES = _PART_BROKEN + REPAIR_CATEGORIES   # findings about one part: the panel's Show button selects it


def broken_parts(report):
    """Material names of the parts the report says look broken (Repair Look's list)."""
    return sorted({f["name"] for f in (report or {}).get("findings", []) if f["category"] in _PART_BROKEN})


def with_repairs(report, repaired):
    """The report after Repair Look or Borrow (Q-20): `repaired` lists {"material", "kind" (a REPAIR_CATEGORIES
    item), "detail"}. Those parts leave Looks broken. A stand-in colour or another outfit's texture is listed under
    May look different, so the report names every one; the part's own texture found elsewhere in the rip is a note
    (it is the file the game uses). A later repair of the same part replaces its line."""
    keys = {_image_key(item["material"]) for item in repaired}
    findings = [f for f in report["findings"]
                if not (f["category"] in _PART_BROKEN + REPAIR_CATEGORIES and _image_key(f["name"]) in keys)]
    for item in repaired:
        findings.append({"level": NOTE if item["kind"] == "rip_texture" else WARNING, "category": item["kind"],
                         "name": item["material"], "detail": item.get("detail", ""), "count": 1})
    return _restated(report, sorted(findings, key=lambda f: _LEVEL_ORDER[f["level"]]))


def _restated(report, findings):
    """`report` with these findings: counts, status and headline worked out again (a FAILED report stays)."""
    status, counts = _summarize(findings)
    updated = dict(report, findings=findings, counts=counts)
    if status is not None:
        updated["status"] = status
        updated["headline"] = ("Setup completed successfully." if status == SUCCESS else
                               "Setup finished with %d warning%s" % (counts["warning"],
                                                                     "" if counts["warning"] == 1 else "s"))
    return updated


def build_report(status, log_text):
    """Combine the worker's final status dict and its log text into the Setup Report."""
    status = status or {}
    findings = _Findings()
    _scan_into(findings, log_text or "")
    _add_audit(findings, status)

    failed = status.get("state") != "SUCCESS"
    if failed:
        message = status.get("message") or "the setup process did not report a result"
        trace_lines = [line for line in (status.get("traceback") or "").splitlines() if line.strip()]
        findings.add(ERROR, "setup_error", message, trace_lines[-1].strip() if trace_lines else message)

    listed = findings.sorted()
    counts = {
        "warning": sum(1 for f in listed if f["level"] == WARNING),
        "note": sum(1 for f in listed if f["level"] == NOTE),
    }
    if failed:
        result, headline = FAILED, "Setup failed: " + message
    elif counts["warning"]:
        result = SUCCESS_WITH_WARNINGS
        headline = "Setup finished with %d warning%s" % (counts["warning"], "" if counts["warning"] == 1 else "s")
    else:
        result, headline = SUCCESS, "Setup completed successfully."
    return {
        "version": 1,
        "status": result,
        "headline": headline,
        "steps": list(status.get("steps") or []),
        "findings": listed,
        "counts": counts,
    }


def _finding_key(finding):
    """Texture findings name one file whatever the category; the rest are one per (category, name)."""
    if finding["category"] in TEXTURE_CATEGORIES:
        return "texture", _image_key(finding["name"])
    if finding["category"] in _PART_BROKEN:   # one line per broken part, whichever audit saw it first
        return "part", _image_key(finding["name"])
    return finding["category"], _image_key(finding["name"])


def _headline(status, counts, errors):
    if status == FAILED:
        first = errors[0]
        return "Setup failed: %s: %s" % (CATEGORY_LABELS.get(first["category"], first["category"]), first["name"])
    if status == SUCCESS_WITH_WARNINGS:
        return "Setup finished with %d warning%s" % (counts["warning"], "" if counts["warning"] == 1 else "s")
    return "Setup completed successfully."


def merge_scene_audit(report, findings, scene_log=""):
    """The report once the character is in the user's scene (S1-11, SETUP-08).

    The worker's report is final only about the worker. This adds what the second audit found in the user's
    scene (`findings`: dicts with level, category, name and detail) and the findings in what the main process
    printed meanwhile (`scene_log`), without repeating what the worker already reported, then decides the
    status again: any error makes it FAILED, so a broken append can never end as SUCCESS.
    """
    if not report:
        report = build_report({"state": "SUCCESS"}, "")
    findings = list(findings or []) + scan_scene_log(scene_log or "")
    known = {_finding_key(f) for f in report["findings"]}
    added = []
    for finding in findings:
        item = {"level": finding["level"], "category": finding["category"], "name": finding["name"],
                "detail": finding.get("detail", ""), "count": finding.get("count", 1)}
        key = _finding_key(item)
        if key in known:
            continue
        known.add(key)
        added.append(item)
    listed = sorted(list(report["findings"]) + added, key=lambda f: _LEVEL_ORDER[f["level"]])
    counts = {
        "warning": sum(1 for f in listed if f["level"] == WARNING),
        "note": sum(1 for f in listed if f["level"] == NOTE),
    }
    errors = [f for f in listed if f["level"] == ERROR]
    if report["status"] == FAILED:
        status, headline = FAILED, report["headline"]    # the worker's own failure says it best
    else:
        status = FAILED if errors else SUCCESS_WITH_WARNINGS if counts["warning"] else SUCCESS
        headline = _headline(status, counts, errors)
    return dict(report, findings=listed, counts=counts, status=status, headline=headline,
                scene_checked=True, scene_findings=len(added))


def with_readiness(report, entries, problems=()):
    """`report` with the readiness list of each new character (E-02: readiness.report_for entries) and a warning per
    character whose check did not run. Each entry: {"character", "rig", "facts", "items": [{"id", "label", "found",
    "level" ("ok", "note" or "red"), "flag"}]}. The report keeps its status: a red flag says a feature will not work
    on this character, not that the setup broke."""
    report = dict(report or build_report({"state": "SUCCESS"}, ""))
    report["readiness"] = list(report.get("readiness") or []) + list(entries)
    if problems:
        listed = sorted(list(report["findings"]) + [dict(p, count=p.get("count", 1)) for p in problems],
                        key=lambda f: _LEVEL_ORDER[f["level"]])
        counts = dict(report["counts"], warning=sum(1 for f in listed if f["level"] == WARNING))
        report.update(findings=listed, counts=counts)
        if report["status"] == SUCCESS:
            report["status"] = SUCCESS_WITH_WARNINGS
            report["headline"] = _headline(SUCCESS_WITH_WARNINGS, counts, [])
    return report


def readiness_lines(report):
    """The Readiness section of the report as text lines ([] when the report has none)."""
    lines = []
    for entry in report.get("readiness") or []:
        red = sum(1 for item in entry["items"] if item["level"] == "red")
        lines.append("Readiness: %s%s" % (entry["character"], " (%d red flag%s)" % (red, "" if red == 1 else "s")
                                          if red else ""))
        for item in entry["items"]:
            mark = {"ok": "ok", "note": "--", "red": "!!"}.get(item["level"], "??")
            lines.append("  [%s] %s: %s" % (mark, item["label"], item["found"]))
            if item["flag"] and item["level"] != "ok":
                lines.append("      " + item["flag"])
        lines.append("")
    return lines


def format_text(report, include_notes=True):
    """Render the report as plain text for the Text Editor and for test output.

    With include_notes=False the notes are only counted, which keeps the pop-up short.
    """
    lines = ["Animate Setup Report", "Status: " + report["status"], report["headline"], ""]
    if report.get("build"):   # the Animate build that ran the setup (P0-01)
        lines.insert(1, "Build: " + report["build"])
    if report["steps"]:
        lines.append("Steps")
        lines.extend("  [%s] %s" % (step["state"], step["name"]) for step in report["steps"])
        lines.append("")
    groups = (("Errors", lambda f: f["level"] == ERROR),
              (TIER_LABELS[BROKEN], lambda f: f["level"] == WARNING and tier_of(f) == BROKEN),
              (TIER_LABELS[DIFFERENT], lambda f: f["level"] == WARNING and tier_of(f) == DIFFERENT),
              (TIER_LABELS[INFO], lambda f: f["level"] == NOTE))
    for title, belongs in groups:
        group = [f for f in report["findings"] if belongs(f)]
        if not group:
            continue
        lines.append("%s (%d)" % (title, len(group)))
        if title == TIER_LABELS[INFO] and not include_notes:
            lines.append("")
            continue
        for finding in group:
            repeat = "  (x%d)" % finding["count"] if finding["count"] > 1 else ""
            label = CATEGORY_LABELS.get(finding["category"], finding["category"])
            lines.append("  - %s: %s%s" % (label, finding["name"], repeat))
            if finding["detail"]:
                lines.append("      " + finding["detail"])
        lines.append("")
    lines.extend(readiness_lines(report))
    return "\n".join(lines).rstrip() + "\n"
