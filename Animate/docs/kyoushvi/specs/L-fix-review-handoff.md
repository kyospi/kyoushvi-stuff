# Handoff fixer review gabungan 26 Nov 2026 (`fix`)

Langsung di `kyoushvi/main` (mulai dari bd264ab), sesuai rencana `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 5
"Fixer": hanya temuan HIGH dan MEDIUM dari review 3 lensa (`82ada9b..HEAD`), satu commit per temuan dengan tes.
Tidak di-push. Pekerjaan yang belum terverifikasi ada di branch `ky/fix-review-26nov`
(worktree `E:/Keshii/Dev/wt/fix-review-26nov`), **tidak di-merge**.

## Selesai di main (4 dari 5 MEDIUM)

| Commit | Temuan (MEDIUM) | Tes dan angka |
|---|---|---|
| 2631939 `fix(copy)` | Pilihan Limbs IK/FK tampil di samping setiap Pose library, padahal Pose mengabaikannya | `draw_limbs` hanya di cabang motion Poses & library dan di kotak Copy Motion. `q_05_retarget` cek panel baru; `R5_SKIP_HARNESS=1` 0 red dari 27 |
| 8122c90 `fix(magic)` | Tooltip Make Magic menjanjikan "Your own keys stay exactly as they are" | Tooltip kini: lengan, kepala, easing = lapisan; key rambut, baju, dada di frame Magic diganti sampai Undo Magic. `q_04_job` J10, 17/17 |
| 1dcee79 `test(magic)` | Penjaga D-6 "sama dalam detik di 24/30/60" untuk overlap Magic dilonggarkan (35 %, 0,055 dtk; F1 membandingkan sudut puncak 15 %) | `q_04_magic` A2: selisih lag ≤ 2 % dan ≥ 2 frame per fps, terukur 0,1004/0,1004/0,1004 dtk (17/17). `s1_40` F1: lag tangan IK dengan Make Magic penuh di 30 dan 60 fps (ukuran crossing seperti `q_04_magic.measure_ik`) ≤ 2 %, terukur 0,09951/0,09953 dtk (47/47). Lag tangan di file seeded acak hanya ~0,002 dtk (overlap 0,2°), jadi tidak bisa dipakai untuk mengukur waktu |
| ec155e0 `fix(look)` | Repair Look dan Borrow Texture mengubah karakter lain (bagian dikumpulkan dari semua mesh, digabung per nama tanpa .001, semua node base colour diganti) | Kedua operator hanya untuk karakter yang dipilih (`character.current`, mesh yang modifier Armature-nya ke rig itu). `_set_base_colour` hanya mengisi slot kosong, rusak, sampel shader, atau stand-in; part yang dilaporkan tanpa data material dan semua slotnya berisi tekstur pengganti tetap diganti seluruhnya (tes lama). `q_20_look` kasus dua karakter + salinan .002 yang bekerja; `R20_SKIP_HARNESS=1` 29/29 |

Fast tier main setelah 4 commit: lihat bagian "Gerbang" di bawah.

## Belum selesai

- **MEDIUM q_01 double support di karakter asli** (`tests/kyoushvi/q_01_walk_key_poses_blender.py:344`):
  commit `wip(walk)` 0000fc9 di `ky/fix-review-26nov`. Penjaga kini `"heel" in sole_points` (seperti ukuran
  `q_01_walk_quality.py`), daftar kosong = FAIL, rig tanpa titik heel (Changli) mencetak baris `SKIP`.
  Dijalankan dengan karakter harness di worktree itu (00:13-00:16 WIB, karakter dibuka read-only, tidak
  disimpan): **Q-01 PASSED 144 cek, 0 gagal**; Yvonne 60 fps 0,098-0,099 dan 24 fps 0,094-0,096 per periode
  (PASS), Changli 60 dan 24 fps mencetak `SKIP ... sole points ['ball']`. Tidak di-merge karena lewat 23:50.
  Masih terbuka: `run_all.py` belum menghitung baris `SKIP` dari tes Blender. Langkah berikut: pilih hitung
  `SKIP` di `run_all.parse_output`, atau ukur heel WuWa dengan cara lain (head `DEF-foot` diproyeksikan ke lantai /
  vertex heel terendah) supaya Changli ikut dicek; lalu cherry-pick 0000fc9 ke main lewat gerbang.
- **Sisa temuan texture_fix**: rip yang dicari Repair Look masih `scene.ky_character_path` (folder setup
  terakhir), bukan folder karakter yang dipilih. Belum ada catatan folder sumber per rig; butuh data baru saat
  setup (hooks), jadi tidak dikerjakan malam ini.

## Antrean LOW (besok, belum disentuh)
Daftar lengkap dengan file:line dan bukti ada di temuan review 3 lensa 26 Nov; ringkasnya:
1. `pose_library.py:2546` Back to IK mengubah frame FK sesudahnya tetapi melapor "pose kept" (key switch di
   frame+1 bila frame berikut masih FK).
2. `pose_library.py:2548` tooltip Back to IK "frames before stay": kontrol IK hanya di-key di frame sekarang
   (key juga di frame-1, atau persempit klaim).
3. `anti_stiff.py:473` napas Magic yatim dihapus tanpa `retire`, Esc tidak bisa mengembalikan track.
4. `hooks.py:79` / `game_detect.py:180-205` pilihan game dari properti .blend dipakai tanpa validasi.
5. `look.py:665-671, :708` compositor per view dikunci indeks area; split/join area memberi nilai ke view lain.
6. `face_semantic.py:316-326` mengosongkan Look at satu karakter jatuh kembali ke `scene.ky_eyes_target` lama.
7. `q_05_retarget_blender.py:601-607` jalur default Copy Motion (IK, key dijarangkan) tanpa penjaga waktu
   (mis. 3 × 30 dtk), atau perbaiki komentar yang menyebut s1_50.
8. `expected_red.json:22` alasan MOTION-04 harus menyebut desain ~20 % per siklus (dua periode 9,4-9,9 %).
9. `s1_20_spring_one_pass_blender.py:522` C3 membandingkan dua waktu dinding, merah karena beban (pre-existing).
10. `s1_50_copy_bulk_blender.py:646-648` cek 30 dtk tier full tanpa `expected_red.Gate` (pre-existing).
11. `q_05_retarget_blender.py:570-573` kepadatan key hanya Changli -> Yvonne; Elyms (dan Nanally) belum.
12. `game_detect.py:266`, `texture_fix.py:742` tombol X memakai tooltip operator Set Up (tambah `description()`).
13. `animate_ui.py:65` petunjuk "choose it in Game above" tidak lagi membuka setup (Q-26 picker).
14. `UNTUK-KYOUSHVI.md:499`, `specs/Q-20.md:13, :70`, `specs/L-setup-handoff.md:141`: tombol
    "Set Up This Outfit Anyway" tidak ada.
15. `STATUS.md:145` "tidak ada UI baru" salah (Limbs dan Back to IK); `STATUS.md:4` tanggal header (agen docs).

## Gerbang
- Fast tier di `kyoushvi/main` ec155e0 (`run_all.py --tier fast --skip-harness --jobs 1`, lint ikut,
  23:31-00:11 WIB, laptop dipakai bersama agen docs): **RED 112 lulus, 1 gagal, 9 skip, 2400 dtk**. Satu-satunya
  merah: `s1_02_keyops_blender.py` K1c 1,043 dtk (batas 1 dtk, waktu dinding). Dijalankan sendiri langsung
  sesudahnya: K1c 0,704 dtk, K1e 0,699 dtk, PASS (exit 0). File keyops dan tes itu tidak disentuh malam ini
  (terakhir 380ee8d); cek waktu ini sudah tercatat goyah di `L-fix82-handoff.md`. `s1_20` C3 kali ini hijau.
- Tes yang disentuh, di fast tier: `q_04_job` 17, `q_04_magic` 17, `q_05_retarget` 27, `q_20_look` 29,
  `s1_40_magic_safe` 47 cek, semua PASS. Expected red 58 cek di 8 temuan (tidak berubah oleh fixer).
- `git status` main bersih setelah commit handoff ini.
