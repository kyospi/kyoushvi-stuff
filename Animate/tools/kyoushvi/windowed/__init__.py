# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Windowed test tier for Animate (ROADMAP-10 P0-06, findings ENG-V2 and UX-15).

Runs Blender 5.2 with a real window and --enable-event-simulate under the shared GPU lock
(E:/Keshii/Dev/wt/.gpu.lock) and an isolated temporary BLENDER_USER_CONFIG (never Kyoushvi's
preferences, never writing userpref.blend, region overlap off).
"""
from tools.kyoushvi.windowed.common import (
    CORE_CASES,
    DEFAULT_LOCK_PATH,
    DEFAULT_WINDOWED_OUT_BASE,
    EXPECTED_SECTIONS,
    EXPECTED_TABS,
    discover_existing_windowed_tests,
    expected_panels_for_tab,
    find_harness_dir,
    parse_faults,
    resolve_character_blends,
    windowed_blender_command,
)
from tools.kyoushvi.windowed.lock import GpuLock

__all__ = [
    "CORE_CASES",
    "DEFAULT_LOCK_PATH",
    "DEFAULT_WINDOWED_OUT_BASE",
    "EXPECTED_SECTIONS",
    "EXPECTED_TABS",
    "GpuLock",
    "discover_existing_windowed_tests",
    "expected_panels_for_tab",
    "find_harness_dir",
    "parse_faults",
    "resolve_character_blends",
    "windowed_blender_command",
]
