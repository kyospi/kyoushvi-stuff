# Animate architecture (short)

For agents. Code lives in `setup_wizard/kyoushvi/` (the fork's own package); upstream's setup pipeline is the rest of
`setup_wizard/`, reached only through one-line hooks (`hooks.py`). Per-feature test notes and traps:
`docs/kyoushvi/GOTCHAS.md`. User view: `docs/kyoushvi/PANDUAN.md`. Labels: `docs/kyoushvi/GLOSSARY.md`.

## Modules by job

| Job | Modules |
|---|---|
| Loading | `__init__.py` registers the parts one at a time (`_REGISTER` / `_UNREGISTER`); a part that fails is logged and named in About, the others still load. `migrate.py` upgrades older files on load (`load_post`). |
| Sidebar | `animate_ui.py` (top bar: logo, Full look / Fast preview, Reference, 5 tabs, character picker; Character and Shot panels; `_draw_memo` draw cache), `animate_sections.py` (Body / Face / Polish sections), `next_step.py` (Next card), `templates.py`, `render_output.py`, `performance_mode*.py`, `ui_style.py` (icons). |
| Setup | `hooks.py` (entry points in upstream's isolated setup), `game_detect.py`, `scene_guard.py`, `setup_report.py` + `setup_report_ui.py`, `readiness.py` (what each feature finds on the character), `setup_chores.py` (face/hand sliders after setup, Upgrade this file), `character_profile.py` (per-game names, no bpy). |
| Features | `walk_generator.py`, `bounce.py` (Dance), `anti_stiff.py` (Idle), `magic.py`, `sway_spring.py` + `spring_solver.py` (hair & cloth), `chest_bounce.py`, `face_sliders.py`, `eye_gaze.py`, `lipsync.py`, `hand_sliders.py`, `ragdoll.py`, `copy_motion.py`, `pose_library.py`, `shorts_ready.py` (camera), `song.py`, `reference.py`. |
| Plumbing | `registry.py`, `character.py`, `keyops.py`, `results.py`, `secondary.py`, `jobs.py`, `rig_settings.py`, `activity.py`, `anim_utils.py` (F-curves of layered actions), `paths.py`, `diagnostics.py` (Copy Debug Info, log file), `build_info.py`. |

## How a Make button flows

```
click Make Walk
  -> operator class built on activity.Operator         (its reports land in Activity; errors also in the log)
  -> @registry.after_make(WALK) on execute()           (registry.py: FEATURES table = part, Make/Clear buttons, hook)
       rig_settings.sync()                             (panel shows the character the button works on)
  -> @character.transaction                            (holds the rig's keys/properties; on an exception: roll back,
                                                        log once, report; nested buttons raise to the outer one)
  -> execute(): writes keys through keyops.Writer       (ledger per action slot: which frames this feature owns and
                                                        which user keys it covered; Clear gives them back exactly)
  -> FINISHED and not character.failed()
  -> results.made(context, WALK)                         (rig["ky_made"]: what was made, with which settings: the
                                                        section header and the lit "Update ..." button read it)
  -> secondary.refresh_after_motion()                   (after Walk/Dance/Idle/Ragdoll: bake hair & cloth and chest
                                                        again with their last settings, as a job; Activity says so)
```

Clear mirrors it: `@registry.after_clear` -> `keyops` `clear_owned` (only the feature's own keys go, the covered
user keys come back) -> `results.cleared()` -> `secondary.refresh_after_clear()`.

## Jobs (long work)

`jobs.py`: a long bake is a generator that yields once per small step (one frame); one modal timer operator
(`kyoushvi.run_job`) runs it a little per tick so Blender keeps drawing, shows progress in the status bar, and Esc
stops it. Nothing is written until the generator returns; then `commit(context, value)` writes the keys (through
`keyops`) and pushes one undo step named after the job. Templates and the hair re-bake run as jobs.

## Character transaction

`character.py`: `current(context)` is the character buttons act on (picked, else active, else first). Every Make /
Update / Clear runs inside `character.transaction()`: a failure puts back what the button changed, writes one red
Activity line and records nothing in `results`. `character.failed(operator)` lets a button flag a soft failure.

## Per-rig settings

`rig_settings.py`: panel values are scene properties declared as proxies; each rig keeps its own copy in
`rig.ky_settings`. Picking another character stores the shown values on the old rig and loads the new rig's
values, so one character's panel never lights another's Update. `results.settings()` reads through
`rig_settings.view()`.

## Where data lives

- On the rig: `ky_made` (results), `ky_settings` (per-rig values and schema version), face sliders `kyf_*` on the
  `head` pose bone, hand sliders `kyh_*` on `hand_fk.L/R`.
- On the action, per slot: the `keyops` ledger. Spring and Dance are layers (NLA, COMBINE) over the rig's own keys.
- On the scene: Next card marks, render epoch, Setup Report (`ky_setup_report`).
