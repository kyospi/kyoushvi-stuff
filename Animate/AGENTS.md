# AGENTS.md — Animate (Blender add-on by Kyoushvi)

For any coding agent working in this repo (Antigravity / Gemini, Claude, others). `CLAUDE.md` holds the same project
in Indonesian. Per-feature test notes and traps: `docs/kyoushvi/GOTCHAS.md` (read only the part of the module you
touch: `grep -n "<module>" docs/kyoushvi/GOTCHAS.md`). How the code flows: `docs/kyoushvi/ARCHITECTURE.md`.
The current position and work queue: `E:\Keshii\Dev\HANDOFF.md` (outside the repo). Read it first.

## Who and what
- Owner: **Kyoushvi**. Beginner in Blender, experienced in After Effects. Makes short videos of gacha characters
  (Wuthering Waves, Neverness to Everness (NTE), Arknights Endfield, later Silver Palace).
- Product: **Animate**, a Blender 5.2 add-on for setting up and animating gacha characters, simpler and steadier than
  the upstream it forks: `PaoloESAN/gacha-setup` (GPL-3.0). Keep the original authors' credit.
- Talk to Kyoushvi in **Indonesian**, short and plain. The add-on's UI, code, comments, tests and commits are in
  **English**.

## Hard rules (never break; stop and ask Kyoushvi instead)
1. **Never push.** The repo is local only: there is no `origin`; `upstream` is fetch-only. No GitHub, no cloud runs.
2. **Never save Kyoushvi's own .blend files** (anything under `E:\Keshii\Ngedit\`, e.g.
   `...\Edit\2026\NOVEMBER\13\13.blend`). Open them only read-only in background Blender
   (`blender --background --factory-startup --python script.py`), never `save_mainfile` on them.
