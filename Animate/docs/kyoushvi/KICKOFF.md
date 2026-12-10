# KICKOFF — sesi pertama di Claude Code

## Status persiapan (sudah dikerjakan)
- **Repo lokal saja** (tanpa remote `origin`, tidak di-push). Remote `upstream` = `PaoloESAN/gacha-setup` untuk fetch update.
- Repo: `E:\Keshii\Dev\gacha-setup-kyoushvi`, branch kerja `kyoushvi/main`. Identitas git lokal: `kyoushvi`.
- Commit pertama berisi `CLAUDE.md` + `docs/kyoushvi/` (AUDIT, PRD, KICKOFF).
- Add-on di-link ke Blender 5.2 lewat junction dan **sudah aktif** (smoke test: register OK, 166 panel, versi 3.8.5).
- Folder `setup_wizard/addon_updater/setup_wizard_updater_staging/` tidak diperlukan lagi sejak F0.1 (updater mati di fork); folder buatan manual sudah dihapus.
- Harness tes headless (di luar repo): `E:\Keshii\Dev\test-runs\`
  - `python E:\Keshii\Dev\test-runs\run_tests.py [GAME ...]` — menjalankan `isolated_runner.py` add-on (jalur yang sama dengan tombol Run Entire Setup) per game, hasil di `test-runs\<GAME>\` (blender.log, status.json, summary.json, *_result.blend).
  - `blender --background <result.blend> --python E:\Keshii\Dev\test-runs\inspect_result.py -- <out_dir>` — cek rig/face/tekstur hilang + render `preview.png`.
  - Pertimbangkan memindahkan harness ini ke repo (`tools/kyoushvi/`) supaya jadi tes regresi.

## Temuan dari smoke test (selesai di F0.1: `specs/F0.1.md`, bug B-01 dan B-02 di `BUGS.md`)
1. **Auto-updater berbahaya untuk fork.** Updater upstream mengecek rilis `PaoloESAN/gacha-setup`; kalau user klik update, fork akan **tertimpa versi upstream**. → Tugas pertama: matikan updater di fork.
2. Membuat folder **melalui junction** (`%APPDATA%\...\addons\setup_wizard\...`) gagal dengan `WinError 183` di laptop ini, sedangkan lewat path asli `E:\...` berhasil. Updater memanggil `os.makedirs` saat register → add-on gagal aktif sebelum folder staging dibuat manual. Kode yang membuat folder di dalam folder add-on harus memakai path asli (`os.path.realpath`) atau folder di luar add-on.

## Langkah manual (bagian Kyoushvi)
- (Opsional) Buka file hasil di `E:\Keshii\Dev\test-runs\<GAME>\*_result.blend` dan coba gerakkan rig / face panel. Tambahkan catatan di bawah.

## Prompt pembuka untuk Claude Code
> Baca CLAUDE.md, docs/kyoushvi/AUDIT.md, docs/kyoushvi/PRD.md, dan docs/kyoushvi/KICKOFF.md. Lalu:
> 1. Kerjakan PRD F0.1: matikan auto-updater upstream di fork dan perbaiki pembuatan folder lewat junction.
> 2. Dari hasil tes runtime di bawah, susun daftar bug, lalu update PRD (terutama status SUCCESS palsu dan pencarian tekstur NTE).
> 3. Setelah itu, usulkan rencana teknis untuk F1.1 (Silver Palace) dan F1.2 (Performance Mode universal) sebelum mulai coding.

## Hasil tes runtime (14 Nov 2026, Blender 5.2.3, headless via isolated_runner)

| Game | Karakter (aset) | Waktu | Status add-on | Rig | Hasil visual |
|---|---|---|---|---|---|
| WuWa | Changli (`WUWA\CHARACTER\Changli\Default`, .uemodel) | 62 dtk | SUCCESS | Rigify OK, IK OK, 58 driver shape key | **Bagus** |
| Endfield | Yvonne (`ENDFIELD\CHARACTER\FBX\Yvonne`, .fbx) | 35 dtk | SUCCESS | Rigify OK, IK OK, face rig bone-based (77 kontrol) | **Bagus** |
| NTE | Nanally (folder `Character/Nanally/Nanally` dari zip NTE 1.4) | 28 dtk | SUCCESS | Rigify OK, IK OK, 198 driver shape key | **Rusak**: wajah pink, badan hitam |

### Bug / temuan
1. **Status SUCCESS palsu.** Ketiga run melapor "Setup completed successfully" walau ada material/tekstur yang tidak ditemukan (WuWa: 8× `[MAT] NOT FOUND` saat import + ±30 warning tekstur; NTE: hasil visual rusak). User tidak diberi tahu apa pun. → Ini bukti nyata untuk PRD F0.2 (Setup Report).
2. **NTE: pencarian tekstur hanya di satu folder.** Rip NTE 1.4 menyebar tekstur satu karakter ke beberapa folder outfit: `T_player_010_nanally_face_d.png` ada di `Nanally swimsuit/`, `T_player_010_nanally_eyes_d.png` di `Nanally fashion 3/`, matcap di `Texture/CoreMaterials/MATCAP/`. Folder `Nanally/` sendiri tidak punya face_d/eyes_d/01_d → wajah pink, badan hitam. → Fitur: cari tekstur yang hilang di folder saudara (outfit lain) + `Texture/CoreMaterials`, dan laporkan yang tetap tidak ketemu.
3. **Shader NTE bawaan add-on mereferensikan file yang tidak ada di repo.** Image di `setup_wizard/shaders/nte/YH Shader.blend` menunjuk ke `shaders/nte/MATCAP/164114drymnrry3mcl3zwc.png`, `MATCAP/xiaz/223748y0gzz6qqs0upd52p.png`, `Characters/Player/019_mint/.../T_player_019_mint_face_d1.png`, dan path absolut milik pembuat shader `M:\...\common_face_d.png`. Tidak ada di repo → selalu hilang.
4. WuWa: warning tekstur shared (SDF wajah, highlight, star) dicari di folder karakter; hasil visual tetap bagus (kemungkinan dipasok shader). Perlu dicek apakah warning ini noise atau benar-benar ada efek yang hilang.
5. Endfield: 0 driver shape key padahal mesh wajah punya 237 shape key; face rig `ake` berbasis bone (by design?). Perlu dicek manual apakah ekspresi wajah bekerja.

## Catatan tes manual (isi di sini)
- WuWa:
- NTE:
- Endfield:
