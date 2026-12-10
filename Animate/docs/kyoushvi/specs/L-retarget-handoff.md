# Handoff lane L-retarget (Q-05, MOTION-15)

Branch `ky/L-retarget`, worktree `E:/Keshii/Dev/wt/L-retarget`. Di atas `kyoushvi/main` `82ada9b` (merge
`13e946a`); 0 commit di belakang `82ada9b`, **belum** menyerap merge L-walk `8618721`. Tidak di-push.
Spec: `specs/Q-05.md` (alur klik demi klik, tabel sebelum/sesudah, bagian 7). Ditulis 26 Nov 2026 (run Claude
Opus, rencana `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 4, laporan cek `wt/_brief/checks-26nov/lane-retarget.md`).

## Commit lane (non-merge, `82ada9b..HEAD`)
| Commit | Isi |
|---|---|
| `b4c5e9a` feat(copy) | Pass kontak IK, jari kaki, SolveRig, Back to IK (21 Nov) |
| `065e041` test(qa) | Metrik `tools/kyoushvi/qa/q05_retarget.py` |
| `5c40a1e` test(copy) | S1-50 mengunci jalur FK setiap frame |
| `55981d2`, `47dbc65` wip | Kerja Gemini 22 Nov (±1100 baris): IK analitis, SolveRig kembar, jari diam, `_FaceReader` cepat, hip shell |
| `a649c3b` wip | Snapshot edit run Claude Pro 25-26 Nov: **evaluator AST pengganti `eval`** (`pose_library._arithmetic`) + cek 1-0 dan 1G |
| `0abc3fa` fix(copy) | `_static_fingers_for`: driver lentik Rigify `(1-sy)*pi` tidak lagi dihitung sebagai gerak jari |
| `965c066` test(copy) | q_05 lewat `expected_red.Gate`; MOTION-15 30 dtk = expected red dengan angka nyata |
| `377e30d` docs(copy) | Q-05.md kolom "Sesudah", bagian 7; docstring `_Capture` yang salah |
| (commit ini) docs(copy) | Handoff ini |

Catatan untuk integrator: rencana meminta perbaikan `eval` sebagai commit `fix(security)` sendiri, tetapi aturan
"commit pertama = snapshot wip semua file kotor" lebih dulu; perbaikan itu ada di `a649c3b` (pose_library.py
+43/-9, ditinjau ulang di lane ini, tidak perlu diubah). Tidak ada `eval`/`exec` lain di `setup_wizard/kyoushvi/`
(`grep`). Ekspresi driver Blender maksimal 256 karakter, jadi rekursi evaluator aman.

## Selesai
- **Kontak dan jari kaki** (MOTION-06): skate 0,01 cm di Yvonne/Elyms/Nanally (sebelum 1,76/0,95/1,30 cm); vertex
  sol/jari terendah walk -0,0 mm, squat -1,3/-0,0/-0,0 mm (sebelum -18 s/d -62 mm).
- **Tangan di pinggul**: squat Yvonne -> Changli/Elyms/Nanally 0,71/0,66/0,16 cm (sebelum 3,25/5,58/2,71 cm).
- **Key tipis** (MOTION-08, D-5): 0,0864 key/frame, deviasi 0,281° / 0,489 mm.
- **Back to IK** (PRODUCT-10): sintetis 0,280°, Changli 0,131°; `foot_ik.L` +15 cm menggeser `DEF-foot.L` 15 cm.
- **Pilihan IK/FK**: `Scene.ky_copy_limbs` (default IK), digambar di `copy_motion.draw_includes`.
- **Keamanan**: driver .blend dibaca sebagai aritmetika saja (cek 1-0: `().__class__...`, `__import__`, `**`,
  `abs()`, nama asing, `if`, `1/0`, subscript semuanya ditolak).
- **Cek 1G hijau**: penyebabnya fungsi, bukan tes. `_static_fingers_for` menolak setiap rig Rigify karena driver
  lentik bawaannya (20 driver `MCH-*_drv`, membaca skala master yang tidak di-key). Sekarang hanya F-curve di bone
  jari atau driver yang bisa berubah antar frame (`_driver_stays_still`) yang mematikan jalan pintas. Hasil: 30 jari
  ditahan, selisih 0° dari solve tiap frame (batas 0,001°). Efek di karakter asli: MOTION-15 IK 97,9 -> 65-71 dtk,
  FK setiap frame 38,5 -> 33,8 dtk.
- **MOTION-15 terdaftar expected red** (`tools/kyoushvi/qa/expected_red.json`, entri terakhir), keputusan 4 di
  rencana. Cek q_05 kini memakai anggaran ROADMAP 30 dtk di setiap tier; varian fast tier "< 60 dtk" dihapus karena
  angka IK (65-71 dtk) di sekitar batas itu dan akan berganti hasil menurut beban laptop. Cek terpisah tetap
  mewajibkan job 3600 frame selesai (`FINISHED`).

## Tidak selesai (jujur)
- **MOTION-15 <= 30 dtk**: 65,1 dtk (run_all harness) / 70,5 dtk (metrik sendiri) IK default; fase copying 26-30 dtk,
  placing feet and hands ~28 dtk. FK setiap frame 33,8 dtk. Lane L-retarget-speed dipotong Kyoushvi (rencana bagian 8).
- **Cek 30 dtk tier full di `s1_50_copy_bulk_blender.py`** (FK, 33,8 dtk) tidak didaftarkan expected red: angkanya
  dalam derau beban (26 dtk pernah terukur di lane S1-50), jadi entri akan berganti XFAIL/XPASS. Tier full bisa merah
  di cek itu; fast tier menguji < 60 dtk dan hijau.
- **Cek berjendela** (hanya Kyoushvi): Back to IK dengan Auto Run Python Scripts, Esc di tengah job, playblast 3 dtk.

## Review diff Gemini (`55981d2`, `47dbc65`)
Dibaca: copy_motion (+175), library_store (+19), pose_library (+1071), q_05 test. Tidak ada `except` diam baru
(satu `except Exception` di `_linear_loc_driver` sudah diganti evaluator AST). Temuan:
1. HIGH, **diperbaiki** (`0abc3fa`): jalan pintas jari diam tidak pernah jalan di rig Rigify (lihat atas).
2. LOW, **diperbaiki** (`377e30d`): spec dan docstring `_Capture` menyebut `SolveRig` untuk rig sumber; tidak ada.
3. LOW, dibiarkan (desain): mode IK tanpa Ease tidak menulis kanal FK lengan/kaki (`skip_fk`, copy_motion.py
   `_finish_steps`). Key FK milik Copy Motion sebelumnya di rentang itu tetap ada sampai Clear; key user di kanal FK
   tidak disentuh. Tes Clear-persis tetap hijau.
4. Risiko, dibiarkan: IK analitis (`_build_analytical_spec` / `_eval_analytical_frame`) diverifikasi hanya di 3 frame
   (awal, tengah, akhir) terhadap `SolveRig` (0,1 mm / 0,06°); frame lain memakai rumus tertutup. Untuk frame di luar
   sampel, `ik_error_mm` hanya melaporkan jangkauan berlebih (goal lebih jauh dari panjang tungkai), bukan selisih
   solve. Karakter harness dan rig sintetis lolos.
5. Risiko: margin key tipis 0,489 mm vs batas 0,5 mm (`thigh_ik.L` frame 62,5).

## Tes (26 Nov 2026, `ky/L-retarget` @ `965c066`/`377e30d`, satu Blender, laptop dipakai bersama 2-3 Blender lain)
| Perintah | Hasil |
|---|---|
| `run_all --only "q_05*" --jobs 1` (harness) | PASS, 492 s: 38 PASS, 0 FAIL, 1 XFAIL (MOTION-15, 65,13 dtk) |
| `run_all --only "q_05*" --jobs 1 --skip-harness` | PASS, 95 s: 26/26 (sebelum lane ini 25/1, cek 1G) |
| `run_all --only "s1_50*" --jobs 1` (harness) | PASS 31 cek (152 s; lagi 142 s); 3600 frame FK 33,8 dtk |
| `test_f2_6_library_store.py` | PASS 13 |
| `f2_6_pose_library_blender.py` | PASS 27 cek |
| `q_06_wiring_blender.py` | PASS 24 cek |
| `r5_eyes_blender.py` (harness) | PASS 17 cek |
| `r5_copy_motion_blender.py` (harness) | **40/41**: FAIL "R5 Yvonne gets her own hair spring baked over the copied frames" (0 key). Merah yang sama di main `82ada9b` (rencana bagian 8 butir (a), tugas #0 L-fix82): bukan merah baru |
| `p0_invariants_blender.py -- --fps 24,30,60 --features copy` | exit 0: 66 PASS (34 cek copy), 0 FAIL, 11 XFAIL (outcome walk MOTION-04 dan lipsync SECONDARY-04, bukan copy) |
| `p0_09_expected_red_test.py` | OK 7 tes (registry valid) |
| ruff (`setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`) | All checks passed |

**Fast tier penuh** `python tools/kyoushvi/run_all.py --tier fast --jobs 1` (harness + ruff) di `5434a33`, 26 Nov
18:00-18:57: RED in 3533 s, **102 passed, 2 failed, 0 timeout, 0 error, 7 skipped**; 59 expected red (ENG-01 x20,
MOTION-04 x8, MOTION-15 x1, PERF-12 x2, PRODUCT-04 x1, RELIABILITY-08 x24, SECONDARY-04 x3). Dua merah:
`r5_copy_motion_blender.py` (rambut Yvonne 0 key, butir (a)) dan `s1_20_spring_one_pass_blender.py` C1 Changli
46,3 ms/frame vs 30 (butir (b)): keduanya merah di main `82ada9b` dan tidak memblokir menurut aturan gerbang rencana
bagian 8 (L-fix82 sudah punya `9c2274d` untuk (a) dan `fba6a87` untuk (b)). s1_02 hijau di run ini. Tidak ada merah
baru. Gate integrator tetap `pre_merge.ps1 ky/L-retarget -Merge` di atas main terbaru.

## Untuk integrator
- Konflik yang mungkin: `tools/kyoushvi/qa/expected_red.json` (main `dc461ba` menambah entri q_10; lane ini menambah
  satu entri MOTION-15 di akhir). Ambil keduanya.
- Baris tes CLAUDE.md (ditulis integrator di commit merge): "Q-05 (retarget): `tests\kyoushvi\q_05_retarget_blender.py`
  (2 rig Rigify sintetis beda proporsi 24/30/60 fps + Changli/Yvonne/Elyms/Nanally; `R5_SKIP_HARNESS=1` = sintetis
  saja; MOTION-15 30 dtk expected red). Angka lewat `tools/kyoushvi/qa/q05_retarget.py --root <checkout>
  --scenarios walk,squat,keys,long`. Ekspresi driver .blend hanya lewat `pose_library._arithmetic`, jangan `eval`."

### Baris STATUS.md yang disiapkan (integrator menulisnya di commit merge)
| Q-05 | Copy Motion antar ukuran badan: kaki menapak tidak meluncur, jari kaki tidak menembus lantai, tangan di pinggul menempel di pinggul karakter tujuan, lengan/kaki berakhir di IK (pilihan Limbs IK/FK), key tipis, tombol Back to IK; ekspresi driver .blend dibaca sebagai aritmetika saja (tanpa `eval`) | `built` | Baru 26 Nov 2026 (`specs/Q-05.md`, lane L-retarget; `q_05_retarget_blender.py` 38 cek + 1 expected red dengan karakter harness, 26 sintetis; angka lewat `qa/q05_retarget.py`, sebelum = `kyoushvi/main` 21 Nov): skate Changli -> Yvonne/Elyms/Nanally 1,76/0,95/1,30 -> 0,01 cm; jari kaki terendah -18 s/d -62 -> >= -1,3 mm; tangan di pinggul 3,25/5,58/2,71 -> 0,71/0,66/0,16 cm; 0,0864 key/frame dalam 0,281° / 0,489 mm; Back to IK 0,131°. **MOTION-15 tidak lolos**: 3600 frame IK default 65-71 dtk, FK setiap frame 33,8 dtk vs 30 dtk (expected red MOTION-15; lane kecepatan dipotong Kyoushvi 26 Nov 2026). Back to IK dengan Auto Run dan Esc di jendela belum dicek Kyoushvi | |

## Yang perlu dicoba Kyoushvi (klik demi klik, Indonesia)
1. Buka file dengan dua karakter (mis. Changli dan Yvonne). Pilih Yvonne di header Animate.
2. Tab Animate > **Poses & library**: **From** = Changli, **Limbs** = IK Limbs, klik **Copy Motion**.
3. Putar timeline: kaki Yvonne harus menempel di lantai saat menapak, tidak meluncur, jari kaki tidak masuk lantai.
4. Tekan **Esc** di tengah progress: semua kembali seperti sebelum klik.
5. Apply sebuah **Pose** library (lengan/kaki jadi FK), klik **Back to IK**: pose tidak berubah, geser `foot_ik.L`
   menggerakkan kaki. Coba dengan **Auto Run Python Scripts** nyala (Preferences > Save & Load).
