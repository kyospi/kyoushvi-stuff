# L-aebridge — handoff (E-06 jembatan After Effects)

Branch `ky/L-aebridge` (dari `ky/fase4-b4` @ d3eb5b4), worktree `E:\Keshii\Dev\wt\L-aebridge`. Tidak di-merge,
tidak di-push. Spec: `docs/kyoushvi/specs/E-06.md`.

## 1. Yang selesai dan yang sebagian
Selesai (E-06, status yang diusulkan untuk STATUS.md: `built`):
- `setup_wizard/kyoushvi/ae_bridge.py` (baru): setelah render Alpha (PNG sequence) dengan **After Effects Files**
  menyala, menulis `audio.wav` (48 kHz, 16-bit, stereo, rentang frame_start..frame_end, suara seperti MP4: vocal
  stem dan suara referensi dimute sementara saat lagu main, strip yang di-mute tetap diam) dan `markers.json`
  (fps, rentang, marker timeline, posisi lagu, ketukan Dance, rentang lipsync per karakter) di folder PNG.
  Properti `Scene.ky_shot_ae_files` (Bool, default True). Handler `render_write` / `render_complete` /
  `render_cancel`; di Blender berjendela file ditulis lewat timer di thread utama setelah job render selesai.
- `setup_wizard/kyoushvi/shot_extras.py`: `draw` menggambar kotak centang di area Alpha (`ae_bridge.draw`),
  `register/unregister` memanggil `ae_bridge.register/unregister`, docstring.
- Tes `tests/kyoushvi/e_06_ae_bridge_blender.py` (40 cek).

Sebagian / tidak dibangun:
- Awal frasa lipsync: lipsync tidak menyimpan frasa; JSON memuat awal dan akhir lipsync tiap karakter
  (`"lipsync": [{"character", "frame", "end_frame", "seconds"}]`).

Commit:
| Commit | Isi |
|---|---|
| 64d7821 | docs(spec): E-06 mini-spec |
| c6d2dd8 | test(e-06): tes headless (merah: 1 PASS, 1 FAIL) |
| fc53276 | feat(shot): ae_bridge.py + wiring di shot_extras (hijau: 40 PASS) |
| (commit ini) | docs(handoff) |

## 2. Metrik sebelum → sesudah (target)
Perintah: `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup
--python-exit-code 1 --python tests\kyoushvi\e_06_ae_bridge_blender.py`. Sebelum = commit c6d2dd8 (modul belum ada).

| Kriteria | Target (sumber) | Sebelum | Sesudah |
|---|---|---|---|
| Panjang WAV vs rentang 15 s | ±1 frame di 24/30/60 fps (ROADMAP E-06) | tidak ada WAV | 720000 sampel = 15,0000 s di ketiga fps: selisih 0,000 frame |
| Klik di frame diketahui (lagu mulai frame 1, render mulai detik 2) | ±1 frame (ROADMAP E-06) | — | meleset 0,003 / 0,004 / 0,008 frame (24/30/60) |
| Format WAV | 48 kHz 16-bit stereo (brief) | — | (2 kanal, 2 byte, 48000) |
| Vocal stem saat lagu main / strip mute | tidak terdengar (S1-80) | — | amplitudo 0,0000 / 0,0000 (bed lagu 0,0353) |
| Marker JSON vs marker timeline | frame persis, seconds = (frame − frame_start)/fps | tidak ada | 5 dari 5 persis, seconds persis |
| Opsi mati / Background Keep / render still / Cancel | 0 file AE | — | 0 file di keempat kasus |
| Setelan render + mute strip setelah tulis/render | sama persis | — | 0 perbedaan (semua properti render, image, ffmpeg) |

Catatan: `bpy.ops.sound.mixdown` sendiri menulis 128 sampel lebih (720128); `ae_bridge` memotongnya tepat ke
`round(frame_count × 48000 / fps)`.

