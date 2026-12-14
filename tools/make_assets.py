"""Membuat aset aplikasi desktop (ikon PNG, font TTF, ilustrasi login, ikon jendela).

Hanya perlu dijalankan jika ikon/font diubah. Hasilnya sudah disertakan di desktop/assets/,
jadi pengguna biasa TIDAK membutuhkan cairosvg.
    pip install cairosvg fonttools brotli pillow
    python tools/make_assets.py
"""
import io
import re
from pathlib import Path

import cairosvg
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "desktop" / "assets"
(OUT / "icons").mkdir(parents=True, exist_ok=True)
(OUT / "fonts").mkdir(parents=True, exist_ok=True)

# Ikon dibagi dengan versi web (templates/_icons.html) supaya dua antarmuka konsisten.
src = (ROOT / "templates" / "_icons.html").read_text(encoding="utf-8")
icons = dict(re.findall(r"\{%-\s*(?:el)?if name == '([a-z-]+)'\s*-%\}(.*?)(?=\{%-\s*(?:elif|endif))", src, re.S))

icons.update({
    "search": '<circle cx="11" cy="11" r="6.8"/><path d="m20 20-3.9-3.9"/>',
    "pencil": '<path d="M4 20h4L19.2 8.8a2.1 2.1 0 0 0 0-3l-1-1a2.1 2.1 0 0 0-3 0L4 16z"/><path d="m13.5 6.5 4 4"/>',
    "trash": '<path d="M4 7h16"/><path d="M9.5 7V4.5h5V7"/><path d="m6 7 .9 12.3a1.5 1.5 0 0 0 1.5 1.4h7.2a1.5 1.5 0 0 0 1.5-1.4L18 7"/><path d="M10 11v6M14 11v6"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "calendar": '<rect x="4" y="5" width="16" height="15" rx="2.6"/><path d="M4 10h16M9 3v4M15 3v4"/>',
    "ban": '<circle cx="12" cy="12" r="9"/><path d="m5.7 5.7 12.6 12.6"/>',
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "eye-off": '<path d="M9.9 5.2A9.6 9.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1"/><path d="M6.3 6.8A17 17 0 0 0 2 12s3.6 7 10 7a9.4 9.4 0 0 0 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="m3 3 18 18"/>',
    "list": '<path d="M8.5 6H20M8.5 12H20M8.5 18H20"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
    "minus": '<path d="M5 12h14"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.3-4.2L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.3 4.2L20 15"/><path d="M20 20v-5h-5"/>',
    "logo": '<rect x="6" y="2" width="12" height="20" rx="3.4" stroke-width="2.3"/><rect x="8.7" y="5" width="6.6" height="13" rx="1.5" fill="#fff" opacity=".28" stroke="none"/><path d="M10.4 20h3.2" stroke-width="2"/>',
})

for name, inner in icons.items():
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="96" height="96" fill="none" '
           f'stroke="#ffffff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{inner}</svg>')
    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(OUT / "icons" / f"{name}.png"))
print(len(icons), "ikon:", ", ".join(sorted(icons)))

# Ilustrasi halaman login: dirender dari SVG yang sama dengan versi web.
cairosvg.svg2png(url=str(ROOT / "static" / "img" / "phone-art.svg"),
                 write_to=str(OUT / "phone-art.png"), output_width=1220)

# Font: woff2 (dari versi web) -> ttf agar bisa dimuat Tkinter.
fonts = ROOT / "static" / "fonts"
for weight, label in ((400, "Regular"), (700, "Bold"), (800, "ExtraBold")):
    f = TTFont(fonts / f"plus-jakarta-sans-latin-{weight}-normal.woff2")
    f.flavor = None
    f.save(OUT / "fonts" / f"PlusJakartaSans-{label}.ttf")
    names = {n.nameID: n.toUnicode() for n in f["name"].names if n.platformID == 3}
    print(label, "family=", names.get(1), "| typographic=", names.get(16), "| sub=", names.get(2))

# Ikon jendela (.ico + .png).
size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, size - 8, size - 8), radius=58, fill="#f08cc8")
logo = Image.open(OUT / "icons" / "logo.png").convert("RGBA").resize((168, 168), Image.LANCZOS)
tint = Image.new("RGBA", logo.size, "#1b0a14")
tint.putalpha(logo.getchannel("A"))
img.alpha_composite(tint, (44, 44))
img.save(OUT / "isewa.png")
img.save(OUT / "isewa.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("selesai")
