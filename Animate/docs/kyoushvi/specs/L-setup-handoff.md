# Handoff lane L-setup (Q-20, Q-21, Q-26)

Ditulis ulang 26 Nov 2026 (Claude Opus 5.5, rencana `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 4, bukti checker `E:/Keshii/Dev/wt/_brief/checks-26nov/lane-setup.md`). Versi lama handoff ini (22 Nov, Gemini) menulis aturan Q-21 lama dan hitungan tes lama; semua angka di bawah diukur ulang hari ini.

- Branch `ky/L-setup`, worktree `E:\Keshii\Dev\wt\L-setup`. Tidak di-push, belum di-merge.
- Basis: `kyoushvi/main` `82ada9b` (merge `003eb04`). `kyoushvi/main` sekarang `8618721` (merge L-walk oleh step0); lane ini tidak menyentuh file L-walk.
- Mini-spec: `docs/kyoushvi/specs/Q-20.md`, `Q-21.md`, `Q-26.md`.
- ROADMAP baris 148 (Q-20), 149 (Q-21), 154 (Q-26).

## 1. Commit di branch ini

| Commit | Isi |
|---|---|
| `be0bb44`, `ded09e0`, `41e80ca` | WIP Gemini 22 Nov ("not yet verified"): Q-20, Q-21, Q-26, alat ukur dan tes |
| `003eb04` | merge `kyoushvi/main` `82ada9b` |
| `393bcfd` | `wip:` snapshot 11 file dari run Claude Pro 25-26 Nov (aturan Q-21 baru, ShowPart undo, Q-26 Again membetulkan pilihan salah, GPU lock di render compare, tes disesuaikan) |
| `5b4e3f3` | `fix(qa)`: ruff S112 di `q21_render_compare.py` (cek umur GPU lock tanpa try-except-continue) |
| `649af70` | `fix(setup)`: hapus peringatan "Game not recognised ...; setting up as X" di `animate_ui.py` (`KYOUSHVI_OT_SetupCharacter.execute`, dulu baris 111-113) + cek baru di `q_26_launch_blender.py` |
| `d288c2c` | `fix(qa)`: `q21_render_compare.missing_inside` membaca path sampai nama file (dulu akhiran " (the shading mask may be missing)" ikut jadi path) + tes baru di `q_21_report_test.py` |
| `aefb67e`, `43190b8`, `043e1d6`, commit handoff ini | `docs`: Q-20.md, Q-21.md bagian 1-3 ditulis ulang, handoff ini |

## 2. Yang dibangun

### Q-26: game tidak dikenal menahan launch (SETUP-17)
- `game_detect.py`: deteksi `.zip` dari daftar isinya tanpa ekstrak (`.7z` selalu bertanya), `.pmx` dan folder berisi `.pmx` saja, `launch_gate`, `is_gated`, pilihan game per path di scene (`ky_game_picks`, JSON), picker `kyoushvi.pick_game` (dengan `cancel`), `draw_game_picker`.
- `hooks.before_launch` (dipanggil dari upstream, lihat bagian 5): operator Animate (`kyoushvi.setup_character`, `kyoushvi.pick_game`) berhenti sebelum ekstraksi/`Popen` bila game tidak dikenal; operator upstream (`hoyoverse.*`) tidak ditahan.
- 26 Nov: **Again** dengan game lain di daftar Game membetulkan pilihan yang salah (pilihan tersimpan ikut berganti, juga pilihan folder di bawah `.pmx`-nya). Peringatan lama "setting up as X" dihapus: user hanya melihat "Which game is this character from? ...".

### Q-21: Setup Report menurut dampak visual (SETUP-09, RELIABILITY-15)
- Tiga tingkat: **Looks broken** / **May look different** / **Info** (`setup_report.tier_of`), nama bagian + mesh + tombol **Show**, hitungan tombol Fix dari `texture_fix.broken_images(scene)`.
- **Aturan tekstur hilang (diganti 26 Nov, konsisten dan hijau):** tekstur yang dicari setup dan tidak ditemukan hanya turun ke Info bila (a) karakter hasil setup sudah memegang salinan terbaca (`sampled_images`), atau (b) namanya cocok dengan `_RENDER_SAME` (`^t_eyessecondheightlight\d*_eg$`, dibuktikan render compare). "Tidak ada material yang memakainya" saja bukan bukti, karena setup hanya membuat node untuk file yang ada. `empty_slots` dan `slot_role()` dihapus. Tekstur efek lain → May look different dengan nama efek; tekstur warna → Looks broken.
- `effect_of` membaca kata terakhir dulu (`T_DefaultNormalMask_M` = *the shading mask*).
- **Show** (`kyoushvi.show_part`) punya langkah undo dan tidak lagi membuka mesh yang disembunyikan user.

### Q-20: pre-flight NTE, Repair Look, Borrow Texture (SETUP-01, SETUP-10)
- `texture_search.py`: material dari `.uemodel`/`.fbx` tanpa Blender, `outfit_check`, `preflight` (saran outfit lengkap), indeks seluruh rip (`rip_index`, `find_in_rip`), `colour_candidates`, `stop_for_preflight`.
- `texture_fix.py`: `repair_look` (tekstur warna persis dari seluruh rip dulu, lalu stand-in ter-pack `MISSING TEX - <bagian>` di semua salinan `.001`/`.002`), Borrow Texture opsional dengan preview, Choose Outfit, `draw_preflight`.
- 26 Nov: tes keamanan data baru: satu `Ctrl+Z` setelah Repair Look mengembalikan material, image dan report persis. Batas "tidak hitam" stand-in di tes kini garis near-black alat ukur (`q20_look.NEAR_BLACK` = 40/255), bukan angka milik add-on.

## 3. Metrik sebelum → sesudah

Sebelum = ekspor bersih `kyoushvi/main` `82ada9b` (`git archive`), sesudah = `ky/L-setup` HEAD; alat ukur dari branch ini untuk keduanya. Diukur 26 Nov 2026.

| Baris | Ukuran | Sebelum | Sesudah | Target (ROADMAP) | Perintah |
|---|---|---|---|---|---|
| Q-26 | model tak dikenal yang mulai tanpa pilihan (folder, `.zip`, `.pmx`) | **3 / 3** mulai (folder dan `.pmx` sebagai Genshin, `.zip` sebagai WuWa); kontrol WuWa mulai | **0 / 3** mulai; kontrol WuWa tetap mulai sebagai `WUTHERING_WAVES` | 0 job tanpa pilihan game | `blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q26_launch.py -- --root <checkout>` |
| Q-26 | 4 model tak dikenal lewat Set Up Character (folder, `.zip`, file `.pmx`, folder `.pmx`) | (tidak diukur di main) | **0 / 4** job; pilihan → job dengan game pilihan, `.pmx` sebagai `selected_model_file`; Again tidak bertanya lagi; Cancel 0 job | sama | `tests/kyoushvi/q_26_launch_blender.py` |
| Q-21 | Changli: status, warning, tombol Fix | `SUCCESS_WITH_WARNINGS`, 1 warning (`T_EyesSecondHeightLight04_EG.png`), Fix 1 | **`SUCCESS`, 0 warning, Fix 0** | `SUCCESS` 0 warning | `blender ... --python tools/kyoushvi/qa/q21_report.py -- --root <checkout> --character CHANGLI` |
| Q-21 | Carlotta | `SUCCESS_WITH_WARNINGS`, 1 warning (`T_EyesSecondHeightLight04_EG.png`), Fix 1 | **`SUCCESS`, 0 warning, Fix 0** | `SUCCESS` 0 warning | `... --character CARLOTTA` |
| Q-21 | Nanally: Looks broken menyebut mesh | tidak ada Looks broken, mesh tidak disebut, Fix 1, 5 warning | Looks broken **ada**, menyebut `player_010_nanally_skin_LOD0`, Fix 0, 5 bagian rusak, 5 warning | Looks broken menyebut mesh | `... --character NANALLY` |
| Q-21 | Jinhsi (bukan target ROADMAP) | `SUCCESS_WITH_WARNINGS`, 3 warning (`T_DefaultNormalMask_M`, `T_EyesSecondHeightLight03_EG`, `T_HDMF_EM`), Fix 3 | `SUCCESS_WITH_WARNINGS`, 1 warning May look different (`T_DefaultNormalMask_M`), 0 Looks broken, Fix 0 | konservatif | `... --character JINHSI` |
| Q-21 | Mint, Yvonne, Laevatain (kontrol) | Mint 3 warning tanpa Looks broken, Fix 0; Yvonne dan Laevatain `SUCCESS` 0 warning | Mint `SUCCESS_WITH_WARNINGS` 3 warning (3 bagian tanpa data, Looks broken menyebut `player_019_mint_swimsuit_skin_LOD0`), Fix 0; Yvonne dan Laevatain `SUCCESS` 0 warning | tidak memburuk | `... --character MINT` dst. |
| Q-20 | Nanally: near-black + magenta di mask (65.313 px) | **89,31 %** near-black, 0 % magenta (tanpa perbaikan dan dengan Fix Textures lama sama: 89,31 %) | **0,00 % / 0,00 %** setelah Repair Look; 5 stand-in disebut di May look different; 0 bagian rusak | < 2 %, laporan menyebut tiap stand-in | `blender ... --python tools/kyoushvi/qa/q20_look.py -- --root <checkout> --character NANALLY --repair repair_look` (GPU lock) |
| Q-20 | Mint swimsuit (43.986 px) | **0,83 %** near-black, 0 % magenta (sama dengan Fix Textures); 3 bagian memakai tekstur wajah | **0,00 % / 0,00 %**; 3 stand-in disebut; 0 bagian rusak | < 2 % | `... --character MINT --repair repair_look` (GPU lock) |

### Bukti render compare (RELIABILITY-15, `_RENDER_SAME`)
Alat: `tools/kyoushvi/qa/q21_render_compare.py` versi branch ini (stand-in papan catur RGBA 64 × 64, `--each` = satu salinan B per tekstur, GPU lock diambil alat itu sendiri saat merender), worker add-on dari branch ini, EEVEE badan 360 × 640 dan kepala 400 × 400 dari depan, compositor mati. Diukur 26 Nov 2026 sore; setiap salinan di-setup ulang dari folder `test-runs` (read-only, disalin dulu).

| Karakter | Tekstur | Ditemukan setup B | Di-sample material | Pixel berubah badan / kepala | Hasil |
|---|---|---|---|---|---|
| Changli | `T_EyesSecondHeightLight04_EG.png` | ya | tidak ada | 0 / 0 (dari 230.400 / 160.000) | sama → `_RENDER_SAME` |
| Carlotta | `T_EyesSecondHeightLight04_EG.png` | ya | tidak ada | 0 / 0 | sama → `_RENDER_SAME` |
| Jinhsi | `T_EyesSecondHeightLight03_EG.png` | ya | tidak ada | 0 / 0 | sama → `_RENDER_SAME` |
| Jinhsi | `T_HDMF_EM.png` | ya | `WW - Eye Jinxi` | 0 / 0 | sama di render depan dengan compositor mati; **tidak** dimasukkan (glow bisa lewat compositor) |
| Jinhsi | `T_DefaultNormalMask_M.png` | ya | `WW - Hair Jinxi`, `WW - Bangs Jinxi` | **4.523 / 10.423** (beda kanal maks 0,33) | mengubah render → tetap warning *May look different* |

- Baris `T_DefaultNormalMask_M` berasal dari run terpisah `--texture T_DefaultNormalMask_M.png` setelah perbaikan `d288c2c`; di run `--each` sebelum perbaikan itu salinan B1 menulis file ke nama yang salah (setup B tidak menemukannya, jadi tidak membuktikan apa pun).
- File hasil (scratchpad sesi ini, **sementara**, bisa hilang saat reboot): `C:/Users/Raid/AppData/Local/Temp/claude/53e12c69f292939d/6a2010b3-8469-4e4d-b5ff-2206812a829f/scratchpad/lsetup/q21_render_CHANGLI_CARLOTTA.json`, `C:/Users/Raid/AppData/Local/Temp/claude/53e12c69f292939d/6a2010b3-8469-4e4d-b5ff-2206812a829f/scratchpad/lsetup/q21_render_JINHSI_each.json`, `C:/Users/Raid/AppData/Local/Temp/claude/53e12c69f292939d/6a2010b3-8469-4e4d-b5ff-2206812a829f/scratchpad/lsetup/q21_render_JINHSI_mask.json`.
- Bukti lama dari sesi Claude lain (25-26 Nov, alat versi warna merah rata) ada di `C:/Users/Raid/AppData/Local/Temp/claude/53e12c69f292939d/f28b869c-759a-4ba4-b49d-dfadd53dad19/scratchpad/cmp_after/*/diff_out.json` dan `.../scratchpad/m/q21_render_*.json`; angka di atas menggantikannya.
- Mengulang: `python tools/kyoushvi/qa/q21_render_compare.py --root <checkout> --character CHANGLI --character CARLOTTA --each` dan `... --character JINHSI --each` (±30-70 dtk setup per salinan, render ±1 menit).

## 4. Tes yang dijalankan (26 Nov 2026, di `ky/L-setup`)

- **ruff** (`uv tool run --offline ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`): **0 temuan** (dulu 1: S112 `q21_render_compare.py:86`).
- **Unit (Python biasa):** `q_20_look_test` 7/7, `q_21_report_test` **9/9** (8 + 1 tes baru render-compare input), `q_26_launch_test` 11/11, `s1_11_harness_reports_test` 3/3, `s1_11_setup_report_test` 18/18, `test_f0_2_acceptance` 5/5, `test_f0_2_setup_report` 27/27, `test_f0_3_texture_search` 16/16, `test_f1_4_game_detect` 5/5.
- **Blender headless, dengan karakter harness** (satu Blender sekaligus; `q_20` dengan GPU lock):
  - `q_20_look_blender` **32/32** (sintetis `R20_SKIP_HARNESS=1`: 26/26)
  - `q_21_report_blender` **12/12** (sintetis `R21_SKIP_HARNESS=1`: 9/9)
  - `q_26_launch_blender` **21/21** (20 + 1 cek baru "tidak ada 'setting up as'"; sebelum perbaikan 21 cek, 1 gagal)
  - `f0_2_setup_report_blender` **19/19**, `f0_2_direct_report_blender` 12/12, `s1_11_setup_job_blender` 27/27, `f1_4_animate_ui_blender` 28/28, `r1_revision_blender` 77/77
- **Fast tier** (`python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --require-lint`): dijalankan dalam dua bagian, karena item render butuh GPU lock:
  - 100 item non-serial (termasuk ruff, tanpa GPU lock): **97 lulus, 3 merah, 16 skipped**, 2506 dtk. Ketiganya bukan file lane ini dan lulus saat diulang: `q_10_spring_solver_blender` cek P 8,21 ms/frame vs ≤ 8 ms (3 Blender agen lain sedang jalan), `s1_02_keyops_blender` K1e 1,050 dtk vs < 1 dtk, `s1_60_ragdoll_clear_blender` `C limp@60` 152,8 vs 136,7 cm (flake B-30). Ulang sekali (`--only` ketiganya): **3/3 lulus** (22, 49, 86 cek), 180 dtk.
  - Expected red (tidak dihitung): 56 cek di 5 temuan (ENG-01 ×20, MOTION-04 ×8, PERF-12 ×1, RELIABILITY-08 ×24, SECONDARY-04 ×3), 0 XPASS.
  - 7 item serial yang merender (dengan GPU lock): **7/7 lulus** (`f1_2` 40, `f1_3_shorts_ready` 42, `f1_3_shot_extras` 22, `f3_4` 25, `p0_journey` 19, `s1_80_song_sound` 48 + 1 expected red PRODUCT-04, `s1_90` 48), 110 dtk.
  - Tier harness penuh (`run_all` tanpa `--skip-harness`) tidak dijalankan; tes harness milik lane dijalankan satu per satu (di atas).

### Tes lama yang diubah (D-run-1)
| File | Cek | Dulu | Sekarang | Alasan |
|---|---|---|---|---|
| `tests/kyoushvi/test_f0_2_setup_report.py` | `test_short_text_keeps_warnings_and_only_counts_the_notes` | `"Notes (2)"` | `"Looks broken (1)"`, `"T_face_d.png"`, `"Info (2)"`, tanpa `"MI_A"` | Q-21 mengganti judul tiga tingkat |
| `tests/kyoushvi/f0_2_setup_report_blender.py` | `the panel shows at most 5 warnings`; `unused log texture drops to Info note when no slot waits (Q-21)` | 1 tekstur tak terpakai turun ke Info + 6 notice langkah | 7 tekstur warna hilang = 7 warning nyata (batas 5 panel tetap diuji); cek "drops to Info" dihapus, **20 → 19 cek** | aturan 26 Nov: tidak di-sample bukan bukti render sama |
| `tests/kyoushvi/r1_revision_blender.py` | `R1.3 ... set the count on the button` | `ky_broken_textures == 2` (dari warning) | `== 3` (dari `broken_images(scene)`) | Q-21 / SETUP-09 |
| `tests/kyoushvi/s1_11_harness_reports_test.py` | `test_every_report_is_the_same` | findings identik persis | status, headline, `(level, category, name, count)` dan detail lain identik; detail `material_without_data` menyebut `Repair Look` | Q-20 / Q-21 |
| `tests/kyoushvi/q_21_report_blender.py` | Show-me | Show membuka `hide_viewport` | mesh yang disembunyikan user tetap tersembunyi (`CANCELLED`) | visibilitas milik user |
| `tests/kyoushvi/q_20_look_blender.py` | stand-in tidak hitam | `min(rgb) >= 0.20` (dekat batas add-on 0,22) | `min(rgb) > q20_look.NEAR_BLACK` (40/255, garis alat ukur) + cek baru Ctrl+Z | ambang tidak boleh disalin dari kode yang diuji |

`tools/kyoushvi/qa/expected_red.json`: tidak diubah (0 entri ditambah/dihapus).

## 5. Untuk integrator

- `git merge-tree --write-tree ky/L-setup kyoushvi/main` (`8618721`, sesudah merge L-walk): tanpa konflik. Sejak `82ada9b`, main hanya mengubah file walk/spring dan docs L-walk; file lane ini tidak disentuh. Fast tier di atas berjalan pada isi branch ini (tanpa L-walk), jadi gate setelah merge tetap perlu.

### File upstream yang disentuh
- Hanya `setup_wizard/services/isolation/isolation_service.py:163-165` (+3 baris, di `launch_job`, sebelum ekstraksi arsip):
  ```python
  from setup_wizard.kyoushvi import hooks  # Kyoushvi fork (Q-26, Q-20): a known game and the outfit check first
  if (game_type := hooks.before_launch(context, operator, character_dir, selected_model_file, game_type)) is None:
      return {"CANCELLED"}
  ```

### Wiring UI
- Tidak perlu baris baru di `kyoushvi/__init__.py`: `setup_report_ui.register()` mendaftarkan `game_detect` (dengan `scene_guard` dan `hooks`); `texture_fix` sudah terdaftar.
- `animate_ui.py`: kotak **Which game?**, pre-flight NTE, ringkasan 3 tingkat dan tombol Show tampil lewat `isolation_service.draw_setup_status_box` → `setup_report_ui.draw_summary`; Repair Look / Borrow Texture lewat `texture_fix.draw`. Satu-satunya suntingan `animate_ui.py` (hapus peringatan "setting up as") sudah ada di `649af70`.
- Opsional (G-ui): memindahkan `game_detect.draw_game_picker(column, context)` dan `texture_fix.draw_preflight(column, context)` ke tepat di bawah tombol Set Up Character.

### Baris STATUS.md (disiapkan; integrator yang menulis, di commit merge)
Kolom: `| ID | Fitur | Status | Bukti / catatan | Bug |`. Tempat: setelah baris Q-16 (urut ID).

```text
| Q-20 | Pre-flight NTE dan Repair Look: folder NTE yang outfit-nya tanpa tekstur badan/rambut berhenti sekali dan menawarkan outfit lengkap; Repair Look mencari tekstur warna di seluruh rip lalu memasang warna pengganti ter-pack `MISSING TEX - <bagian>` yang disebut di Setup Report; Borrow Texture dari outfit lain hanya manual, dengan preview; satu Ctrl+Z mengembalikan semuanya | `built` | Baru 26 Nov 2026 (`specs/Q-20.md`, lane L-setup; `q_20_look_test.py` 7 tes, `q_20_look_blender.py` 32 cek dengan harness / 26 sintetis; angka lewat `qa/q20_look.py`, sebelum = `kyoushvi/main` 82ada9b): near-black + magenta di mask Nanally 89,31 % → 0,00 % (65.313 px), Mint 0,83 % → 0,00 % (43.986 px); 5 dan 3 stand-in disebut di May look different, 0 bagian rusak. **Belum:** pre-flight, preview Borrow dan Ctrl+Z hanya dicek headless; alat ukur memakai hasil setup lama di `test-runs` | |
| Q-21 | Setup Report menurut dampak visual: Looks broken / May look different / Info dengan nama bagian, mesh dan tombol Show (bisa Ctrl+Z, tidak membuka mesh yang disembunyikan); tombol Fix menghitung gambar yang benar-benar rusak; tekstur yang tidak ditemukan hanya jadi Info bila karakter sudah punya salinannya atau render compare membuktikan render sama | `built` | Baru 26 Nov 2026 (`specs/Q-21.md`, lane L-setup; `q_21_report_test.py` 9 tes, `q_21_report_blender.py` 12 cek dengan harness / 9 sintetis; angka lewat `qa/q21_report.py`, sebelum = `kyoushvi/main` 82ada9b): Changli `SUCCESS_WITH_WARNINGS` 1 warning, Fix 1 → `SUCCESS` 0 warning, Fix 0; Carlotta sama; Nanally Looks broken menyebut `player_010_nanally_skin_LOD0`, Fix 0. Render compare (`qa/q21_render_compare.py`): highlight mata kedua WuWa 0 pixel berubah di Changli, Carlotta, Jinhsi → `_RENDER_SAME`; `T_DefaultNormalMask_M` Jinhsi mengubah 4.523 / 10.423 pixel → tetap warning. **Belum:** `_RENDER_SAME` dicocokkan nama saja untuk semua game, bukti hanya 3 karakter WuWa | |
| Q-26 | Game tidak dikenal menahan setup: folder, `.zip`, `.pmx` yang namanya tidak menyebut game memunculkan pilihan **Which game is this from?** sebelum job mulai; pilihan diingat per model, Again dengan game lain membetulkan pilihan salah; `.pmx` lewat importer PMX | `built` | Baru 26 Nov 2026 (`specs/Q-26.md`, lane L-setup; `q_26_launch_test.py` 11 tes, `q_26_launch_blender.py` 21 cek; angka lewat `qa/q26_launch.py`): model tak dikenal yang mulai tanpa pilihan 3/3 → 0/3 (Set Up Character: 0/4); kontrol WuWa tetap mulai. **Belum:** dialog picker di jendela nyata | |
```

Baris Riwayat:
```text
- 26 Nov 2026: merge lane L-setup (Fase 2). Baris baru Q-20, Q-21, Q-26 = `built`. Aturan Q-21 untuk tekstur yang tidak ditemukan diganti sebelum merge (bukti render compare, bukan "tidak di-sample"). Wiring UI: tidak ada baris baru (semua lewat `setup_report_ui.draw_summary` dan `texture_fix.draw`); peringatan lama "setting up as" di Set Up Character dihapus. Upstream: hook 3 baris di `isolation_service.py:163-165`.
```

### CLAUDE.md / AGENTS.md (catatan tes, disiapkan)
```text
- Q-20/Q-21/Q-26 (setup): `python -m unittest tests/kyoushvi/q_20_look_test.py tests/kyoushvi/q_21_report_test.py tests/kyoushvi/q_26_launch_test.py`, `tests\kyoushvi\q_20_look_blender.py` (`R20_SKIP_HARNESS=1` = tanpa Nanally/Mint; dengan harness merender: GPU lock), `tests\kyoushvi\q_21_report_blender.py` (`R21_SKIP_HARNESS=1`), `tests\kyoushvi\q_26_launch_blender.py`. Game tidak dikenal berhenti di `hooks.before_launch` (hook upstream `isolation_service.launch_job`) sampai dipilih (`game_detect`, pilihan per path di `ky_game_picks`). Tekstur yang tidak ditemukan hanya jadi Info dengan bukti (`setup_report._rule_out_unused`: salinan terbaca di `sampled_images`, atau `_RENDER_SAME` dari `tools/kyoushvi/qa/q21_render_compare.py`); "tidak di-sample" bukan bukti. Alat ukur: `qa/q20_look.py`, `qa/q21_report.py`, `qa/q26_launch.py`.
```

### UNTUK-KYOUSHVI.md
Salin bagian 6.

## 6. Yang perlu dicoba Kyoushvi di Blender (berjendela)
1. **Q-26:** klik **Set Up Character...**, pilih folder model yang namanya tidak menyebut game (atau file `.pmx`). Setup tidak boleh jalan: muncul jendela **Which game is this from?** dan kotak pilihan di bawah tombol. Pilih game, klik **Set Up**. Klik **Again**: langsung jalan tanpa ditanya. Salah pilih: ganti game di daftar **Game**, klik **Again**.
2. **Q-21:** setup **Changli** atau **Carlotta**: hasil **Setup completed successfully.**, 0 warning, tanpa tombol merah Fix. Setup **Nanally**: bagian **Looks broken** menyebut bagian dan mesh; klik **Show** → mesh terpilih, slot material tersorot; `Ctrl+Z` mengembalikan seleksi.
3. **Q-20:** pilih folder `Nanally/Nanally`: jendela pre-flight muncul sebelum setup, menyebut bagian tanpa tekstur; pilih **Set Up Anyway** (di kotak bawah Set Up Character; di jendela: pilihan *Set up <outfit> anyway*, lalu **Set Up**). Setelah karakter masuk, klik **Repair 5 Broken Parts**: tidak ada yang hitam, pengganti tercatat di **May look different**; `Ctrl+Z` kembali. Coba **Borrow Texture...**: preview tampil sebelum **Apply**. Ulangi Repair di `Mint/Mint swimsuit`.

## 7. Risiko dan yang terbuka
- `_RENDER_SAME` mencocokkan nama saja, untuk semua game. Bukti: 3 karakter WuWa dengan shader WuWa default.
- Alat ukur `q20_look.py` / `q21_report.py` dan tes harness memakai file `.blend` hasil setup lama di `test-runs`, bukan setup baru dari branch ini. Hanya render compare yang men-setup ulang (Changli, Carlotta, Jinhsi).
- Belum dicek di jendela: dialog picker Q-26, dialog pre-flight Q-20, preview Borrow, `Ctrl+Z` setelah Repair (di jendela), fokus viewport tombol Show.
- `T_HDMF_EM` (Jinhsi): di-sample mata saat file ada, tetapi 0 pixel berubah di render depan dengan compositor mati. Belum masuk `_RENDER_SAME` (glow mungkin lewat compositor).
- Pre-flight memilih satu model per folder (`texture_search.model_file`). Scan read-only rip NTE 1.4 hari ini (`test-runs/assets/NTE_rip`, 2,6 dtk): 45 folder bermodel, 33 dengan material terbaca, 31 punya ≥ 1 bagian tanpa warna dasar (Nanally 5/10, Mint swimsuit 3/10 benar). Di beberapa folder model yang dipilih adalah aksesori (`Nanally swimsuit` → `nanally010_swimsuit_ribbon_skin`, `Lacrimosa fashion 4` → `..._eardrop_skin`), jadi pre-flight bisa menilai aksesori, bukan badan. Tidak memengaruhi target Q-20 (Nanally/Mint), tetapi layak dicek sebelum Q-20 dianggap selesai untuk outfit lain.
