# L-ui2 handoff (ROADMAP-10 U-08, U-09)

Branch `ky/L-ui2` (from `ky/fase4-b2` @ `4305a68`), worktree `E:\Keshii\Dev\wt\L-ui2`. Not merged, not pushed.

## Done

| Commit | What |
|---|---|
| `930f338` | `ui_style.py` (ICONS 38 concepts, STALE_ICON, SPLIT), `u_09_style_blender.py` (red: 7 FAIL), specs U-08/U-09 |
| `5e42aa7` | U-09 code: `animate_sections.py` reads `ui_style` (ICONS, Update = FILE_REFRESH pressed, SPLIT), `animate_ui.py` tab icons |
| `09eee0b` | test edits (D-run-1): r2_ux U1/B4, q16, s1_70 panel expect Update not red |
| `a595f17` | U-08: `render_output.py` (new), Render section wiring in `animate_ui.py`, `u_08_render_output_blender.py` |
| `01a494e` | test edits (D-run-1): r2_ux T0, u_02_ia U02-18, x_03_sidebar_cache C4c/C4g |
| `a0bf143` | GLOSSARY rows: Render Image, Open Folder, Play, Save .blend now |
| `ecf39cd` | `docs/kyoushvi/ui/U-09/before_*.png`, `after_*.png` (5 tabs, windowed 280 px) |

## Measured (before = `4305a68`, after = `ky/L-ui2`)

| Row | Metric | Target | Before | After |
|---|---|---|---|---|
| U-08 | still on disk after Render Image | file exists, valid PNG | none (render.render, no save) | `renders/still_0007.png` PNG; JPEG output -> `.jpg` |
| U-08 | render settings changed by Render Image | 0 of 26 | - | 0 of 26 |
| U-08 | Open Folder / Play reach the OS with the last output | both | no buttons | Explorer `/select,` file; `os.startfile(file)`; newer video wins |
| U-08 | "Save .blend now" | shown when unsaved/dirty, hidden when clean | error line only | shown / hidden as specified |
| U-08 | `u_08_render_output_blender.py` | 0 FAIL | 1 FAIL (U08-0, module missing) | 23 PASS, 0 FAIL |
| U-09 | icons shared by two concepts (sections + Motion + tabs) | 0 | 2 (SHADERFX, POSE_HLT) | 0 (map: 38 concepts, 0 shared) |
| U-09 | rows drawing a stale Update in alert red | 0 | 5 sites | 0 |
| U-09 | split factors written as numbers in sections | 0 | 4 | 0 |
| U-09 | `u_09_style_blender.py` | 0 FAIL | 7 FAIL | 0 FAIL |
| U-09 | windowed P0-06 (Changli, 280 px) | green | 19 PASS | 19 PASS |

## Changed existing tests (DECISIONS D-run-1)

| File | Check | Before | Now | Why |
|---|---|---|---|---|
| `r2_ux_blender.py` | U1 after a setting changes the button says Update Walk and lights up | `(text, alert) == ("Update Walk", True)` | `(text, alert, icon) == ("Update Walk", False, "FILE_REFRESH")` | U-09/UX-17: stale result = refresh icon, not red |
| `r2_ux_blender.py` | U1 Hair & cloth lights up Update Hair & Cloth after its preset changes | `("Update Hair & Cloth", True)` | `("Update Hair & Cloth", False, "FILE_REFRESH")` | same |
| `r2_ux_blender.py` | B4 after clear_hair_cloth / clear_chest ... lights up Update Dance | after `== [("Update Dance", True)]` | after `== [("Update Dance", False, "FILE_REFRESH")]` | same |
| `r2_ux_blender.py` | T0 in an unsaved file Render > More says to save the .blend first | `"Image: shown in a window" in said_more` | `"Image: saved as still_####.png" in said_more` | U-08: Render Image saves the still |
| `q16_face_semantic_blender.py` | Q16 Expressions & eyes (with More) draws ... Make/Update Eyes and Clear Eyes | `("kyoushvi.make_eyes", "Update Eyes", depress False, alert True)` | `(..., "Update Eyes", depress True, alert False)` | U-09: stale = pressed, not red |
| `s1_70_lipsync_panel_blender.py` | S1-70 panel: changed settings turn the button into ... Update Lipsync (label renamed: "a red" -> "(refresh icon, not red: U-09)") | `[("Update Lipsync", True)]` | `[("Update Lipsync", False)]` (its fake records no icon; u_09 checks the icon) | U-09 |
| `u_02_ia_blender.py` | U02-18 B3 Render has Render Video (main) + Preview Video (50%) before More, Render Image under More | Render Image = `render.render` (animation False) in More | Render Image = `kyoushvi.render_image` text "Render Image" in More; neither id before More | U-08 |
| `x_03_sidebar_cache_blender.py` | C4c / C4g ... lights Update Hair & Cloth / Update Dance immediately | `btn[4] is True` (alert) | `(icon, alert, depress) == ("FILE_REFRESH", False, True)`; cache-miss part unchanged | U-09 |

