# Handoff lane L-alpha (Q-25)

Ditulis 27 Nov 2026 (Claude Opus 5.5, rencana `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 8: "Q-25 alpha per game").

- Branch `ky/L-alpha`, worktree `E:\Keshii\Dev\wt\L-alpha`. Tidak di-push, belum di-merge.
- Basis: `kyoushvi/main` `5457358` (merge R8 sitting cloth).
- Mini-spec: `docs/kyoushvi/specs/Q-25.md`. ROADMAP-10 baris 153 (Q-25), temuan SETUP-16.

## 1. Commit di branch ini

| Commit | Isi |
|---|---|
| `49a6f3b` | `test(alpha)`: alat ukur `tools/kyoushvi/qa/q25_alpha.py` + tes sintetis `q_25_alpha_blender.py` (merah sebelum fix) |
| `b27f07d` | `fix(shot)`: patch compositor selama Background Alpha (`shot_extras.patch_alpha` / `restore_alpha` / `alpha_patched`) + satu syarat di `scene_guard.reapply_background` |
| `718f595` | `test(alpha)`: unit test alat ukur `q_25_alpha_metrics_test.py` |
| `8130201` | `wip(alpha)`: tes harness `q_25_alpha_harness_blender.py` |
| `31dd3ae` | `docs(alpha)`: spec Q-25 dengan angka sebelum/sesudah |
| `53f8219`, commit handoff ini | `wip`/`docs(alpha)`: handoff ini |

## 2. Yang dibangun
Background **Alpha** (tab Shot) kini memberi PNG dengan matte bersih lewat compositor game mana pun:
- Penyebab yang diukur: compositor Blender bekerja dengan piksel premultiplied; pohon game dibuat untuk render
  opaque. WuWa (`GranTurismoWrapper`) men-tonemap R/G/B satu per satu, Endfield (AKE, Color Correction) grading per
  luminans: piksel tepi jadi gelap (black fringe). NTE (YH Shader) mengganti alpha dengan alpha blur 6 px: tepi
  karakter tembus pandang + halo. Alpha WuWa/Endfield sendiri tidak hilang.
- Perbaikan (`shot_extras.py`, bagian *Alpha through the game's compositor*): selama Background = Alpha dan scene
  punya compositor game (`look.game_compositor`), pohon compositor mendapat node `Animate Alpha: straight/opaque`
  (render masuk sebagai warna straight opaque, kabel Render Layers Alpha ke `one` = 1) dan `drop/matte` (keluaran
  diberi alpha render sendiri, Apply Mask). 4 node, NTE 5. Keep/Solid/Gradient melepasnya dan menyambung lagi kabel
  yang dicatat di ID property `ky_alpha_patch` pohon itu: hash pohon sama persis.
- `scene_guard.reapply_background` (dipanggil `hooks.after_append` dan kedua jalur ganti shader) kini juga melihat
  `shot_extras.alpha_patched`: compositor yang dibuat ulang oleh setup berikutnya dipatch lagi.

Asumsi (Kyoushvi tidur; opsi yang direkomendasikan diambil, juga di spec bagian 1):
1. Patch hidup selama Background = Alpha, bukan hanya saat F12. Handler render jalan dari thread render, sedangkan
   viewport compositor Camera (Q-24) membaca pohon yang sama; mengubah pohon dari thread itu berisiko crash. Di render
   opaque patch tidak mengubah satu piksel pun (cek A4: selisih ≤ 1 level 8-bit), jadi aman bila pohon dipakai scene
   lain.
2. "Soft edge" 6 px milik pohon NTE dibuang untuk render Alpha (justru itu yang membuat matte tidak bersih). Tepi
   lunak bisa dibuat di After Effects.
3. Film Transparent yang dinyalakan manual (Render Properties) dengan Background Keep tidak dipatch: jalur After
   Effects resmi adalah Background Alpha.
4. Compositor buatan user yang berisi node selain pass-through dianggap "game compositor" (definisi
   `look.game_compositor`, sama dengan Q-24) dan ikut dipatch selama Alpha; Keep mengembalikannya persis.

## 3. Metrik sebelum → sesudah
Sebelum = perilaku `kyoushvi/main` `5457358` (Film Transparent lewat compositor game tanpa patch), diukur di run yang
sama. Batas dari verify SETUP-16 (lihat spec bagian 2): matte berubah ≤ 0,1 %, tepi gelap (ΔL* ≥ 2) ≤ 2 % dan
|median| < 1, bagian dalam berubah < 1 %.

Karakter nyata (`q_25_alpha_harness_blender.py`, EEVEE 360 × 640, GPU lock):

| Karakter, kamera | tepi gelap sebelum → sesudah | matte sebelum → sesudah |
|---|---|---|
| Changli (WuWa), badan | 25,2 % → 0,3 % (band alpha 5–35 %: ΔL* −4,8 → −0,01) | utuh → utuh |
| Changli, kepala | 48,0 % → 0,5 % (−8,7 → −0,04) | utuh → utuh |
| Yvonne (Endfield), badan | 16,1 % → 0,2 % | utuh → utuh |
| Yvonne, kepala | 8,0 % → 0,1 % | utuh → utuh |
| Nanally (NTE), badan | 16,6 % → 0,9 % | alpha berubah 30,8 % → 0 %, tembus 17,7 % → 0 %, halo 6,0 % → 0 % |
| Nanally, kepala | 8,1 % → 1,8 % | alpha berubah 11,8 % → 0 %, tembus 5,8 % → 0 %, halo 8,2 % → 0 % |

Bagian dalam (≥ 8 px dari tepi): 0 % berubah terlihat di keenam gambar. Sintetis (`q_25_alpha_blender.py`, pohon
yang dibuat kode setup sekarang): tepi gelap WuWa 36,8 % → 0 %, Endfield 27,4 % → 0 %, NTE 11,5 % → 0 %; matte NTE
alpha berubah 50,9 % → 0 %, tembus 35,2 % → 0 %, halo 28,1 % → 0 %. Semua angka: METRIC di log tes dan
`E:/Keshii/Dev/test-runs/review/fase2/q25_alpha/metrics.json` (bersama 12 PNG sebelum/sesudah).

## 4. Tes yang dijalankan (27 Nov 2026, di `ky/L-alpha`)
`python tools/kyoushvi/run_all.py --tier full --jobs 1 --only "q_25*" --only "f1_3_shot_extras*"
--only "q22_shot_camera_blender*" --only "q24_look_blender*" --only "r2_ux*" --only "s1_10_scene_guard*"
--only "s1_80_song_sound*" --only "s1_81*"` di `31dd3ae`, dengan GPU lock: **GREEN in 265 s, 11 passed, 0 failed,
0 timed out**, 1 expected red lama (PRODUCT-04 di `s1_80_song_sound`, sama dengan main).

| Tes | Hasil |
|---|---|
| `q_25_alpha_metrics_test.py` | 9 tes lulus (di Python Blender; run_all menghitungnya sebagai 1 subprocess) |
| `q_25_alpha_blender.py` (baru) | 30 cek, 0 gagal (sebelum fix: crash di cek A pertama, angka "sebelum" di bagian 3) |
| `q_25_alpha_harness_blender.py` (baru) | 31 cek, 0 gagal |
| `f1_3_shot_extras_blender.py` | 22 cek |
| `s1_10_scene_guard_blender.py` / `s1_10_scene_guard_harness_blender.py` | 63 / 31 cek |
| `s1_80_song_sound_blender.py` | 48 cek, 1 expected red (PRODUCT-04) |
| `s1_81_keep_camera_blender.py` | 76 cek |
| `q22_shot_camera_blender.py` | 61 cek |
| `q24_look_blender.py` | 50 cek |
| `r2_ux_blender.py` | 162 cek |

Ruff: file lane ini bersih (`All checks passed!`); ruff seluruh `setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`
menemukan 2 temuan yang sudah ada di main `5457358` (bagian 7). Fast tier penuh tidak dijalankan (aturan gerbang:
tidak ada merah baru dibanding main; tes yang menyentuh `shot_extras`/`scene_guard` semua di atas).

## 5. Untuk integrator
### File di luar `shot_extras.py`
- `setup_wizard/kyoushvi/scene_guard.py`: satu syarat di `reapply_background` (cabang TRANSPARENT,
  `and shot_extras.alpha_patched(scene)`). Tidak ada file upstream yang disentuh.

### Wiring UI
Tidak ada UI baru: patch dipicu oleh `ky_shot_background` (update `_background_update` → `set_background`) dan oleh
`scene_guard.reapply_background` yang sudah dipanggil `hooks.after_append` dan `shader_choice`. Operator/handler baru:
tidak ada.

### Baris STATUS.md (disiapkan; integrator yang menulis, di commit merge)
Baris baru di tabel Fase 2 (setelah Q-24):

```
| Q-25 | PNG Alpha bersih lewat compositor tiap game: selama Background = Alpha, compositor game mendapat 4 node `Animate Alpha` (NTE 5) sehingga render masuk sebagai warna straight opaque dan keluar dengan alpha render sendiri; Keep/Solid/Gradient mengembalikan pohon persis; setup berikutnya memasang lagi | `built` | Baru 27 Nov 2026 (`specs/Q-25.md`, lane L-alpha; `q_25_alpha_metrics_test.py` 9 tes, `q_25_alpha_blender.py` 30 cek, `q_25_alpha_harness_blender.py` 31 cek; alat ukur `qa/q25_alpha.py`): tepi gelap (piksel tepi ≥ ΔL* 2 lebih gelap, target ≤ 2 %) Changli badan/kepala 25,2/48,0 % → 0,3/0,5 %, Yvonne 16,1/8,0 % → 0,2/0,1 %, Nanally 16,6/8,1 % → 0,9/1,8 %; matte Nanally (alpha diganti blur 6 px) alpha berubah 30,8 % piksel tertutup → 0 %, tembus 17,7 % → 0 %, halo 6,0 % → 0 %; WuWa/Endfield alpha sudah utuh. Belum: cek Kyoushvi di After Effects 400 % | – |
```

Riwayat (bagian bawah STATUS.md):

```
- 27 Nov 2026: merge lane L-alpha (Fase 2, Q-25 / SETUP-16). Baris baru Q-25 = `built`. Tidak ada UI baru (patch lewat Background Alpha yang sudah ada); `scene_guard.reapply_background` satu syarat baru.
```

Catatan F1.3 (opsional, tetap `built`): tambahkan "Q-25 (27 Nov 2026): Background Alpha memberi matte bersih lewat
compositor game (baris Q-25)".

### CLAUDE.md / AGENTS.md (catatan tes, disiapkan)
```
- Q-25 (Alpha bersih lewat compositor game): `python -m unittest tests/kyoushvi/q_25_alpha_metrics_test.py` (alat ukur, jalan ulang di Python Blender), `tests\kyoushvi\q_25_alpha_blender.py` (sintetis, compositor asli WuWa/Endfield/NTE dari file shader add-on, Cycles CPU, tanpa GPU lock), `tests\kyoushvi\q_25_alpha_harness_blender.py` (Changli/Yvonne/Nanally, EEVEE, GPU lock, hanya --tier full). Logika di `kyoushvi/shot_extras.py` (`patch_alpha`/`restore_alpha`/`alpha_patched`, node `Animate Alpha: *`, catatan kabel di ID property `ky_alpha_patch` pohon compositor); `scene_guard.reapply_background` memasang lagi patch setelah compositor dibuat ulang. Alat ukur: `tools/kyoushvi/qa/q25_alpha.py` (matte vs alpha render sendiri; tepi gelap vs pemetaan warna compositor dari piksel opaque).
```

### UNTUK-KYOUSHVI.md (disiapkan, ≤ 6 baris)
```
- **Q-25 PNG Alpha bersih** (27 Nov): buka file WuWa/Endfield/NTE → tab Shot → Background **Alpha** → Render → Video. Di After Effects, impor folder `renders/shot_9x16_alpha` sebagai sequence, taruh di atas solid putih, zoom 400 % di rambut: tidak ada garis gelap atau tepi tembus. Bandingkan juga PNG sebelum/sesudah di `E:\Keshii\Dev\test-runs\review\fase2\q25_alpha\`. Setelah itu Background **Keep**: compositor kembali seperti semula.
```

## 6. Yang perlu dicoba Kyoushvi (berjendela / After Effects)
Lihat `notes_for_kyoushvi` di laporan lane dan blok UNTUK-KYOUSHVI di atas. Tidak ada cek berjendela otomatis: alur ini
hanya pengaturan scene + render, sama di Blender berjendela dan headless.

## 7. Risiko dan yang terbuka
- Ruff di basis `5457358` sudah merah di dua file di luar lane ini (`rig_settings.py:195` E501,
  `sway_spring.py:1092` S112); lane ini tidak menambah temuan ruff.
- Nanally kepala: sisa tepi gelap 1,8 % (batas 2 %), rata di semua band alpha: falloff bloom NTE di tepi siluet, bukan
  premultiply. Bila karakter NTE lain melewati 2 %, itu dari bloom, bukan matte.
- Compositor dengan lebih dari satu Render Layers: matte diambil dari Render Layers pertama (urut nama). Pohon ketiga
  game punya satu.
- Film Transparent manual tanpa Background Alpha: tidak dipatch (asumsi 3).