3. **Never put game assets or font files in the repo** (`E:\Keshii\Ngedit\3D Asset\`, rips, .ttf).
4. **Ask before any download** or new dependency.
5. **Do not touch the Blender Kyoushvi is using** (no live-Blender MCP, no window control). Work headless.
6. Do not delete Kyoushvi's files, branches with unmerged work, or worktrees with uncommitted changes.
7. No new `except: pass`: failures are collected and shown to the user (report / Activity panel).
8. Stop and ask (in Indonesian, with a recommendation) only when: a taste/product decision cannot be guessed from the
   PRD, an asset is missing, an action is risky or hard to undo, or a test still fails after 3 different approaches.
   Otherwise keep going: write open questions in `docs/kyoushvi/UNTUK-KYOUSHVI.md` and take the most sensible default.

## Environment
- Windows 11. Laptop i5-11400H, RTX 3050 **4 GB VRAM**, 32 GB RAM: think about viewport speed.
- Blender: `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` (5.2 is the target; no code for < 4.1).
- The add-on is installed as a **junction**: `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons\setup_wizard`
  → `<repo>\setup_wizard`. Kyoushvi's Blender runs whatever is in this checkout after a restart: keep `kyoushvi/main`
  working at every commit.
- Test assets: `E:\Keshii\Ngedit\3D Asset\`. Test harness (setup results of real characters):
  `E:\Keshii\Dev\test-runs\` (`run_tests.py`; `runs2\` holds extra characters incl. `NTE_ELYMS`).
- PowerShell 5 breaks non-ASCII text in `Get-Content`/`Set-Content` without `-Encoding UTF8`: edit files with the
  editor tools or Python, not PowerShell pipelines.

## Code rules
1. New features go in `setup_wizard/kyoushvi/` (keeps upstream merges easy). Touch upstream files only for a bug fix
   or a small hook.
2. Prefer data APIs (`pose.bones`, `data.*`, `edit_bones`) over `bpy.ops` + `mode_set`.
3. Every operator has a `bl_description` saying in plain words **what happens** (beginner users).
4. New folders/files inside the add-on folder: through `setup_wizard.kyoushvi.paths.ensure_dir()` (junction issue).
5. Anything that writes keyframes goes through the key ledger `kyoushvi/keyops.py` (feature names, `Writer`,
   `displace`, `clear_owned`): Clear must give the user's keys back exactly.
6. F-curves only through `kyoushvi/anim_utils.action_fcurves()` (layered actions in Blender 4.4+).
7. Per-character settings: `kyoushvi/rig_settings.py` proxies. Long bakes: `kyoushvi/jobs.py` (progress, Esc).
8. Face sliders `kyf_*` live on the `head` pose bone, hand sliders `kyh_*` on `hand_fk.L/R` (not on the rig object).
9. Ideas from closed/paid add-ons: concept only, write own code. GPL headers stay.
10. Line length 120 (ruff, `pyproject.toml`).

## Tests (run them; never claim a fix without the output)
- One command: `python tools/kyoushvi/run_all.py --tier fast --skip-harness` (measured 27 Nov 2026 at `30f0226`, `--jobs 1`: 69 min for 122 items; with the harness, as in the merge gate: about 58 min
  plus 8 min for the 11 render items under the GPU lock, up to 2.5 h on a busy laptop; summary in
  `tools/kyoushvi/out/summary.json`, exit 0 = green). Only some: `--only "q_1*"` (repeatable), `--list`.
  Without `--skip-harness` the real characters from `test-runs` are included (slower).
- Single Blender test: `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup
  --python-exit-code 1 --python tests\kyoushvi\<name>_blender.py`. Tests print `PASS ...` / `FAIL ...` lines.
- Lint: `C:\Users\Raid\AppData\Local\Microsoft\WinGet\Links\uv.EXE tool run --offline ruff check --no-cache
  --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`.
- Known failing checks are registered with an audit finding in `tools/kyoushvi/qa/expected_red.json` (XFAIL). Add an
  entry only with a real reason in `why`; a check that starts passing must have its entry removed (XPASS = red).
- `docs/kyoushvi/STATUS.md` is checked by `python -m unittest tests/kyoushvi/p0_12_status_test.py` (row counts,
  every bug in a row). Run it after editing STATUS.md or BUGS.md.
- New feature = new headless test `tests/kyoushvi/<id>_<name>_blender.py` that fails before the fix (TDD).

## Documents (source of truth)
- `docs/kyoushvi/PRD.md`: scope and priorities (bump its version when decisions change). Read it when needed; it is
  not included in any always-loaded file.
- `docs/kyoushvi/GOTCHAS.md`: test notes and traps per feature (new notes go there). `docs/kyoushvi/ARCHITECTURE.md`:
  modules and how a Make button flows. `docs/kyoushvi/PANDUAN.md`: the user guide (Indonesian, UI labels in English,
  checked by `tests/kyoushvi/e_04_docs_test.py`). `docs/kyoushvi/GLOSSARY.md`: one word per concept.
- `docs/kyoushvi/STATUS.md`: **the only place for feature status** (`built`, `in trial`, `failed B-xx`,
  `fixed, awaiting re-check`, `accepted` (only from Kyoushvi's own message), `cut`).
- `docs/kyoushvi/ROADMAP-10.md`: phases and rows (Q-xx, S1-xx, P0-xx). `docs/kyoushvi/AUDIT-10*`: audit findings.
- `docs/kyoushvi/BUGS.md`: bugs B-xx with evidence. `docs/kyoushvi/specs/<ID>.md`: mini-spec per feature (write it
  before building: user flow click by click, measurable criteria, the test).
- `docs/kyoushvi/UNTUK-KYOUSHVI.md`: what Kyoushvi should try (Indonesian, short, click by click).

## Git workflow
- Main branch `kyoushvi/main` in `E:\Keshii\Dev\gacha-setup-kyoushvi`. Lanes work in their own worktree
  `E:\Keshii\Dev\wt\<lane>` on branch `ky/<lane>` and never touch the main checkout.
- Small commits per working step. Conventional style: `feat(area): ...`, `fix(area): ...`, `test(...)`, `docs(...)`;
  the body says why, with the measured numbers. End with the trailer `Assisted-by: Gemini 4 Neon (Antigravity)`.
- Merges into `kyoushvi/main`: one at a time, by one integrator. Merge main into the lane, run the gate on that one
  clean HEAD (fast tier with harness + lint: no new red against main at the same time), then `git merge --ff-only
  ky/<lane>` (`tools/kyoushvi/pre_merge.ps1 ky/<lane> -Merge` refuses while ruff or a load-sensitive timing check is
  red; see `E:\Keshii\Dev\HANDOFF.md` section 4); update STATUS.md (row + history line),
  UNTUK-KYOUSHVI.md (what to try) and the test notes in `docs/kyoushvi/GOTCHAS.md` in the merge.
- In the main checkout never `git add -A` or `git stash` blindly: check `git status` first; other work may be there.
