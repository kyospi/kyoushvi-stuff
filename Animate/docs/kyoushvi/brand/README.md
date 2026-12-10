# Logo AniMate! by kyoushvi (19 Nov 2026)

| File | Untuk |
|---|---|
| `animate-logo.svg` / `.png` | teks gelap `#151515`, latar terang (PNG transparan, 2400 px) |
| `animate-logo-white.svg` / `.png` | teks putih, latar gelap (PNG transparan, 2400 px) |

- "AniMate!": font **Baltime** (Khurasan Studio). Lisensi menurut `More Info.txt` di zip font: "100% free for personal
  use & commercial use". File font tidak disimpan di repo; logo berupa kurva (SVG path), jadi tidak butuh font terpasang.
- "by kyoushvi": **Quicksand Medium** (SIL Open Font License), abu-abu `#8A8A8A` (versi putih `#A8A8A8`), di pojok kanan bawah.
- Di sidebar (paling atas tab Animate, `branding.draw_logo`): tiga ubin persegi di `setup_wizard/kyoushvi/icons/`,
  dibuat ulang dengan `make_logo_tiles.py` setelah logo diubah (Blender hanya bisa menampilkan gambar persegi di sidebar
  dan memberi jarak 6 px antar gambar; potongan jatuh di sela huruf A|n dan M|a). Screenshot: `docs/kyoushvi/ui/logo_sidebar.png`.
- Dibuat dengan Blender: teks → kurva → path SVG, dan dirender flat (Workbench, view transform Standard) untuk PNG.
