# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Real-character headless test harness for Animate (ROADMAP-10 P0-04, ENG-05).

Moved into git from E:/Keshii/Dev/test-runs/ (originals left untouched):
- common.py: asset resolution via ANIMATE_ASSETS, git/Blender stamping, isolated Blender env, gate verification.
- _worker_boot.py: Blender wrapper ensuring setup_wizard loads from this checkout and printing HARNESS_ORIGIN.
- run_tests.py: serial headless setup runner (--factory-startup) writing to a new commit-stamped folder.
- inspect_result.py: rig/mesh/texture audit + preview render with HEAD and Blender version stamp.
- smoke_features.py: feature smoke checks importing the add-on from this checkout and stamping reports.
"""
