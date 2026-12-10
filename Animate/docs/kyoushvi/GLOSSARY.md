# Animate glossary (ROADMAP-10 U-04, audit UX-13)

One word, one meaning. The UI is in English; each line gives the meaning in Indonesian. When a label changes, change
it here first: `tests/kyoushvi/u_04_names_blender.py` reads this table and fails when one visible label is used for
two different concepts, when one concept shows two labels, or when a retired word comes back.

How to read the columns:
- **Term**: the word on the buttons and lists. Each term is on one row only (one label, one concept).
- **Shown by**: where the term is shown, as RNA names: an operator (`kyoushvi.add_sway`), a property
  (`Scene.ky_walk_hip_sway`) or an enum item (`Scene.ky_bounce_style:SWAY`). The test checks that each of them shows
  the term. Identifiers are never renamed (saved `.blend` files store them); only labels change.
- **Not**: retired words. A retired word may come back only inside a term that contains it (`Hip Sway`).

Still open (other rows): the hidden Fast preview properties are named "Performance Mode" in tooltips and F3;
UX-13 also proposes "Auto-polish" for Make it alive / Magic and "keyframe gaps" for segments.

| Term | Arti (Indonesia) | Shown by | Not |
|---|---|---|---|
| Character | Karakter yang dikerjakan Animate (dipilih di picker) | | |
| Name | Nama karakter yang tampil di picker, kartu, dan Activity; bisa diketik ulang, rig tidak berubah | Object.ky_name | |
| Body | Tab gerak badan: Walk, Dance, Idle, pose, tangan, ragdoll | | |
| Face | Tab wajah: ekspresi, mata, lipsync | | |
| Polish | Tab penghalus: Magic, Hair & cloth, Easing | | |
| Shot | Tab kamera, lagu, format, dan render | | |
| Walk | Siklus jalan yang dibuat otomatis | kyoushvi.make_walk_cycle; kyoushvi.clear_walk | |
| Dance | Gerak ikut ketukan lagu (badan turun-naik di tiap beat) | kyoushvi.make_bounce; kyoushvi.clear_bounce; Scene.ky_bounce_style | Bounce Style |
| Lean | Gaya dance: badan miring kiri-kanan di tiap beat, hampir tanpa turun | Scene.ky_bounce_style:SWAY | |
| Idle | Gerak diam yang hidup (napas, berat badan pindah) | kyoushvi.make_idle; kyoushvi.clear_idle | |
| Magic | Satu klik "Make it alive": overlap, easing, kedip mata | kyoushvi.magic; kyoushvi.undo_magic | |
| Breeze | Rambut/baju bergoyang pelan seperti kena angin, main langsung tanpa bake | kyoushvi.add_sway; kyoushvi.remove_sway | Sway |
| Hip Sway | Seberapa jauh pinggul bergeser kiri-kanan saat berjalan | Scene.ky_walk_hip_sway | |
| Chest Bounce | Dada ikut memantul saat badan bergerak | Scene.ky_chest_bounce | |
| Feel | Rasa gerak rambut/baju saat di-bake (lima pilihan di bawah) | Scene.ky_spring_preset; Scene.ky_spring_preset_hair | |
| Lively | Feel: ringan dan hidup, berayun lalu memantul beberapa kali | Scene.ky_spring_preset:HAIR; Scene.ky_spring_preset_hair:HAIR | |
| Heavy | Feel: lebih berat, cepat diam (bawaan untuk baju) | Scene.ky_spring_preset:CLOTH; Scene.ky_spring_preset_hair:CLOTH | |
| Floaty | Feel: sangat longgar dan lambat, ayunan panjang | Scene.ky_spring_preset:SOFT; Scene.ky_spring_preset_hair:SOFT | |
| Stiff | Feel: hampir tidak bergerak | Scene.ky_spring_preset:STIFF; Scene.ky_spring_preset_hair:STIFF | |
| Calm | Feel: mengikuti kepala dan cepat tenang, rambut tetap rapi (bawaan untuk rambut) | Scene.ky_spring_preset:CALM; Scene.ky_spring_preset_hair:CALM | |
| Physics | Tombol Hair & cloth: rambut dan baju disimulasikan lalu di-bake, bisa bertabrakan dengan badan dan benda (W-09) | kyoushvi.make_hair_cloth; Scene.ky_spring_method:PHYSICS | |
| Damped Tracking | Tombol Hair & cloth: tiap tulang rambut/baju tertinggal sedikit dari gerak lalu menyusul, cara damped tracking MikuMikuRig, di-bake; dengan After Physics di atas hasil Physics, tanpa itu di atas animasi (tanpa tabrakan) (W-09) | kyoushvi.make_damped_track; Scene.ky_spring_method:DAMPED | |
| After Physics | Damped Tracking: Physics dulu (Engine, Feel, Body, Objects, Limit Distance), lalu damped tracking di atas hasilnya; mati = damped tracking saja di atas animasi (W-09 ronde 2) | Scene.ky_spring_after_physics | |
| Engine | Apa yang menggerakkan rambut/baju saat tombol Physics diklik: Auto, Animate Spring, atau PMX Physics (W-08) | Scene.ky_spring_engine | |
| Limit Distance | Penjaga jarak untuk Physics dan Damped Tracking: rambut tidak masuk wajah (Animate Spring: juga badan di dekat posisi diamnya); mati = tanpa penjaga (W-09) | Scene.ky_spring_limit | |
| Tracking Softness | Damped Tracking: seberapa jauh tulang tertinggal dari gerak; 0 = persis animasi, 0,4 = rambut MMR (W-09) | Scene.ky_spring_softness | |
| Ragdoll | Badan jatuh/lemas dengan fisika (Beta) | kyoushvi.make_ragdoll; kyoushvi.clear_ragdoll | |
| Face Sliders | Satu slider per shape key wajah; labelnya nama yang mudah dibaca, nama asli ada di tooltip | kyoushvi.face_set_up; kyoushvi.face_remove | |
| Eyes | Kedip otomatis dan arah pandang (Make Eyes) | kyoushvi.make_eyes; kyoushvi.clear_eyes | |
| Lipsync | Mulut bergerak mengikuti suara vokal | kyoushvi.clear_lipsync | |
| Copy Motion | Menyalin gerak dari satu karakter ke karakter lain | kyoushvi.copy_motion | |
| Fast preview | Tampilan ringan agar play lancar | | |
| Full look | Tampilan lengkap dengan shader dan outline | | |
| Reference | Video/gambar acuan di samping viewport | | |
| Activity | Catatan apa yang baru saja dikerjakan Animate | | |
| Every-frame keys | Simpan key di setiap frame (mati: hanya key yang perlu) | Scene.ky_keys_every_frame | |
| Render Video | Membuat file MP4 dari shot | | |
| Preview Video | Video cepat ukuran 50 % untuk dicek | | |
| Render Image | Gambar diam dari frame sekarang, langsung tersimpan sebagai still_<frame>.png di folder video (U-08) | kyoushvi.render_image | |
| Open Folder | Membuka folder hasil render terakhir di Explorer, file-nya terpilih (U-08) | | |
| After Effects Files | Setelah render Alpha, tulis audio.wav + markers.json di folder PNG untuk After Effects (E-06) | Scene.ky_shot_ae_files | |
| Play | Membuka hasil render terakhir (video atau gambar) di pemutar bawaan Windows (U-08) | | |
| Save .blend now | Menyimpan file .blend sebelum render; muncul bila file belum disimpan atau ada perubahan (U-08) | | |
| Switch IK/FK | Ganti satu lengan/kaki antara IK (digerakkan kontrol tangan/kaki) dan FK (putar tiap tulang) tanpa mengubah pose, pakai snap Rigify (U-06) | kyoushvi.switch_ik_fk | |
| Snap IK/FK | Samakan rantai yang tersembunyi (IK atau FK) dengan pose yang terlihat, tanpa ganti switch (U-06) | kyoushvi.snap_ik_fk | |
| Show Face Keys | Pilih/lepas tulang head (rumah slider wajah) supaya key wajah tampil/hilang di Dope Sheet; tidak mengubah key (U-06) | kyoushvi.show_face_keys | |
| Animate Pose | Pie menu Pose Mode (Shift+Q): IK/FK Arm, IK/FK Leg, Snap, Relax Hands, Neutral Face, Key Selected (U-06) | | |
| Memory Saver | Preset render hemat memori GPU (shadow pool 256 MB, tanpa ray tracing, 32 sample) yang bisa dikembalikan (W-06) | kyoushvi.toggle_laptop_safe | Laptop Safe |
