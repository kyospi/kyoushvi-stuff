# L-tools handoff (P0-02, E-08, E-05)

Branch `ky/L-tools` (worktree `E:\Keshii\Dev\wt\L-tools`), based on `8747de4`. No add-on code touched
(`setup_wizard\` unchanged). Spec: `docs/kyoushvi/specs/L-tools.md`. No scheduled task was registered.

## Done

| Row | Files | Commit |
|---|---|---|
| E-05 | `.gitignore` (`/renders/`, `/reports/`, `.ruff_cache/`, `*.blend1`), `README.md` (logo + fork notice), spec | `f4ee180` |
| P0-02 | `tools/kyoushvi/backup.ps1`, `tests/kyoushvi/p0_02_backup_test.py` | `47da112` |
| E-08 | `tools/kyoushvi/nightly.ps1`, `tools/kyoushvi/nightly_report.py`, `tests/kyoushvi/e_08_nightly_test.py` | `6e24f54` |

## Measured

- P0-02 unit test: before 0/7 (no script), after 7/7 in 10.6 s (temp repo from `git archive HEAD`; clone from the
  bundle runs `p0_09_expected_red_test` + `p0_12_status_test`; 30 h old bundle -> exit 1 `RED`; none -> `RED`;
  16 bundles -> 14; planted `.blend`/`.vmd` not copied).
- P0-02 on the real main checkout @ `8747de4` (read-only, `-Dest` in %TEMP%): bundle 243.4 MB in 2.8 s; scripts copy
  3.9 MB / 234 files, 0 `.blend`/`.vmd`; `git clone` from the bundle 7.8 s, 32 branches; **all 24 unit-test files in
  the clone: 254 tests OK (34 skipped) in 55 s**. Temp files deleted afterwards.
- E-08 unit test: before 0/4, after 4/4 in 2.9 s (includes one real `nightly.ps1` run). The full tier lists 155
  items; a real night (full + bench, hours of Blender) was **not** run here, so its duration is unmeasured.
- E-05: `git check-ignore renders/x reports/x` before exit 1, after exit 0. Upstream `docs/src` + `docs/public`
  in the working tree: 94 + 1 MB (282 tracked files); nothing in `tests/`, `tools/`, `setup_wizard/` reads them.
- Fast tier `run_all.py --tier fast --skip-harness --jobs 1` @ `6e24f54`: **GREEN in 2452 s: 145 passed, 0 failed,
  0 timed out, 0 errors, 10 skipped**; expected red 39 checks in 5 findings (unchanged registry); ruff clean.
  New items: `p0_02_backup_test.py` 7 passed (9.1 s), `e_08_nightly_test.py` 4 passed (2.6 s).

## Wiring for the integrator (exact lines; files I must not edit)

`docs/kyoushvi/STATUS.md` rows (adapt to the table's columns):
- `P0-02 | Off-disk backup | built | tools/kyoushvi/backup.ps1; p0_02_backup_test 7/7; real repo bundle 243 MB in 2.8 s, clone passes 254 unit tests | scheduled task: Kyoushvi`
- `E-08 | Nightly full run | built | tools/kyoushvi/nightly.ps1 + nightly_report.py; e_08_nightly_test 4/4; golden/review hook empty until P0-05/P0-07 | scheduled task: Kyoushvi`
- `E-05 | Repo hygiene | built | renders/ reports/ ignored, README fork banner; sparse checkout commands in L-tools-handoff.md`

`CLAUDE.md` / `AGENTS.md` test notes (one line each):
- `p0_02_backup_test.py` (unit, ~11 s, Windows only): backup.ps1 bundle/clone/prune/age check on a temp repo.
- `e_08_nightly_test.py` (unit, ~3 s, Windows only): morning report order + one tiny real nightly.ps1 run.

`docs/kyoushvi/UNTUK-KYOUSHVI.md`: the Indonesian block in "Notes for Kyoushvi" below.

## Scheduled tasks (Kyoushvi creates them himself; D-10)

Pick the backup folder first (off drive E:, e.g. an external disk `D:\AnimateBackup` or a OneDrive folder). Paths
without spaces keep the command simple. In a normal (not admin) PowerShell or cmd:

```
schtasks /Create /TN "Animate\Backup" /SC DAILY /ST 21:00 /F /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File E:\Keshii\Dev\gacha-setup-kyoushvi\tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup"
schtasks /Create /TN "Animate\Nightly" /SC DAILY /ST 02:00 /F /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File E:\Keshii\Dev\gacha-setup-kyoushvi\tools\kyoushvi\nightly.ps1"
```

- Check the backup age any time: `powershell -NoProfile -ExecutionPolicy Bypass -File E:\Keshii\Dev\gacha-setup-kyoushvi\tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup -Check` (exit 1 + `RED` when older than 24 h).
- Run one now: `schtasks /Run /TN "Animate\Backup"`. Remove: `schtasks /Delete /TN "Animate\Backup" /F`.
- The laptop must be awake at that time. To catch up after sleep, open Task Scheduler, task > Properties >
  Settings > "Run task as soon as possible after a scheduled start is missed" (schtasks cannot set this flag).
- The nightly task runs in the main checkout; it needs this branch merged (E-05 `.gitignore` keeps `reports/` out
  of `git status`). It uses one Blender at a time but still loads the GPU: do not let it overlap Kyoushvi's session.
- Monthly restore test (ENG-06): `git clone D:\AnimateBackup\animate-<date>.bundle %TEMP%\restore` then
  `cd %TEMP%\restore` and `python -m unittest tests/kyoushvi/p0_12_status_test.py` (or all `*_test.py`).

## Sparse checkout of upstream docs (E-05; commands only, git config untouched)

Run in the main checkout only when it is clean (`git status` first). Hides about 95 MB (`docs/src`, `docs/public`)
from the working tree; the files stay in git and upstream merges still work.

```
cd E:\Keshii\Dev\gacha-setup-kyoushvi
git status
git sparse-checkout set --no-cone "/*" "!/docs/src/" "!/docs/public/"
git sparse-checkout list
```
Undo: `git sparse-checkout disable`. Note: an upstream merge that conflicts inside `docs/src` needs
`git sparse-checkout disable` first, then re-run the `set` line after the merge. Recent git (2.54 here) stores
the sparse setting per worktree and turns on `extensions.worktreeConfig` in the shared `.git/config` by itself:
lane worktrees keep the full docs. Not tried here (it would change git config).

## Tests to run with the harness

None need real characters. `python -m unittest tests/kyoushvi/p0_02_backup_test.py tests/kyoushvi/e_08_nightly_test.py`
(both are picked up by `run_all.py` as unit items). Both skip on non-Windows.

## Known reds

None from this lane. Edited existing tests / `expected_red.json` entries: none.

## Notes for Kyoushvi (Indonesian, for UNTUK-KYOUSHVI.md)

**Backup harian (P0-02)**
1. Pilih folder backup di luar drive E: (disk eksternal atau folder OneDrive), misal `D:\AnimateBackup`.
2. Buka PowerShell biasa, tempel baris `schtasks ... "Animate\Backup" ...` di atas (ganti `D:\AnimateBackup` kalau
   foldernya lain). Tiap jam 21:00 dibuat `animate-<tanggal>.bundle` (~243 MB, 3 detik), 14 terakhir disimpan.
3. Cek: `... backup.ps1 -Dest D:\AnimateBackup -Check` harus `GREEN`. `RED` = backup terakhir lebih dari 24 jam.
4. Aset game, file .blend dan VMD tidak pernah ikut.

**Tes penuh tiap malam (E-08)**
1. Tempel baris `schtasks ... "Animate\Nightly" ...` (jam 02:00; ganti jam kalau laptop biasanya mati).
2. Pagi hari buka `E:\Keshii\Dev\gacha-setup-kyoushvi\reports\nightly\laporan-<tanggal>.md`: paling atas HIJAU atau
   MERAH, lalu baris merah dulu, lalu regresi bench. Golden suite dan review pack tertulis "belum ada" sampai dibuat.

**Repo (E-05)**: README sekarang dibuka dengan logo Animate dan catatan fork. Mau folder kerja ~95 MB lebih kecil?
Jalankan perintah sparse checkout di atas (opsional).

## Left to do

- Kyoushvi: create the two scheduled tasks; choose the backup folder and the nightly time.
- Measure one real night (duration of full + bench) and adjust the 02:00 slot.
- P0-05 golden suite / P0-07 review pack: when built, put their entry scripts at `tools/kyoushvi/golden/run.py` and
  `tools/kyoushvi/review/pack.py` (or change the paths in the HOOK block of `nightly.ps1`); they get `--out <dir>`.
