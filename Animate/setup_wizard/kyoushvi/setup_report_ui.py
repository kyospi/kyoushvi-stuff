# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Setup Report inside Blender: build it when a setup job ends, keep it, show it."""
import json

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, setup_report

REPORT_TEXT_NAME = "Animate Setup Report"
MAX_PANEL_WARNINGS = 5
_PLAIN_SUCCESS = "Setup completed successfully."
_POPUP_MAX_LINES = 40


def load_report(scene):
    """Return the scene's stored report, or None when no setup has finished here."""
    raw = getattr(scene, "ky_setup_report", "")
    return json.loads(raw) if raw else None


def _write_text_datablock(report):
    text = bpy.data.texts.get(REPORT_TEXT_NAME) or bpy.data.texts.new(REPORT_TEXT_NAME)
    text.clear()
    text.write(setup_report.format_text(report))
    return text


def finalize_job(scene, status, log_path):
    """Build the report for a finished setup job and store it on `scene`.

    Must run while the job's log file still exists, i.e. before the job folder is cleaned.
    """
    status = dict(status or {})
    try:
        with open(log_path, encoding="utf-8", errors="replace") as handle:
            log_text = handle.read()
    except (OSError, TypeError) as error:
        log_text = ""
        status["log_error"] = repr(error)
    return store_report(scene, setup_report.build_report(status, log_text))


def store_report(scene, report):
    """Keep a finished report on `scene` and in the Text Editor, stamped with the build that made it (P0-01).
    Q-21 (SETUP-09): the Fix Textures button count comes from texture_fix.broken_images(scene), not report text."""
    from setup_wizard.kyoushvi import build_info, texture_fix
    report.setdefault("build", build_info.build_id())
    scene.ky_setup_report = json.dumps(report)
    _write_text_datablock(report)
    if hasattr(scene, "ky_broken_textures"):
        scene.ky_broken_textures = len(texture_fix.broken_images(scene))
    if hasattr(scene, "ky_broken_parts"):
        scene.ky_broken_parts = len(texture_fix.broken_parts(scene))
    return report


def forget_fixed_textures(scene, image_names):
    """Fix Textures linked these images: take them off the stored report."""
    report = load_report(scene)
    if report:
        store_report(scene, setup_report.without_textures(report, image_names))


def final_status_text(scene, current_text):
    """Swap upstream's plain success line for the report headline when there are warnings, and any line that
    is not already a failure for the headline of a FAILED report (S1-11: a failed append never reads as done)."""
    report = load_report(scene)
    if not report:
        return current_text
    if report["status"] == setup_report.SUCCESS_WITH_WARNINGS and current_text == _PLAIN_SUCCESS:
        return report["headline"]
    if report["status"] == setup_report.FAILED and not any(
            word in current_text.lower() for word in ("error", "failed")):
        return report["headline"]
    return current_text


def _part_text(finding):
    """Plain label for one finding in the panel summary (keeps finding['name'] and adds friendly part/mesh names)."""
    label = setup_report.CATEGORY_LABELS.get(finding["category"], finding["category"])
    if finding["category"] in setup_report.PART_CATEGORIES:
        from setup_wizard.kyoushvi import texture_search
        part = texture_search.part_name(finding["name"])
        detail = finding.get("detail", "")
        where = detail.split(":", 1)[0].strip() if ":" in detail else ""
        if where and finding["name"] not in where:
            return "%s (%s)" % (where, finding["name"])
        return "%s: %s" % (part, finding["name"])
    return "%s: %s" % (label, finding["name"])


def draw_summary(layout, context):
    """Draw any launch prompts (Q-26 game picker, Q-20 pre-flight), tiered report findings and Show-me buttons."""
    scene = context.scene
    if getattr(scene, "gacha_setup_is_running", False):
        return
    from setup_wizard.kyoushvi import game_detect, scene_guard, texture_fix
    game_detect.draw_game_picker(layout, context)
    texture_fix.draw_preflight(layout, context)
    report = load_report(scene)
    if not report:
        return
    column = layout.column(align=True)
    errors = [f for f in report["findings"] if f["level"] == setup_report.ERROR]
    broken = [f for f in report["findings"]
              if f["level"] == setup_report.WARNING and setup_report.tier_of(f) == setup_report.BROKEN]
    different = [f for f in report["findings"]
                 if f["level"] == setup_report.WARNING and setup_report.tier_of(f) == setup_report.DIFFERENT]
    urgent = errors + broken + different
    remaining = MAX_PANEL_WARNINGS
    for title, icon, group in (
        ("Errors", "ERROR", errors),
        (setup_report.TIER_LABELS[setup_report.BROKEN], "ERROR", broken),
        (setup_report.TIER_LABELS[setup_report.DIFFERENT], "INFO", different),
    ):
        if not group or remaining <= 0:
            continue
        column.label(text="%s (%d)" % (title, len(group)), icon=icon)
        for finding in group[:remaining]:
            if finding["category"] in setup_report.PART_CATEGORIES:
                row = column.row(align=True)
                activity.draw_wrapped(row, context, icon, _part_text(finding), max_lines=2)
                row.operator(KYOUSHVI_OT_ShowPart.bl_idname, text="Show", icon="HIDE_OFF").material = finding["name"]
            else:
                activity.draw_wrapped(column, context, icon, _part_text(finding), max_lines=2)
            remaining -= 1
    if len(urgent) > MAX_PANEL_WARNINGS:
        column.label(text="... and %d more in the report" % (len(urgent) - MAX_PANEL_WARNINGS))
    column.operator(KYOUSHVI_OT_ShowSetupReport.bl_idname, icon="TEXT")
    scene_guard.draw_kept(layout, context)   # S1-10: what the last setup kept, with its Use <game> Look button


