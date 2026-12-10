# L-ia2 handoff: U-02 (B3 sidebar, D-7 = B3)

Branch `ky/L-ia2` (worktree `E:\Keshii\Dev\wt\L-ia2`). Spec: `docs/kyoushvi/specs/U-02.md`. Not merged.

## Done (files, commits)
- `a4ae874` wip (Gemini, verified here): 5 task tabs `Character | Body | Face | Polish | Shot`, Reference popover
  and Auto play in the top bar, D-4 merges/hides, one main button + More everywhere.
  Files: `setup_wizard/kyoushvi/animate_ui.py`, `animate_sections.py` (lane-owned), `ae_curve.py` (2 lines:
  Easing on the Polish tab, `bl_order = 42`), `tools/kyoushvi/windowed/common.py` + `probe_ui.py` (5 tabs),
  `tools/kyoushvi/qa/x_03_sidebar.py` + `tools/kyoushvi/bench/measure.py` (new tab names), the UI tests below,
  new `tests/kyoushvi/u_02_ia_blender.py`, spec `U-02.md`.
- `fe70f5e`: old .blend files: `_migrate_tabs` (registered with `migrate.add_step`) reads Scene.ky_tab 0..3 from
  Blender 5 system properties and maps 0/1/2/3 -> CHARACTER/BODY/SHOT/SHOT.
- `230a017` wip (Opus): Scene.ky_tab accepts the old names ANIMATE/RENDER (scripts); r4 check fix.
- `c4503cd`: U02-11 truncation check fits whole rows (Blender's proportional shrink), splits grid_flow by its
  columns, covers the top bar on all 5 tabs; U02-11a self-test on an overfull row.
- `b9a3c8f`: spec numbers filled in, this handoff; then the fast-tier result.

## Measured (before = main 56baca7, after = ky/L-ia2)
| What | Target | Before | After |
|---|---|---|---|
| Tabs | 5 B3 tabs | 4 | 5 (+ Reference popover) |
| Sections per tab | <= 5 | 9 on Animate | 3/4/2/3/3 |
| Default-open controls per tab | <= 12 | ~32 on Animate | 2/5/8/12/8 |
| Controls per section before More | <= 12 | > 20 (Face, Hands, Library) | all <= 12, max 10 |
| Main buttons per section | <= 1 | 2 in Render | all <= 1 |
| ky_* props drawn in > 1 panel | 0 | >= 1 (ky_every_frame_keys in 3) | 0 of 90 |
| Clicks, 5 common jobs | <= 21 | 26 | 21 (2+2+3+13+1) |
| Truncated labels at 280 px | 0 | not measured | 0 headless (tightest: Polish Feel row, 7 px spare); windowed Changli P0-06 19/19 PASS, 5 captures checked by eye: 0 ellipsis |
| Old 4-tab files | same section | none | 0/1/2/3 -> CHARACTER/BODY/SHOT/SHOT, idempotent |

Tests: `u_02_ia_blender.py` 23/23 PASS. Related UI tests green: r4_mouth, f2_10, f3_4, fix_ui, q_02, q_17,
s1_40, p0_08 x2 (9/9); the 22 wip-touched items were green in the 30 Nov run except r4 (fixed in 230a017).
Full fast tier: GREEN, 144/144 (see "Fast tier"). Ruff clean.

## Changed checks in existing UI tests (before / after / why)
Check counts per file are unchanged (r2 142, f1_4 29, s1_95 39, q16 48, r4 34, ...). All behaviour checks kept;
only where the layout moved. Why, for all: D-7 = B3 splits Animate into Body/Face/Polish, folds Render into
Shot, moves Setup/Shot options into More; D-4 merges; UX-05 one home per property.
- f1_4: "R2 four tabs" -> "five B3 tabs" (len(TABS) == 5). "K4 Setup options, Look, Shot options, Render several
  formats start closed" (4) -> "Look, Batch formats, Activity start closed" (3; Setup/Shot options are More folds
  now, Activity is closed in B3). "R2 Performance options is a popover" -> also Reference is a HEADER popover and
  AnimateReference is gone. "Character tab: Character + Setup options + Activity" -> Character + Activity.
  "Animate/Shot/Render show only the card" -> Body/Face/Polish/Shot. "Animate shows its 9 sections, Easing last"
  + "each other tab ..." -> "each of the 5 tabs shows its own <= 5 sections" + "Polish ends with Easing".