No data-safety check was touched. No `expected_red.json` entry added or removed.

## Wiring for the integrator

- **Lane conflict to decide:** the brief lists `animate_sections.py` among this lane's files but step 4 calls it
  integrator-owned. I edited it in one small commit (`5e42aa7`, about 25 lines: import `ui_style`,
  `ICONS = ui_style.ICONS`, MOTION icons, `main_button` without `row.alert`, four Update rows, four
  `split(factor=ui_style.SPLIT ...)`). Keep it, or drop `5e42aa7` and apply those exact lines from `git show 5e42aa7`.
- `render_output` is registered from `animate_ui.register()` (like `next_step`): no line needed in `__init__.py`.
  If the integrator wants it listed for reload/unregister/titles, add `"render_output": "Render output"` to `TITLES`.
- STATUS.md rows (integrator): `U-08 | built | ky/L-ui2 a595f17 | u_08_render_output_blender.py 23/23` and
  `U-09 | built | ky/L-ui2 5e42aa7 | u_09_style_blender.py 0 FAIL, screenshots docs/kyoushvi/ui/U-09`.
- CLAUDE.md test lines: `u_08_render_output_blender.py` (Cycles CPU 32 px, no GPU lock; OS calls through
  `render_output._startfile/_popen`; background Blender never sets `is_dirty`, the test uses `render_output._is_dirty`)
  and `u_09_style_blender.py` (ICONS unique, 0 red Update rows, 0 split literals; reads the source of
  `animate_sections.py`).

## Known reds / left

- Fast tier `--tier fast --skip-harness --jobs 1` on `e2a565a` (ruff separately: clean), run as 19 `--only` batches
  because one tool call is capped at 10 min: **151 pass, 0 fail, 0 timeout, 0 XPASS**, 10 skipped by design
  (8 harness-only, 2 variants), 39 expected-red checks (the same as the baseline). Logs and per-batch summaries:
  `E:\Keshii\Dev\wt\_logs\L-ui2\fast\` (`s0.json`..`s18.json`). Harness items and the merge gate are the
  integrator's run.
- Not in this lane (other files): Look header and Laptop Safe both use `SHADING_RENDERED` (animate_ui; not a section
  concept, left as is), activity WARNING and ERROR share `ERROR` (activity.py, r2_ux pins it), `shader_settings.py`
  uses its own split 0.24, song.py's reference-sound row still shows `FILE_MOVIE` (Reference section is now
  `IMAGE_REFERENCE`; Play uses `FILE_MOVIE`).
- Screenshots show the default state (Make, not Update): the Update look is checked headless (U09-6, r2_ux U1).
- Logo size unchanged (Kyoushvi's call).

## Untuk Kyoushvi (coba di Blender)

1. Tab **Shot** > **Render**: file belum disimpan -> ada tombol **Save .blend now** di atas Render Video. Klik, simpan.
2. `More` > **Render Image**: jendela gambar muncul seperti biasa, dan gambar langsung ada di folder video
   (`renders\still_<frame>.png`). Tidak perlu Save As lagi.
3. Di bawah Preview Video muncul **Open Folder** (Explorer terbuka, file terpilih) dan **Play** (file dibuka di
   pemutar Windows). Setelah Render Video, keduanya memakai video (yang paling baru).
4. Ubah gaya Walk setelah Make Walk: tombol jadi **Update Walk** dengan ikon panah melingkar dan tampak tertekan,
   tidak merah lagi. Ikon tab Polish, Poses & library, dan Hands berganti (lihat `docs\kyoushvi\ui\U-09\`).
