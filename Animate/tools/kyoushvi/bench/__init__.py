# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Animate windowed benchmark suite and budget assertions (ROADMAP-10 P0-08 & X-08; PERF-08, ENG-13, PERF-10, SETUP-14).

Reuses tools/kyoushvi/windowed (P0-06 GPU lock, isolated temp user config, windowed Blender 5.2
bootstrap) and tools/kyoushvi/harness (P0-04 real-character assets and setup runner) to measure
Changli, Yvonne, and Nanally at 450, 900, and 1800 frames, append commit-stamped rows to an
external CSV, assert every Scorecard and Phase 3 budget (tools/kyoushvi/bench/budgets.py), and
flag regressions > 20 % against the last clean bench row (including seeded faults).
"""
