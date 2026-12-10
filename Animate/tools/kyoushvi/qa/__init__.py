# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shared QA library for the Animate tests (ROADMAP-10, lane G-tools).

- ``metrics``: outcome metrics (P0-10). Pure functions on sampled data, plus samplers that read a Blender scene.
- ``invariants``: the scene-invariants harness (P0-09). Builds a seeded scene, runs every Make/Update/Clear and
  hashes the data a button does not own. Needs Blender.
- ``expected_red``: the registry of checks that are known to fail today, each with its audit finding id
  (``expected_red.json``). run_all.py reports them apart from real failures.
- ``constant_lint``: finds test assertions built from a module's MAX_* or PRESETS constants (P0-10).

Tests import it with the ``tools/kyoushvi`` folder on sys.path: ``from qa import metrics``.
"""