## 3. Tes yang dijalankan
- `e_06_ae_bridge_blender.py`: 40 PASS, 0 FAIL.
- `run_all.py --skip-harness --jobs 1 --no-lint --only "e_0*" "f0_6*" "f1_3*" "f1_4*" "fix_ui*" "q_25_alpha_blender*"
  "s1_80*" "u_04*" "q22_shot_camera_blender*" "p0_13*"`: GREEN, 19 passed, 0 failed (244 s).
- Ruff (`setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`): All checks passed.
- Fast tier penuh: lihat bagian 3a (diisi setelah run).
- Tes harness yang relevan untuk integrator: `q_25_alpha_harness_blender.py` (tidak tersentuh kodenya, tapi
  `shot_extras.draw` berubah) dan gate biasa `run_all.py --tier fast --jobs 1`.

## 4. Merah yang diketahui
Tidak ada dari lane ini. Tidak ada entri baru di `expected_red.json`.

## 5. Untuk integrator (baris persis)
1. `setup_wizard/kyoushvi/__init__.py`: tidak ada perubahan. `ae_bridge` bukan part sendiri: didaftarkan dan
   dilepas oleh `shot_extras.register/unregister` (part "shot_extras" yang sudah ada).
2. `docs/kyoushvi/GLOSSARY.md`, baris tabel baru (setelah baris Alpha/Background bila ada):
   `| After Effects Files | Setelah render Alpha, tulis audio.wav + markers.json di folder PNG untuk After Effects | Scene.ky_shot_ae_files | |`
3. `CLAUDE.md`, bagian Tes, satu baris:
   `- E-06 (After Effects files): tests\kyoushvi\e_06_ae_bridge_blender.py (lagu/vocal sintetis, WAV 15 s di 24/30/60 fps, marker JSON, render Workbench 16 px kecil; tanpa GPU lock). Logika di kyoushvi/ae_bridge.py, dipanggil dari shot_extras (draw, register).`
4. `docs/kyoushvi/STATUS.md`: baris E-06 → `built` (fc53276), tes di atas.
5. `docs/kyoushvi/UNTUK-KYOUSHVI.md`: salin bagian 6 di bawah.
6. `animate_sections.py`: tidak ada (kotak centang digambar oleh `shot_extras.draw`, yang sudah dipanggil
   `animate_ui.py`).

## 6. Untuk Kyoushvi (coba ini)
1. Buka file dengan lagu (Shot → Song → Add Song...). Tab **Shot** → **Background** → **Alpha**.
2. Di bawah "Transparent: saved as PNG frames with alpha" ada centang **After Effects Files** (sudah menyala).
3. Render Animation (Ctrl+F12). Setelah selesai, Activity menulis "After Effects files: audio.wav and markers.json
   in ...". Buka folder `renders\shot_9x16_alpha\`.
4. Di After Effects: impor PNG sequence dan `audio.wav`, taruh keduanya di detik 0 komposisi. Cek klik/ketukan lagu
   pas dengan gerakan (target: meleset paling banyak 1 frame).
5. Coba matikan centang lalu render lagi ke folder baru: hanya PNG.
6. Bila extension AE mau membaca marker: `markers.json` (format di `docs/kyoushvi/specs/E-06.md` bagian 1). Semua
   "seconds" dihitung dari frame pertama render (= detik 0 di AE).

## 7. Sisa dan pertanyaan
- Cek lokal (berjendela, belum bisa headless): render Alpha di Blender berjendela dan Render All Formats (jalur
  timer di thread utama), lalu impor ke AE.
- Pertanyaan untuk Kyoushvi: WAV sekarang mengikuti suara MP4 (lagu sekali, vocal stem lipsync dimute saat lagu
  main). Bila di AE ingin vocal stem ikut terpisah, bisa ditambah `vocal.wav` terpisah (belum dibuat).
- Awal frasa lipsync belum ada (perlu lipsync menyimpan frasa).
- Trailer commit: lane ini dijalankan oleh Claude Code, jadi commit memakai `Co-Authored-By: Claude Opus 5.5`,
  bukan trailer Gemini dari AGENTS.md.
