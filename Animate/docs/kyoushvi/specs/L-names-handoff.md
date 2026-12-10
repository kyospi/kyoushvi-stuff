# L-names handoff: U-04 human names + glossary (UX-11, UX-13)

Branch `ky/L-names` (from `ky/fase4-b1` @ `cb48875`), worktree `E:\Keshii\Dev\wt\L-names`. Not merged, not pushed.
Spec: `docs/kyoushvi/specs/U-04.md`. Agent: Claude Code (Opus 5.5); commit trailer says so (the brief's Gemini
trailer would have been wrong).

## Done (commits)

| Commit | What |
|---|---|
| `2eb4ed7` | `character_profile.py`: display-name rule (typed > plain stamped name > setup folder > per-game model rule > rig name) and `face_labels()`; unit test `u_04_names_test.py`; data `tests/kyoushvi/data/u_04_names.json` (names only, from the harness) |
| `2e59c21` | wiring: `character.display_name` (picker, Activity, Copy Motion, shader notice, setup line in `hooks.py`), `Object.ky_name` editable on the card (`animate_ui.py`), face slider list labels + search (`face_sliders.py`), `face_semantic.slider_labels` |
| `57a40c4` | labels only: Make/Clear Breeze, dance style Lean, Make/Clear Dance, Dance Style, Feel = Lively / Heavy / Floaty / Stiff / Calm |
| `6c72f79` | `test(r2_ux)`: M1 header text `Spring Calm/Hair` -> `Spring Calm/Lively` (table below) |
| `613be80` | `GLOSSARY.md` (32 terms), `tools/kyoushvi/qa/u_04_rna.py`, `u_04_names_blender.py`, frozen identifiers `tests/kyoushvi/data/u_04_rna_identifiers.json`; `slider_labels` keeps the first control for a shared key |
| (this commit) | spec `U-04.md`, this handoff |

## Measured (before -> after)

- Face sliders with a plain label (slider list): 0 % -> Changli 94/108 (87 %), Yvonne 232/235 (99 %), Nanally 163/177
  (92 %); all three 489/520 (94 %); target >= 80 %. Measured in Blender on the harness files (read-only).
- Display name on the 8 harness characters: 5/8 -> 8/8 (from the model name alone, and with the setup folder).
- Identifiers: 107/107 operators, 149/149 `ky_*` properties, 30/30 enums (same item order) kept; 1 property added
  (`Object.ky_name`, get/set, stores `rig["ky_display_name"]`).
- `u_04_names_blender.py` on the old code: 5 FAIL + crash; now 21/21 + harness 3/3. `u_04_names_test.py` 10/10.
- U-02 row fit: the Feel row is now the tightest row at 280 px (2.8 px spare, was 7 px). `Natural`/`Bouncy` did not
  fit (U02-11 red), hence Lively/Heavy (see spec section 1).

## Tests run (all `--jobs 1`, `--skip-harness` unless named)

- `u_04_names_test.py` 10/10; `u_04_names_blender.py` 21/21 + harness 3/3 (with harness).
- `u_02_ia_blender.py` 23/23, `r2_ux_blender.py` 162/162, `b24_hair_calm_blender.py` 9/9.
- Fast tier, `--skip-harness --jobs 1`, in chunks (one 10-minute call cannot hold the whole tier on this shared
  laptop): lint (ruff) + every unit test + blender `b*`..`p0_13*` 66/66 PASS; `p0_invariants*` + `q1*` + `q2*` 7/7;
  `q_0*` 7/7 + `q_06_thin` (re-run) PASS; `q_06_wiring`, `q_10`..`q_13`, `q_17`, `q_2*` 11/11; `r*` + `u_0*` 15/15;
  `s1_0*` + `s1_1*` 7/7; `s1_[2-9]*` 17/17; `x*` + `f3*` + `nte*` 15/15. 0 FAIL, 0 XPASS.

## Changed existing test (D-run-1 table)

