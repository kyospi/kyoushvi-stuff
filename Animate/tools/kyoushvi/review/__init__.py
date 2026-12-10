# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Animate P0-07 visual review pack (ROADMAP-10 P0-07, SETUP-06, PRODUCT-07).

Builds per-change visual review packs outside the repo (E:/Keshii/Dev/test-runs/review/<change>):
contact sheets (front, 3/4, face), short turntables, 3 s 540x960 Material Preview playblasts on
3 reference characters (Changli, Yvonne, Nanally), black/magenta pixel gate, CIEDE2000 + SSIM
against a signed baseline, and a static HTML index with Approve/Reject JSON output.
"""
from pathlib import Path

DEFAULT_REVIEW_OUT_BASE = Path(r"E:\Keshii\Dev\test-runs\review")
DEFAULT_BASELINE_DIR = DEFAULT_REVIEW_OUT_BASE / "_baseline"
DEFAULT_CASES = ("WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD", "NEVERNESS_TO_EVERNESS")
DEFAULT_FEATURES = ("walk",)

__all__ = [
    "DEFAULT_BASELINE_DIR",
    "DEFAULT_CASES",
    "DEFAULT_FEATURES",
    "DEFAULT_REVIEW_OUT_BASE",
]