def _material_key(name):
    import re
    return re.sub(r"\.\d{3}$", "", str(name or "").strip()).casefold()


class KYOUSHVI_OT_ShowPart(Operator):
    bl_idname = "kyoushvi.show_part"
    bl_label = "Show Part"
    bl_description = (
        "Select the character mesh that wears this material and highlight its material slot so you can "
        "see which part of the character the report is talking about. Ctrl+Z gives back your selection"
    )
    bl_options = {"REGISTER", "UNDO"}   # it changes the selection, the active object and the mode, as a click does

    material: bpy.props.StringProperty(
        name="Material",
        default="",
        description="Name of the material to select on the character",
    )

    def execute(self, context):
        target = _material_key(self.material)
        if not target:
            self.report({"WARNING"}, "No part was named to show")
            return {"CANCELLED"}
        matches = []
        for obj in context.view_layer.objects:
            if obj.type != "MESH" or not obj.material_slots:
                continue
            for idx, slot in enumerate(obj.material_slots):
                if slot.material and _material_key(slot.material.name) == target:
                    matches.append((obj, idx, slot.material.name))
                    break
        if not matches:
            self.report({"WARNING"}, "No mesh in this scene uses %s" % self.material)
            return {"CANCELLED"}
        # Only what the user can see is selected: a mesh they hid (H, or disabled in viewports) stays as they left
        # it, because un-hiding it would change their scene, not just show them the part.
        visible = [match for match in matches if match[0].visible_get()]
        if not visible:
            self.report({"WARNING"}, "%s is on %s, which is hidden; unhide it (Alt+H) to see it"
                        % (self.material, ", ".join(sorted(match[0].name for match in matches))))
            return {"CANCELLED"}
        if context.mode != "OBJECT" and bpy.ops.object.mode_set.poll():
            bpy.ops.object.mode_set(mode="OBJECT")
        for obj in context.view_layer.objects:
            if obj.select_get():
                obj.select_set(False)
        for obj, _idx, _mat_name in visible:
            obj.select_set(True)
        first_obj, first_idx, first_mat = visible[0]
        context.view_layer.objects.active = first_obj
        first_obj.active_material_index = first_idx
        if not bpy.app.background and context.window_manager:
            for window in context.window_manager.windows:
                area = next((a for a in window.screen.areas if a.type == "VIEW_3D"), None)
                region = next((r for r in area.regions if r.type == "WINDOW"), None) if area else None
                if area and region:
                    with context.temp_override(window=window, area=area, region=region):
                        if bpy.ops.view3d.view_selected.poll():
                            bpy.ops.view3d.view_selected()
                    break
        from setup_wizard.kyoushvi import texture_search
        part = texture_search.part_name(self.material)
        self.report({"INFO"}, "Showing %s (%s) on %s (material slot %d)"
                    % (part, first_mat, first_obj.name, first_idx + 1))
        return {"FINISHED"}


class KYOUSHVI_OT_ShowSetupReport(Operator):
    bl_idname = "kyoushvi.show_setup_report"
    bl_label = "Setup Report"
    bl_description = (
        "Show every step, warning and note from the last character setup. "
        "The same text is kept in the Text Editor as 'Animate Setup Report'"
    )
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return bool(getattr(context.scene, "ky_setup_report", ""))

    def invoke(self, context, _event):
        return context.window_manager.invoke_popup(self, width=560)

    def draw(self, context):
        # Notes are only counted here: listing them made the pop-up taller than the window.
        lines = setup_report.format_text(load_report(context.scene), include_notes=False).splitlines()
        column = self.layout.column(align=True)
        for line in lines[:_POPUP_MAX_LINES]:
            column.label(text=line)
        column.label(text="Full report with notes: Text Editor > %s" % REPORT_TEXT_NAME)

    def execute(self, context):
        report = load_report(context.scene)
        _write_text_datablock(report)
        self.report({"INFO"}, "%s (full text: Text Editor > %s)" % (report["headline"], REPORT_TEXT_NAME))
        return {"FINISHED"}


def register():
    # Upstream's register() can run more than once in a session (it tolerates classes that
    # are already registered), so this has to be safe to repeat as well.
    for cls in (KYOUSHVI_OT_ShowSetupReport, KYOUSHVI_OT_ShowPart):
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    bpy.types.Scene.ky_setup_report = bpy.props.StringProperty(
        name="Setup Report",
        description="Result of the last character setup in this scene, stored as JSON",
        default="",
        options={"HIDDEN"},
    )
    # The scene guard (S1-10), the setup hooks (S1-11) and the game picker (Q-26) belong to the Set Up Character
    # flow this part draws.
    from setup_wizard.kyoushvi import game_detect, hooks, scene_guard
    scene_guard.register()
    hooks.register()
    game_detect.register()


def unregister():
    from setup_wizard.kyoushvi import game_detect, hooks, scene_guard
    game_detect.unregister()
    hooks.unregister()
    scene_guard.unregister()
    if hasattr(bpy.types.Scene, "ky_setup_report"):
        del bpy.types.Scene.ky_setup_report
    for cls in (KYOUSHVI_OT_ShowPart, KYOUSHVI_OT_ShowSetupReport):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