| File | Check | Before | Now | Why |
|---|---|---|---|---|
| `tests/kyoushvi/r2_ux_blender.py` | `M1 the Hair & cloth header says what is applied and its Clear works` | `"Spring Calm/Hair" in` header text | `"Spring Calm/Lively" in` header text; chest word and enabled Clear still required | U-04/UX-13 relabels the Feel preset `HAIR` as `Lively` (identifier unchanged); the header prints the enum label |

No `expected_red.json` entry touched.

## Wiring for the integrator (exact lines; I did not edit these files)

1. `setup_wizard/kyoushvi/animate_sections.py` line ~1553 (Breeze box title, optional, to drop the retired word):
   `bbox.label(text="Breeze (live hair sway)", icon=ICONS["sway"])` -> `bbox.label(text="Breeze (live hair motion)", icon=ICONS["sway"])`
2. `setup_wizard/kyoushvi/sway_spring.py`, inside `KYOUSHVI_OT_AddSway.execute` / `KYOUSHVI_OT_RemoveSway.execute`
   (L-registry owns `execute()` bodies right now; apply after its merge): replace the report words
   `"Sway added to %d bones; the baked spring ..."` -> `"Breeze added to %d bones; the baked spring ..."`,
   `"Sway added to %d bones, on top of ..."` -> `"Breeze added to %d bones, on top of ..."`,
   `"Sway added to %d bones"` -> `"Breeze added to %d bones"`, `"Sway removed from %d bones"` -> `"Breeze removed from %d bones"`.
3. No part-list change in `kyoushvi/__init__.py`: `Object.ky_name` is registered in `animate_ui.register()`.
4. `docs/kyoushvi/STATUS.md`, U-04 row: `built` - "Readable names (picker, card editable, Activity), face slider labels
   87/99/92 % on Changli/Yvonne/Nanally, Breeze/Lean/Dance, Feel by result (Lively/Heavy/Floaty/Stiff/Calm),
   GLOSSARY.md + string-table test (ky/L-names)".
5. `docs/kyoushvi/UNTUK-KYOUSHVI.md`: add the "Untuk Kyoushvi" lines below.

## Tests to run with the harness

`blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_04_names_blender.py`
(no `R16_SKIP_HARNESS`): opens Changli, Yvonne, Nanally read-only, ~2 min.

## Known reds

None seen on this branch. Chunks killed by my own 10-minute call limit show as `exit code 143` in the run_all log;
they are not failures (re-run alone they pass: `q_06_thin` 122 checks PASS).

## Untuk Kyoushvi (coba di Blender)

- Set Up Character Changli: picker dan kartu menulis **Changli** (bukan R2T1Changlimd10011). Klik nama di kartu,
  ketik nama lain, Enter: picker ikut berubah. Kosongkan lalu Enter: kembali "Changli".
- Tab Face > Expressions & eyes > More > Face Sliders: slider bernama Blink, Wink left, Look up, Smile L, Vowel A...;
  arahkan mouse untuk melihat nama shape key asli. Cari "blink" atau "e_close".
- Tab Polish > Hair & cloth: Feel sekarang `Lively | Heavy | Floaty | Stiff | Calm` (hasilnya sama seperti
  Hair/Cloth/Soft/Stiff/Calm dulu). Di More: Make Breeze / Clear Breeze. Dance: gaya Sway sekarang Lean.
- Baca `docs/kyoushvi/GLOSSARY.md`: kalau ada istilah yang terasa salah, bilang saja; nama bisa diganti tanpa
  merusak file lama.

## Left

- Report strings in `execute()` (wiring item 2). UX-13 extras outside this row: "Auto-polish" for Magic, "keyframe
  gaps", the hidden `Performance Mode` property names.
- Unknown face keys stay raw: WuWa `S_01..S_11`, `B_AH_L/R`, `M_Nutcracker`; NTE `YK_*`, `LPSmouth*`, `eye_SF` and the
  pinyin words not read with certainty (`buliang`, `diaocao`, `handi`, `yankuang`, `yaomianzi`, `zhengjing`, `zixing`).
  Kyoushvi (or a measurement like the one for `L_*`) can name them in `character_profile.FACE_WORDS`.
