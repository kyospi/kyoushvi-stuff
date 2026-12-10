# L-profile handoff (ROADMAP-10 E-02, audit ENG-03)

Branch `ky/L-profile` (from `ky/fase4-b3` at c28f2b0). Not merged, not pushed.

## Done
| Commit | What |
|---|---|
| e40d41a | `readiness.py` (new), `character_profile.readiness()`, `setup_report.with_readiness` / `readiness_lines` + Readiness section in `format_text`, `tests/kyoushvi/e_02_readiness_blender.py`, snapshots `tests/kyoushvi/e_02_snapshots/*.json` (8 characters, taken before any table moved) |
| ce05ff4 | 28 name tables moved into `character_profile.py` (+ CHEST_BONES); modules keep their old names as aliases. `tests/kyoushvi/e_02_profile_test.py` (grep with explicit allow list) |
| 13791c4 | `hooks.finish_setup`: the readiness of the new rigs goes into the stored Setup Report |
| 8f460cf | spec `docs/kyoushvi/specs/E-02.md` |

Modules touched (tables only, aliases): face_sliders, lipsync, mouth_shapes, magic, copy_motion, motion_import,
chest_bounce (the two `breast.L/R` literals became `character_profile.CHEST_BONES`), physics_bones, eye_gaze,
sway_spring. face_semantic.py has no name table (control ids only): unchanged. hooks.py: one call (4 lines).
magic.py, copy_motion.py, motion_import.py, sway_spring.py were not in the lane's file list but hold the tables the
audit names (magic.py:37 BLINK_KEYS, copy_motion.py:40 BLINKS, sway_spring.py:68 and :438): only the table lines
changed into aliases plus one import.

## Measured (before -> after)
- Grep (string constants outside docstrings holding a marker name, allow list applied): 86 hits in 10 modules at
  e40d41a -> 0.
- 28 moved tables compared with the originals at e40d41a: 0 different (regex pattern + flags).
- Readiness facts of Changli, Yvonne, Nanally, Mint, Laevatain, Elyms, Carlotta, Jinhsi: equal to the snapshots
  taken before the move (harness run 15/15 PASS).
- Readiness on the harness: 7 of 8 characters have no red flag; Changli has one: `ORG-EyeEffectCase` and
  `ORG-EyeEffectCase2` sit in Hair (Spring leaves them out through NOT_SWINGING, so no wrong motion today, but the
  flag shows the B-15 kind of mis-filing).
- e_02_readiness_blender.py synthetic part: 9/9 PASS; with hooks.py reverted 7/9 (the two hook checks FAIL).

## Wiring for the integrator
- No part list or panel line is needed: the readiness shows in the existing Setup Report (pop-up and Text Editor).
- `setup_report.json` of the harness: `tools/kyoushvi/harness/run_tests.py` builds the report outside Blender, so it
  cannot hold the readiness without a Blender step (shared tool, not edited). Suggested lines for the integrator, in
  `tools/kyoushvi/harness/inspect_result.py` after the result .blend is open (it already runs in Blender):
  ```python
  from setup_wizard.kyoushvi import character, readiness
  summary["readiness"] = [readiness.report_for(bpy.context.scene, rig) for rig in character.all_rigs(bpy.context.scene)]
  ```
  and in `run_tests.py` after inspect.json is read: `report["readiness"] = inspect_summary.get("readiness", [])`,
  then write `setup_report.json` / `setup_report.txt` again (format_text prints the Readiness section).
- CLAUDE.md / AGENTS.md test note (one line): `e_02_profile_test.py` (unit) fails when a module keeps a bone or
  shape key name list outside character_profile.py; `e_02_readiness_blender.py` snapshots the picks per harness
  character (R502_SKIP_HARNESS=1 = synthetic only; `-- --write` rewrites the snapshots after an intended change).
- STATUS.md row E-02: built.

## Tests to run with the harness
`"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1
--python tests\kyoushvi\e_02_readiness_blender.py` (about 2 min, opens the 8 result .blend read-only).

## Known reds
`python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1` at 13791c4: RED in 2885 s, 154 passed,
2 failed, 0 timed out, 10 skipped; expected red 39 checks in 5 findings (unchanged). Both reds are not from this
lane: `f2_10_hand_sliders_blender.py` ("sliders made by an older version show Update Hand Sliders ...") and
`q_17_hands_blender.py` ("the Hands section (animate_sections.draw_hands) draws it, once, as a plain button") both
see the new "Upgrade this file" button of commit eafff79 (U-05/U-07 panel wiring) in the Hands box. Both FAIL the
same way on the base commit c28f2b0 (git archive of c28f2b0, run on its own: F2.10 30 checks 1 failed, Q-17 35
checks 1 failed). This lane touches no hand or panel code. Ruff clean.

## Existing tests changed / expected_red entries removed
None.

## Untuk Kyoushvi (coba di Blender)
1. Restart Blender, lalu Set Up Character seperti biasa (misalnya Changli).
2. Setelah selesai, buka Setup Report (pop-up, atau Text Editor > "Animate Setup Report"). Di bawah ada
   "Readiness: Changli" dengan satu baris per fitur: wajah, mulut, kedip, dada, rambut, kain, jari, mata.
3. `[ok]` = ketemu, `[--]` = tidak ada tapi wajar (misal tidak ada tulang dada), `[!!]` = tanda merah: fitur itu
   tidak akan jalan atau salah tulang. Di Changli muncul satu `[!!]`: tulang efek mata ada di koleksi Hair.
4. Kalau ada karakter baru yang hasilnya aneh (rambut tidak bergerak, mulut diam), lihat dulu daftar ini.

## Left
- The harness `setup_report.json` wiring above (shared tool, integrator).
- Material-name tables (look.py `_EYE_MATERIAL`, shader_choice.py `_PMX_PARTS`, sway_spring.py `_FACE_MATERIAL`)
  and the VMD standard skeleton in motion_import.py stay where they are, on the test's allow list with a reason:
  they are not character bone or shape key names. Move them in a later row if wanted.
- Panel UI (animate_sections.py) does not show the readiness as its own box; it is in the Setup Report only.
