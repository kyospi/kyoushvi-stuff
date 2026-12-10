# L-tools: off-disk backup (P0-02), nightly full run (E-08), repo hygiene (E-05)

Lane `ky/L-tools`. No add-on code changes. Audit findings: ENG-06 (P0-02, decision D-10), ENG-04 (E-08),
ENG-16 (E-05). Scheduled tasks are **never registered by the agent**: Kyoushvi creates them himself (D-10).

## P0-02 Off-disk backup (`tools/kyoushvi/backup.ps1`)

User flow (once, by Kyoushvi):
1. Pick a folder off drive E: (OneDrive folder or an external disk), e.g. `D:\AnimateBackup`.
2. Paste the `schtasks` line from `UNTUK-KYOUSHVI.md` into a terminal: one task, daily at 21:00.
3. Any time: `powershell -NoProfile -ExecutionPolicy Bypass -File tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup -Check`
   prints the age of the newest bundle, `RED` and exit 1 when it is older than 24 h (or there is none).

What one run does:
- `git bundle create <Dest>\animate-<yyyy-MM-dd>.bundle --all` from the repo the script sits in (the main checkout
  when the task points at it; `-Repo` overrides). Written to a temp name, checked with `git bundle verify`, then
  renamed: a failed run never leaves a broken bundle under the real name. A second run on the same day replaces it.
- Mirrors `tools\kyoushvi` and `tests\kyoushvi` to `<Dest>\scripts\` and the top-level `*.py`/`*.md` of the harness
  folder `E:\Keshii\Dev\test-runs` (if present) to `<Dest>\scripts\harness\`. Never copied: `*.blend*`, `*.vmd`,
  `*.vpd`, `*.pmx`, `*.pmd`, `*.fbx`, `*.glb`, `*.gltf`, `*.vrm`, images/video/fonts, `out\`, `__pycache__`.
- Keeps the newest 14 `animate-*.bundle` files (by date in the name), deletes older ones.
- Prints `backup: newest bundle <name>, age <h> h (GREEN|RED, limit 24 h)`. Exit 0 = ok, 1 = red/failed.

Measurable criteria: a clone from a fresh bundle passes unit tests; `-Check` is red when the newest bundle is older
than 24 h; at most 14 bundles stay; no asset file types in `<Dest>`.

Test `tests/kyoushvi/p0_02_backup_test.py` (unittest, no Blender; a small temp repo built with `git archive HEAD` of
`tools/kyoushvi tests/kyoushvi docs/kyoushvi`, so the run stays fast; the real repo is measured once by hand):
- bundle created, verified, clone from it into a temp folder, `p0_09_expected_red_test` and `p0_12_status_test`
  pass in the clone;
- `-Check` with only a 30 h old bundle: exit 1 and `RED`; with a fresh one: exit 0 and `GREEN`; with none: exit 1;
- 16 dated fake bundles -> 14 left, the two oldest gone;
- planted `x.blend` / `y.vmd` in the scripts source are not copied.

Measured (1 Dec 2026, real main checkout @ 8747de4, `-Dest` in %TEMP%): bundle 243.4 MB in 2.8 s, scripts copy
3.9 MB / 234 files, 0 `.blend`/`.vmd`. `git clone` from the bundle 7.8 s (32 remote branches); all 24 unit-test files
in the clone: 254 tests OK (34 skipped) in 55 s. Unit test `p0_02_backup_test.py`: before 0/7, after 7/7 (10.6 s).

## E-08 Nightly full run (`tools/kyoushvi/nightly.ps1`)

User flow: Kyoushvi registers one task (`schtasks` line in `UNTUK-KYOUSHVI.md`, daily at 02:00). In the morning he
opens `reports\nightly\laporan-<yyyy-MM-dd>.md` (Indonesian, git-ignored `reports/` folder in the repo root).

One run:
1. `python tools\kyoushvi\run_all.py --tier full --jobs 1 --out reports\nightly\<date>\full`.
2. `python tools\kyoushvi\run_all.py --tier bench --jobs 1 --out reports\nightly\<date>\bench`.
3. HOOK (marked in the script): golden suite (P0-05) and review pack (P0-07). They do not exist yet; the hook runs a
   script only when its file exists and otherwise reports `belum ada` in the report.
4. `python tools\kyoushvi\nightly_report.py` writes the Markdown: verdict (MERAH/HIJAU), red rows first (item,
   status, first failed checks, log), then bench regressions (`regress` FAIL lines of the bench item), hook status,
   expected-red / now-green counts, then the green rows.
Exit code 0 when everything is green, 1 when anything is red.

`-Only "<glob>,<glob>"` (comma-separated, each passed to run_all as `--only`), `-SkipBench`, `-ReportDir` exist for tests and manual runs.

Test `tests/kyoushvi/e_08_nightly_test.py` (unittest): report from fake summaries puts red rows before green rows,
lists the bench regression, marks hooks `belum ada`, says MERAH; all-green fake gives HIJAU; and one real
`nightly.ps1 -Only p0_12_status_test.py -SkipBench -NoLint` run writes the report file and exits 0.

## E-05 Repo hygiene

- `.gitignore`: `/renders/`, `/reports/`, `.ruff_cache/`, `*.blend1`.
- `README.md`: short fork banner (Animate logo + one line "local fork, not upstream") at the top; upstream text
  stays below unchanged.
- Sparse checkout of upstream `docs/src` and `docs/public`: commands only in the handoff (git config untouched).
- Check: `git check-ignore renders/x reports/x` succeeds; the README starts with the banner.

## Edited existing tests / expected_red entries

None.
