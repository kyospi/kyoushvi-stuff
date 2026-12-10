# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Pure-Python helpers for the P0-05 golden suite (MOTION-13, SECONDARY-10, SETUP-06).

Handles the 8 harness character catalog, 7 standard clips, 30/60 fps targets, Kyoushvi's D-13
reference clip hook ('belum ada'), deterministic canonical hashing, manifest schema validation,
seeded fault specs (--fault walk-stride, etc.), and output path guards (outputs stay outside the
git repo under E:/Keshii/Dev/test-runs/golden/<commit>). No bpy import at module load.
"""
import hashlib
import json
import math
import os
from pathlib import Path

from tools.kyoushvi.harness import common as harness_common
from tools.kyoushvi.windowed import common as windowed_common

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BLENDER = harness_common.DEFAULT_BLENDER
DEFAULT_RUNS_ROOT = harness_common.DEFAULT_RUNS_ROOT
DEFAULT_HARNESS_OUT_BASE = harness_common.DEFAULT_HARNESS_OUT_BASE
DEFAULT_GOLDEN_BASE = DEFAULT_RUNS_ROOT / "golden"
REPO_MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.json"
USER_NGEDIT_ROOT = Path(r"E:\Keshii\Ngedit")

SCHEMA_VERSION = 1
MANIFEST_KIND = "animate_golden_manifest"
DEFAULT_FPS = (30, 60)
FLUORITE_BLEND_ENV = "ANIMATE_FLUORITE_BLEND"
GOLDEN_OUT_ENV = "ANIMATE_GOLDEN_OUT"

# 8 harness characters from P0-04 (opened read-only, never saved over).
CHARACTERS = (
    {"id": "changli", "name": "Changli", "game": "WUTHERING_WAVES", "harness_key": "WUTHERING_WAVES"},
    {"id": "jinhsi", "name": "Jinhsi", "game": "WUTHERING_WAVES", "harness_key": "WUWA_JINHSI"},
    {"id": "carlotta", "name": "Carlotta", "game": "WUTHERING_WAVES", "harness_key": "WUWA_CARLOTTA"},
    {"id": "yvonne", "name": "Yvonne", "game": "ARKNIGHTS_ENDFIELD", "harness_key": "ARKNIGHTS_ENDFIELD"},
    {"id": "laevatain", "name": "Laevatain", "game": "ARKNIGHTS_ENDFIELD", "harness_key": "AKE_LAEVATAIN_PMX"},
    {"id": "nanally", "name": "Nanally", "game": "NEVERNESS_TO_EVERNESS", "harness_key": "NEVERNESS_TO_EVERNESS"},
    {"id": "mint", "name": "Mint", "game": "NEVERNESS_TO_EVERNESS", "harness_key": "NTE_MINT_SWIMSUIT"},
    {"id": "elyms", "name": "Elyms", "game": "NEVERNESS_TO_EVERNESS", "harness_key": "NTE_ELYMS"},
)
CHARACTER_BY_ID = {item["id"]: item for item in CHARACTERS}

# Copy Motion pair definition (ROADMAP P0-05: Fluorite -> Elyms, fallback Yvonne -> Elyms when Fluorite is absent).
COPY_PAIR = {
    "id": "copy_motion_pair",
    "target_id": "elyms",
    "preferred_source_name": "Fluorite",
    "fallback_source_id": "yvonne",
    "pair_requested": "Fluorite->Elyms",
}

# 7 golden clips (6 single-character clips + 1 Copy Motion pair clip).
CLIPS = (
    {"id": "walk_in_place", "label": "Walk in place", "duration_s": 3.0, "kind": "single"},
    {"id": "walk_forward", "label": "Walk forward", "duration_s": 3.0, "kind": "single"},
    {"id": "dance_128", "label": "128 BPM dance", "duration_s": 4.0, "kind": "single"},
    {"id": "object_jump", "label": "Object-mode jump", "duration_s": 2.5, "kind": "single"},
    {"id": "head_shake", "label": "Head-shake step", "duration_s": 2.5, "kind": "single"},
    {"id": "lipsync_10s", "label": "10 s lipsync line", "duration_s": 10.0, "kind": "single"},
    {"id": "copy_motion", "label": "Copy Motion pair", "duration_s": 2.5, "kind": "pair"},
)
CLIP_BY_ID = {item["id"]: item for item in CLIPS}

# Seeded fault injection names for testing drift detection.
KNOWN_FAULTS = {
    "walk-stride": "Scale walk stride by 1.25x so walk_in_place and walk_forward goldens change.",
    "dance-strength": "Scale 128 BPM dance strength by 0.70x so dance_128 goldens change.",
    "spring-freq": "Offset hair/cloth spring frequency preset so spring-baked goldens change.",
}

# ===== HOOK: Kyoushvi reference clips (D-13) =====
# Decision D-13: Kyoushvi has not supplied his own reference clips yet. Once he provides
# external reference video/VMD/motion clips (kept outside the repo), list their metadata here
# and flip status to "tersedia". Until then every manifest and compare report lists "belum ada".
REFERENCE_CLIPS_D13 = ()
# ===== end HOOK: D-13 =====


def reference_clips_hook():
    """Return the structured D-13 Kyoushvi reference clips status block for manifests and reports."""
    items = list(REFERENCE_CLIPS_D13)
    if items:
        return {
            "decision": "D-13",
            "status": "tersedia",
            "note": "%d reference clip(s) registered outside the repo." % len(items),
            "items": items,
        }
    return {
        "decision": "D-13",
        "status": "belum ada",
        "note": "Kyoushvi has not supplied reference clips yet (decision D-13); hook ready.",
        "items": [],
    }


# Re-export P0-04 / P0-06 helpers for callers.
git_stamp = harness_common.git_stamp
verify_addon_origin = harness_common.verify_addon_origin
isolated_blender_env = harness_common.isolated_blender_env
command_for_blender = harness_common.command_for_blender
blender_version_from_cli = harness_common.blender_version_from_cli
find_harness_dir = windowed_common.find_harness_dir
resolve_character_blends = windowed_common.resolve_character_blends


def entry_id(character_id, clip_id, fps):
    """Canonical key for one golden entry, e.g. 'changli/walk_in_place_30fps'."""
    return "%s/%s_%dfps" % (character_id, clip_id, int(fps))


def expected_entry_ids(characters=None, clips=None, fps_list=None):
    """Ordered list of golden entry ids for the selected characters, clips, and frame rates."""
    chars = list(characters) if characters is not None else [c["id"] for c in CHARACTERS]
    clip_ids = list(clips) if clips is not None else [c["id"] for c in CLIPS]
    rates = [int(f) for f in (fps_list if fps_list is not None else DEFAULT_FPS)]
    ids = []
    for char_id in chars:
        for clip_id in clip_ids:
            if CLIP_BY_ID[clip_id]["kind"] != "single":
                continue
            for fps in rates:
                ids.append(entry_id(char_id, clip_id, fps))
    if "copy_motion" in clip_ids:
        pair_char = COPY_PAIR["target_id"] if COPY_PAIR["target_id"] in chars else (chars[0] if chars else "hero")
        for fps in rates:
            ids.append(entry_id(pair_char, "copy_motion", fps))
    return ids


def parse_faults(raw_faults):
    """Parse --fault values into a sorted unique list of canonical fault names."""
    if not raw_faults:
        return []
    items = [raw_faults] if isinstance(raw_faults, str) else list(raw_faults)
    found = []
    for item in items:
        for token in str(item).split(","):
            name = token.strip().lower()
            if not name:
                continue
            if name not in KNOWN_FAULTS:
                known = ", ".join(sorted(KNOWN_FAULTS))
                raise ValueError("Unknown golden fault %r (known: %s)" % (name, known))
            if name not in found:
                found.append(name)
    return found


def _canonicalize(value, digits=5):
    """Normalize floats/dicts/lists so hashes are 100 % deterministic across runs."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Inf" if value > 0 else "-Inf"
        rounded = round(value, digits)
        return 0.0 if rounded == 0.0 else rounded
    if isinstance(value, (list, tuple)):
        return [_canonicalize(v, digits=digits) for v in value]
    if isinstance(value, dict):
        return {str(k): _canonicalize(value[k], digits=digits) for k in sorted(value.keys(), key=str)}
    return str(value)


