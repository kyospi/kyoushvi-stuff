# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Setup Report for the "Direct In-Scene (Legacy)" setup mode.

In that mode the setup runs as a chain of operators inside the user's own Blender, so
there is no worker status file and no log file to read. This module follows the chain
through two small hooks in import_order.invoke_next_step_ui, keeps a copy of what the
steps print, audits the finished scene, and stores the same report the isolated mode
makes. Spec: docs/kyoushvi/specs/F0.2.md (section "Mode Direct").
"""
import os
import sys

import bpy

from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui, texture_search

_PLACEHOLDER = "IMPORTANT_PLACEHOLDER"
_MAX_LOG_CHARS = 4_000_000
_state = None


class _Tee:
    """Passes everything on to the real stdout and keeps a copy."""

    def __init__(self, target):
        self.target = target
        self.parts = []
        self.size = 0

    def write(self, text):
        if self.size < _MAX_LOG_CHARS:
            self.parts.append(text)
            self.size += len(text)
        return self.target.write(text)

    def flush(self):
        return self.target.flush()

    def __getattr__(self, name):
        return getattr(self.target, name)


def _is_direct_setup(chain_name, planned):
    if os.environ.get("GACHA_SETUP_ISOLATED_WORKER") == "1":
        return False                    # the worker of the isolated mode writes its own report
    from setup_wizard.services.isolation import isolation_service
    if isolation_service.is_isolated_mode_enabled():
        return False
    return "setup_wizard_ui" in (chain_name or "") and bool(planned) and planned[0].startswith(_PLACEHOLDER)


def is_following():
    return _state is not None


def step_starting(chain_name, planned, index, character_dir=""):
    """Hook: invoke_next_step_ui is about to run planned[index]."""
    global _state
    if _state is None or _state["name"] != chain_name or index <= _state["index"]:
        if index != 1 or not _is_direct_setup(chain_name, planned):
            return
        if _state is not None:
            _stop_listening()
        tee = _Tee(sys.stdout)
        _state = {"name": chain_name, "planned": list(planned), "launched": [], "index": 0,
                  "completed": False, "directory": "", "tee": tee}
        sys.stdout = tee
        if not bpy.app.background:
            # Runs once the whole chain has returned, or has stopped on an error.
            bpy.app.timers.register(_finalize_from_timer, first_interval=0.1)
    _state["index"] = index
    _state["launched"].append(planned[index])
    if character_dir:
        _state["directory"] = character_dir


def chain_finished(chain_name):
    """Hook: invoke_next_step_ui found no further step, so every step has run."""
    if _state is not None and _state["name"] == chain_name:
        _state["completed"] = True
        finalize()


def _stop_listening():
    if _state is not None and sys.stdout is _state["tee"]:
        sys.stdout = _state["tee"].target


def _finalize_from_timer():
    if _state is not None:
        finalize()
    return None


def _worn_materials(scene):
    import re

    return {re.sub(r"\.\d{3}$", "", slot.material.name) for obj in scene.objects
            if obj.type == "MESH" and any(m.type == "ARMATURE" for m in obj.modifiers)
            for slot in obj.material_slots if slot.material}


def finalize(scene=None):
    """Build and store the report for the chain being followed. Returns it, or None when there is none."""
    global _state
    if _state is None:
        return None
    state, _state = _state, None
    if sys.stdout is state["tee"]:
        sys.stdout = state["tee"].target
    scene = scene or bpy.context.scene
    launched, completed = state["launched"], state["completed"]
    done = launched if completed else launched[:-1]
    failures = [] if completed or not launched else ["%s: the setup stopped in this step" % launched[-1]]
    status = {
        "state": "SUCCESS" if completed else "FAILED",
        "message": "" if completed else "Setup stopped in step '%s'" % (launched[-1] if launched else "?"),
        "steps": setup_report.steps_from_progress(state["planned"], done, failures),
        "borrowed_textures": texture_search.records(),
        "materials_without_data": [name for name in texture_search.materials_without_data()
                                   if name in _worn_materials(scene)],
    }
    try:
        prepared = texture_search.prepared_folders()
        status["audit"] = setup_audit.collect_audit(prepared[0] if prepared else state["directory"], scene)
    except Exception as error:
        # Not swallowed: the report shows it as "the result could not be checked".
        status["audit_error"] = repr(error)
    report = setup_report.build_report(status, "".join(state["tee"].parts))
    setup_report_ui.store_report(scene, report)
    if hasattr(scene, "gacha_setup_status"):
        scene.gacha_setup_status = report["headline"]
    return report
