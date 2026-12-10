# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Signed baseline lifecycle for the P0-07 visual review pack (ROADMAP-10 P0-07).

A baseline is a folder outside the repo (default E:/Keshii/Dev/test-runs/review/_baseline) holding
reference PNGs and a baseline.json manifest with SHA-256 hashes and signature metadata:
- First run: creates the baseline folder automatically with signed=False ("unsigned").
- Kyoushvi signs it once approved (`sign_baseline` / `pack.py --sign-baseline`): signed=True,
  signed_by, signed_at, and verified SHA-256 hashes.
- Subsequent runs verify baseline integrity and compute CIEDE2000 + SSIM per image.
"""
import datetime
import hashlib
import json
import re
import shutil
from pathlib import Path

from tools.kyoushvi.review import metrics

MANIFEST_NAME = "baseline.json"
SCHEMA_VERSION = 1


def sha256_file(path):
    """Hex SHA-256 digest of a file on disk."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_rel_path(key, src_path):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(key).replace("\\", "/").replace("/", "__")).strip("_")
    suffix = Path(src_path).suffix or ".png"
    return "images/%s%s" % (safe or "image", suffix)


def load_manifest(baseline_dir):
    """Read baseline.json if present, else return None."""
    manifest_path = Path(baseline_dir) / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def seed_baseline(baseline_dir, image_map, *, change, git_info=None, blender_version=None, signed=False,
                  signer=None):
    """Populate `baseline_dir` from `image_map` ({key: Path}) and write baseline.json."""
    bdir = Path(baseline_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    images_meta = {}
    for key, src in sorted(image_map.items()):
        src_path = Path(src)
        if not src_path.is_file():
            continue
        rel = _safe_rel_path(key, src_path)
        dst = bdir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst)
        images_meta[key] = {
            "rel_path": rel,
            "sha256": sha256_file(dst),
            "bytes": dst.stat().st_size,
        }
    manifest = {
        "schema": SCHEMA_VERSION,
        "signed": bool(signed),
        "signed_by": signer if signed else None,
        "signed_at": now if signed else None,
        "created_at": now,
        "source_change": str(change),
        "git": git_info or {},
        "blender_version": blender_version,
        "images": images_meta,
    }
    (bdir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def sign_baseline(baseline_dir, *, signer="Kyoushvi", source_change=None, from_images=None,
                  git_info=None, blender_version=None):
    """Sign an existing baseline (or refresh it from `from_images` and sign it).

    Computes fresh SHA-256 hashes for every image on disk and marks signed=True.
    """
    bdir = Path(baseline_dir)
    if from_images:
        return seed_baseline(
            bdir,
            from_images,
            change=source_change or "signed",
            git_info=git_info,
            blender_version=blender_version,
            signed=True,
            signer=signer,
        )
    manifest = load_manifest(bdir)
    if manifest is None:
        raise FileNotFoundError("no baseline.json found in %s" % bdir)
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    for key, entry in list(manifest.get("images", {}).items()):
        img_path = bdir / entry["rel_path"]
        if not img_path.is_file():
            raise FileNotFoundError("baseline image missing for %s: %s" % (key, img_path))
        entry["sha256"] = sha256_file(img_path)
        entry["bytes"] = img_path.stat().st_size
    manifest["signed"] = True
    manifest["signed_by"] = signer
    manifest["signed_at"] = now
    if source_change:
        manifest["source_change"] = source_change
    (bdir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def verify_integrity(baseline_dir, manifest=None):
    """Verify every image in baseline.json exists and matches its recorded SHA-256."""
    bdir = Path(baseline_dir)
    data = manifest if manifest is not None else load_manifest(bdir)
    if data is None:
        return ["baseline.json not found in %s" % bdir]
    errors = []
    for key, entry in sorted(data.get("images", {}).items()):
        img_path = bdir / entry["rel_path"]
        if not img_path.is_file():
            errors.append("%s: missing baseline image %s" % (key, img_path))
            continue
        actual = sha256_file(img_path)
        if actual != entry.get("sha256"):
            errors.append("%s: SHA-256 mismatch (baseline file modified)" % key)
    return errors


def compare_or_seed(pack_dir, baseline_dir, image_map, *, change, git_info=None, blender_version=None,
                    blender_python=None):
    """Compare `image_map` ({key: Path}) against `baseline_dir`, or create an unsigned baseline on first run."""
    bdir = Path(baseline_dir)
    manifest = load_manifest(bdir)
    if manifest is None:
        manifest = seed_baseline(
            bdir,
            image_map,
            change=change,
            git_info=git_info,
            blender_version=blender_version,
            signed=False,
        )
        zero = {
            key: {"mean_delta_e": 0.0, "p95_delta_e": 0.0, "changed_share": 0.0, "ssim": 1.0}
            for key in sorted(manifest["images"])
        }
        return {
            "status": "created_unsigned",
            "signed": False,
            "signed_by": None,
            "signed_at": None,
            "source_change": manifest["source_change"],
            "baseline_dir": str(bdir),
            "integrity_errors": [],
            "comparisons": zero,
            "missing_in_baseline": [],
        }

    integrity_errors = verify_integrity(bdir, manifest)
    pairs = {}
    missing = []
    for key, current_path in sorted(image_map.items()):
        entry = manifest.get("images", {}).get(key)
        if not entry:
            missing.append(key)
            continue
        ref_path = bdir / entry["rel_path"]
        if ref_path.is_file() and Path(current_path).is_file():
            pairs[key] = (ref_path, Path(current_path))
        else:
            missing.append(key)

    comparisons = metrics.compare_image_pairs(pairs, blender_python=blender_python) if pairs else {}
    signed = bool(manifest.get("signed"))
    return {
        "status": "compared_signed" if signed else "compared_unsigned",
        "signed": signed,
        "signed_by": manifest.get("signed_by"),
        "signed_at": manifest.get("signed_at"),
        "source_change": manifest.get("source_change"),
        "baseline_dir": str(bdir),
        "integrity_errors": integrity_errors,
        "comparisons": comparisons,
        "missing_in_baseline": missing,
    }