def canonical_json(payload, digits=5):
    """Compact sorted JSON string for deterministic hashing."""
    return json.dumps(_canonicalize(payload, digits=digits), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def canonical_hash(payload, digits=5):
    """Deterministic SHA-256 hex digest of any JSON-serializable payload."""
    return hashlib.sha256(canonical_json(payload, digits=digits).encode("utf-8")).hexdigest()


def default_output_dir(repo_root=REPO_ROOT, base=DEFAULT_GOLDEN_BASE):
    """Default golden output directory outside the repo: E:/Keshii/Dev/test-runs/golden/<short-head>."""
    env_out = os.environ.get(GOLDEN_OUT_ENV, "").strip()
    if env_out:
        return Path(env_out).resolve()
    short = git_stamp(repo_root).get("short") or "nogit"
    return Path(base) / short


def guard_output_dir(out_dir, repo_root=REPO_ROOT):
    """Refuse to write golden .blend outputs inside the git repo, harness results, or Kyoushvi's Ngedit folder."""
    target = Path(out_dir).resolve()
    repo = Path(repo_root).resolve()
    if harness_common.is_inside(target, repo):
        raise ValueError("Refusing to write golden outputs inside the git repo (%s)" % target)
    if harness_common.is_inside(target, USER_NGEDIT_ROOT):
        raise ValueError("Refusing to write golden outputs inside Kyoushvi's Ngedit folder (%s)" % target)
    if harness_common.is_inside(target, DEFAULT_HARNESS_OUT_BASE):
        raise ValueError("Refusing to write golden outputs inside the P0-04 harness folder (%s)" % target)
    legacy = DEFAULT_RUNS_ROOT.resolve()
    protected = {
        legacy,
        legacy / "runs2",
        legacy / "WUTHERING_WAVES",
        legacy / "ARKNIGHTS_ENDFIELD",
        legacy / "NEVERNESS_TO_EVERNESS",
    }
    if target in protected or harness_common.is_inside(target, legacy / "runs2"):
        raise ValueError("Refusing to overwrite legacy harness folder (%s)" % target)
    return target


def resolve_fluorite_blend(harness_dir=None):
    """Look for an optional Fluorite_result.blend (never touches Kyoushvi's Edit .blend files)."""
    explicit = os.environ.get(FLUORITE_BLEND_ENV, "").strip()
    if explicit:
        path = Path(explicit)
        if path.is_file() and not harness_common.is_inside(path, USER_NGEDIT_ROOT):
            return path
    if harness_dir:
        base = Path(harness_dir)
        if base.is_dir():
            found = sorted(base.rglob("Fluorite_result.blend"))
            if found:
                return found[0]
    return None


def make_manifest(
    entries,
    *,
    repo_root=REPO_ROOT,
    blender_version="",
    harness_commit="",
    fps_list=DEFAULT_FPS,
    characters=None,
    clips=None,
    faults=(),
    output_root_hint=None,
):
    """Assemble a schema v1 golden manifest dict (shared contract with P0-07 L-review)."""
    stamp = git_stamp(repo_root)
    short = stamp.get("short") or "nogit"
    hint = output_root_hint or ("E:/Keshii/Dev/test-runs/golden/%s" % short)
    sorted_entries = {k: entries[k] for k in sorted(entries.keys())}
    return {
        "schema": SCHEMA_VERSION,
        "kind": MANIFEST_KIND,
        "generated_by": "tools/kyoushvi/golden/build.py",
        "git": stamp,
        "blender_version": str(blender_version or ""),
        "harness_commit": str(harness_commit or ""),
        "output_root_hint": str(hint).replace("\\", "/"),
        "fps_list": [int(f) for f in fps_list],
        "characters": list(characters) if characters is not None else [dict(c) for c in CHARACTERS],
        "clips": list(clips) if clips is not None else [dict(c) for c in CLIPS],
        "reference_clips": reference_clips_hook(),
        "faults": list(faults),
        "entries": sorted_entries,
    }


def save_manifest(manifest, path):
    """Write a manifest JSON file cleanly with UTF-8 encoding and trailing newline."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=2, sort_keys=False, ensure_ascii=True) + "\n"
    dest.write_text(text, encoding="utf-8")
    return dest


def load_manifest(path):
    """Load a manifest JSON from a file path or a directory containing manifest.json."""
    target = Path(path)
    if target.is_dir():
        target = target / "manifest.json"
    return json.loads(target.read_text(encoding="utf-8"))


def validate_manifest(data):
    """Return a list of schema validation errors (empty list = valid schema v1 manifest)."""
    errors = []
    if not isinstance(data, dict):
        return ["manifest root must be a JSON object"]
    if data.get("schema") != SCHEMA_VERSION:
        errors.append("unsupported schema %r (expected %d)" % (data.get("schema"), SCHEMA_VERSION))
    if data.get("kind") != MANIFEST_KIND:
        errors.append("unexpected kind %r (expected %r)" % (data.get("kind"), MANIFEST_KIND))
    ref = data.get("reference_clips")
    if not isinstance(ref, dict) or ref.get("decision") != "D-13" or "status" not in ref:
        errors.append("missing or malformed reference_clips D-13 block")
    entries = data.get("entries")
    if not isinstance(entries, dict):
        errors.append("entries must be a JSON object")
        return errors
    required = (
        "id", "character", "clip", "fps", "frame_start", "frame_end",
        "blend_rel", "metrics_rel", "content_hash", "metrics_hash", "summary", "status",
    )
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            errors.append("entry %s is not an object" % key)
            continue
        for field in required:
            if field not in entry:
                errors.append("entry %s missing required field %r" % (key, field))
        if entry.get("id") != key:
            errors.append("entry key %r != id %r" % (key, entry.get("id")))
        if not isinstance(entry.get("summary"), dict):
            errors.append("entry %s summary must be an object" % key)
    return errors