- r2_ux: A4 Activity starts open -> starts closed (B3 captures). H2 one popover -> Reference + Fast preview.
  H3 4 icons/labels -> 5. H4 the closed-tab click opens RENDER -> POLISH. S1 "Animate has 9 sections / only on
  Animate / only Motion open" -> "Body, Face, Polish hold the 9 sections / not on Character / B3 open set (Motion,
  Expressions & eyes, Lipsync, Make it alive, Hair & cloth)". E2 per task tab. D1 Make-verb list adds
  "Ragdoll (Beta)" and "Lipsync". D4 Chest toggle once in Motion -> once in Hair & cloth; motion kinds show no
  duplicate. D7 Make Chest / Make Sway -> Make Hair & Cloth; Make/Clear Breeze + Make Chest Only in More. W2 Bones
  + two Feel rows -> Feel on 1 row before More, Bones + Cloth feel in More. U1 Update Spring -> Update Hair & Cloth.
  C2/C3 Setup options section -> Character > More; Apply shader only when the choice differs. T0/T2/T3/T5/T8 Shot
  options / Render tab -> Shot > More and a Render section on the Shot tab: one main button Render Video, Preview
  Video (50%), Render Image in More; save-first note in Render > More. T5 "Render several formats" -> "Batch
  formats".
- s1_95: A2/A3 loop over 4 tabs -> 5 tabs. B4 Lipsync guard panel AnimateFace -> AnimateLipsync. B4 Reference guard
  AnimateReference -> ReferencePopover.
- b24: "Hair feel and Cloth feel both before More" -> "Feel: row before More, the other part's feel in More".
- q_06 W4: ky_every_frame_keys drawn in 3 panels -> exactly 1 (Hair & cloth > More; it still drives Spring, Copy,
  Ragdoll).
- q16: the fake layout opens More; the 8 expressions are counted as a set (Neutral is also in the quick row).
- r4: the fake layout opens More (mouth shapes live in Expressions & eyes > More); "the shape on this frame is
  lit" filters the lit list to the 11 shape buttons (the quick expression row also lights Neutral).
- s1_70, r3_lyrics: helper calls draw_lipsync (its own section) with More open (vocal/Sound row is in More).
- u_01: D-7 guard "keeps its 4 original tabs" -> "uses the 5 B3 tabs".
- x_03_sidebar_cache C4c: bake_spring "Update Spring" -> make_hair_cloth "Update Hair & Cloth"; setup tab
  ANIMATE -> BODY (x_03_drawcost too). p0_06 (blender + unittest): 4 -> 5 tabs, sections per new tab.

## Wiring for the integrator (files this lane does not own)
- `__init__.py` part lists: nothing (the new classes register through the animate_ui / animate_sections lists).
- STATUS.md row: `| U-02 | Sidebar B3: 5 tab tugas (Character, Body, Face, Polish, Shot) + Reference di bar atas | built | u_02_ia_blender 23/23; 2/5/8/12/8 kontrol default; 21 klik; 0 terpotong di 280 px |`
- UNTUK-KYOUSHVI.md: the lines under "Untuk Kyoushvi" below.
- CLAUDE.md test note: `u_02_ia_blender.py (U-02): B3 tabs, <= 12 controls per tab/section before More, one home per ky_* prop, row-fit truncation at 280 px, 21 clicks, old 4-tab files; about 1 min.`

## Tests to run with the harness
`python tools\kyoushvi\run_all.py --tier fast --jobs 1` (harness on), and the windowed probe
`python tools\kyoushvi\windowed\runner.py --cases WUTHERING_WAVES --skip-fps --out <temp dir>` (pass --out: the
default writes into test-runs).

## Fast tier
`run_all.py --tier fast --skip-harness --jobs 1` at b9a3c8f: GREEN in 2465 s, 144 passed, 0 failed, 0 timed out, 10 skipped (harness); expected red 39 checks in 5 known findings (ENG-01, MOTION-04, PERF-12, RELIABILITY-08, SECONDARY-04), none from this lane.

## Untuk Kyoushvi (coba di Blender)
1. Restart Blender, buka file lama: tab yang tersimpan terbuka di tab baru yang berisi section yang sama.
2. Pilih karakter -> Body -> Make Walk. Polish -> Make Magic, lalu Make Hair & Cloth.
3. Face -> tombol folder Lyrics + Make Lipsync. Shot -> Make Shot Ready, lalu Render Video / Preview Video (50%).
4. Ikon Reference di bar atas (sebelah gear) membuka video referensi dari tab mana pun.
5. Lebarkan/sempitkan sidebar ke ~280 px: tidak ada tulisan yang terpotong "...".

## Questions for Kyoushvi (default taken)
1. Feel row: the mockup says Natural/Soft/Bouncy/Stiff; the real presets are Hair/Cloth/Soft/Stiff/Calm (B-24).
   Default: keep the real names (renaming is a sway_spring change, not U-02).
2. Laptop Safe: the mockup draws a checkbox; the real one is a toggle button (an operator). Default: keep it.

## Left
- Kyoushvi's own look in Blender (status stays `built` until he says accepted).
