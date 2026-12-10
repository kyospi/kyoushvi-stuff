# L-release handoff — E-01 release pipeline

Lane `ky/L-release` (worktree `E:\Keshii\Dev\wt\L-release`, from `ky/fase5-b6` @ `7ed6843`). Spec:
`docs/kyoushvi/specs/E-01.md`. Decisions: D-1 (private tool), D-8 (zip release + daily/dev profile split), so no
`blender_manifest.toml` / Extension. No real tag was made, the version was not bumped, nothing was pushed.

## Done

| Commit | What |
|---|---|
| `c7f63f4` | docs(e-01): spec |
| `20863a6` | test(e-01): unit tests, red before the build (0/12) |
| `303348a` | feat(release): `--changelog`, `--tag`, `--verify` in `tools/kyoushvi/release.py`; new `tools/kyoushvi/release_verify_install.py`; porcelain path fix |
| `e0db0cd` | test(e-01): `tests/kyoushvi/e_01_release_blender.py` |
| `bffb305` | docs(changelog): first generated `CHANGELOG.md` |
| `a82c727` | docs(gotchas): E-01 test notes and traps |

- `release.py --changelog [--dry-run] [--json]`: conventional commits since the last `kyoushvi-v*` tag (no tag yet:
  fork commits `HEAD ^upstream/main`, no merges), groups Fitur baru / Perbaikan / Performa / Dokumentasi, newest
  first; section `## <STATUS version> (belum ditag)` while that tag is missing, else `## Belum dirilis`; older
  sections kept (a `(belum ditag)` section whose tag now exists is retitled with the tag date). Prints the proposed
  next version (feat -> minor, fix/perf -> patch).
- `release.py --tag [--dry-run]`: local annotated tag `kyoushvi-v<version>` on HEAD, message = the CHANGELOG
  section. Refuses (exit 1) on a dirty tree (incl. untracked files), STATUS.md != bl_info, existing tag, or a
  committed CHANGELOG whose top section is not that version. Never pushes.
- `release.py --verify [--keep]`: builds the zip (P0-01), checks STATUS.md = bl_info at that commit, installs it with
  `preferences.addon_install` into a fresh temp profile (`BLENDER_USER_*`, `ANIMATE_CONFIG_DIR`; `PYTHONPATH` and
  `BLENDER_SYSTEM_SCRIPTS` dropped), then runs the checkout's P0-14 journey test staged beside the installed copy
  (so its J0 check points at the installed add-on; the P0-14 test file itself is not edited). Fails when a
  `userpref.blend` appears in the temp profile or Kyoushvi's daily `userpref.blend` mtime changes.
- Fix in P0-01 code: `uncommitted()` cut the first letter of the first file name (`git()` strips the output).

## Measured

| Check | Before | After |
|---|---|---|
| `e_01_release_test.py` | 0/12 (12 errors, functions missing) | 13/13 OK, ±4 s |
| `p0_01_build_identity_test.py` | 7/7 | 7/7 |
| `release.py --verify` (this branch, `303348a`) | no such step | exit 0 in 37 s: install 6/6 PASS in 6.1 s, journey 19 passed / 0 failed / 0 XFAIL in 27.9 s, J0 = temp profile, userpref.blend written: no, daily changed: no |
| `e_01_release_blender.py` | — | 8/8 PASS (incl. N1: wrong build id -> verify red before the journey) |
| CHANGELOG (fork point `8a18b2c`..HEAD) | none | 531 commits: feat 141, fix 76, perf 17, docs 172 listed, 125 others counted |
| ruff (tools/kyoushvi, new tests) | — | clean |

Full fast tier: see "Full run" below.

## Proposed next version (not bumped)
**0.10.0**: there are 141 `feat` commits since the fork point and no `kyoushvi-v*` tag exists. Two options for
Kyoushvi/the integrator: (a) tag the current state as `kyoushvi-v0.9.0` first (the version zips have carried since
P0-01), then bump to 0.10.0 for the next release; (b) bump straight to 0.10.0 and tag that. Recommendation: (a), so
0.9.0 zips already built match a tag.

## Wiring for the integrator (shared files, not edited here)
- `docs/kyoushvi/STATUS.md`: row E-01 `built` (or the table's equivalent), history line:
  `E-01 release pipeline: release.py --changelog / --tag (local, annotated) / --verify (clean temp profile + P0-14 journey); CHANGELOG.md generated (L-release)`.
- `docs/kyoushvi/UNTUK-KYOUSHVI.md`, add:
  `- E-01 rilis: \`python tools/kyoushvi/release.py --verify\` membuat zip lalu memasangnya di profil Blender sementara dan menjalankan tes perjalanan; hijau = zip aman dipasang di profil harian. Tag versi: \`--tag --dry-run\` dulu, lalu \`--tag\` (lokal saja).`
- `CLAUDE.md` / `AGENTS.md`: optional one line under Git: "Release: `python tools/kyoushvi/release.py --changelog`, commit, `--tag`, `--ref kyoushvi-vX.Y.Z --verify` (spec E-01)".
- No add-on code, no `setup_wizard\` change, no `expected_red.json` change, no existing test changed (the
  D-run-1 table is empty).

## Tests to run with the harness
- `python -m unittest tests/kyoushvi/e_01_release_test.py`
- `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\e_01_release_blender.py`
  (serial in run_all; builds a ±29 MB zip in TEMP, starts two Blenders, ±45 s)
- `python tools/kyoushvi/release.py --verify --out <temp folder>` (or default out `E:\Keshii\Dev\releases`).

## Known reds
- None from this lane. (The P0-14 spec still says "4 XFAIL"; today the journey runs 19/0 with 0 XFAIL.)

## Untuk Kyoushvi (coba ini)
1. Di terminal repo: `python tools/kyoushvi/release.py --changelog --dry-run` -> lihat jumlah commit dan usulan versi.
2. `python tools/kyoushvi/release.py --verify` -> tunggu ±40 detik; baris terakhir `verify GREEN` artinya zip itu
   bisa dipasang di Blender bersih dan tes perjalanan lulus di sana. Profil Blender kamu tidak disentuh.
3. Buka `CHANGELOG.md` di akar repo: daftar fitur/perbaikan sejak fork, terbaru di atas.
4. Keputusan: tag `kyoushvi-v0.9.0` untuk keadaan sekarang, lalu 0.10.0 berikutnya? (rekomendasi: ya).

## Left
- Real tag + version bump: decision above.
- Extension packaging (`blender_manifest.toml`, `extension validate`): only if D-1 changes.

## Full run
(pending)
