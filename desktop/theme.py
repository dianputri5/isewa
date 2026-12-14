"""Warna, font, dan ikon. Satu-satunya tempat yang tahu 'wajah' aplikasi."""
import sys
import tkinter.font as tkfont
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import customtkinter as ctk
from PIL import Image

ASSETS = Path(__file__).resolve().parent / "assets"

# Hitam hangat dengan satu warna aksen. Pink hanya dipakai untuk hal yang bisa ditekan atau
# yang butuh perhatian, bukan untuk dekorasi, supaya matanya langsung jatuh ke yang penting.
C = SimpleNamespace(
    bg="#0b090d", rail="#09070b", panel="#141119", panel2="#1b1722", raised="#231e2b",
    line="#2a2432", line2="#3a3243",
    ink="#f3ecf1", ink2="#cfc5cd", muted="#8f8490", faint="#5d5460",
    pink="#f08cc8", pink_h="#f7aedb", pink_d="#c9619f", on_pink="#1b0a14", pink_bg="#2b1824",
    coral="#ff6f91", coral_bg="#321620",
    green="#6fcf97", green_bg="#14261c",
    amber="#f5b35c", amber_bg="#2c2113",
    violet="#b98cf6", violet_bg="#231a35",
)

STATUS_TONE = {
    "tersedia": ("Tersedia", C.green, C.green_bg),
    "disewa": ("Disewa", C.amber, C.amber_bg),
    "servis": ("Servis", C.violet, C.violet_bg),
    "aktif": ("Berjalan", C.amber, C.amber_bg),
    "selesai": ("Selesai", C.violet, C.violet_bg),
    "batal": ("Batal", C.muted, C.raised),
    "terlambat": ("Terlambat", C.on_pink, C.pink),
}

_fonts = {"sans": "Segoe UI", "display": "Segoe UI", "mono": "Consolas"}


def init_fonts():
    """Muat Plus Jakarta Sans dari berkas; jika gagal pakai font sistem. Harus dipanggil setelah root dibuat."""
    base = "Segoe UI" if sys.platform.startswith("win") else ("SF Pro Text" if sys.platform == "darwin" else "DejaVu Sans")
    mono = "Consolas" if sys.platform.startswith("win") else ("Menlo" if sys.platform == "darwin" else "DejaVu Sans Mono")
    _fonts.update(sans=base, display=base, mono=mono)
    try:
        ok = all(ctk.FontManager.load_font(str(p)) for p in sorted((ASSETS / "fonts").glob("*.ttf")))
    except Exception:
        ok = False
    if ok:
        if sys.platform.startswith("win"):
            _fonts.update(sans="Plus Jakarta Sans", display="Plus Jakarta Sans ExtraBold")
        else:
            families = set(tkfont.families())
            if "Plus Jakarta Sans" in families:
                _fonts["sans"] = "Plus Jakarta Sans"
            _fonts["display"] = ("Plus Jakarta Sans ExtraBold" if "Plus Jakarta Sans ExtraBold" in families
                                 else _fonts["sans"])
    return _fonts


@lru_cache(maxsize=None)
def font(size, weight="normal", kind="sans"):
    """kind: sans | display (judul besar, tebal) | mono (angka, kode)."""
    if kind == "display" and _fonts["display"] != _fonts["sans"]:
        return ctk.CTkFont(family=_fonts["display"], size=size)
    if kind == "display":
        return ctk.CTkFont(family=_fonts["sans"], size=size, weight="bold")
    return ctk.CTkFont(family=_fonts[kind], size=size, weight=weight)


def mono_family():
    return _fonts["mono"]


def sans_family():
    return _fonts["sans"]


@lru_cache(maxsize=None)
def _mask(name):
    return Image.open(ASSETS / "icons" / f"{name}.png").convert("RGBA")


@lru_cache(maxsize=None)
def icon(name, color=None, size=20):
    """Ikon garis berwarna. Berkasnya putih; di sini diwarnai lewat kanal alfa."""
    base = _mask(name)
    tint = Image.new("RGBA", base.size, color or C.ink2)
    tint.putalpha(base.getchannel("A"))
    return ctk.CTkImage(light_image=tint, dark_image=tint, size=(size, size))


@lru_cache(maxsize=None)
def picture(filename, width):
    img = Image.open(ASSETS / filename).convert("RGBA")
    height = round(img.height * width / img.width)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(width, height))


# Warna bodi ponsel untuk gambar di etalase. Nama warna berasal dari data unit.
BODY_COLORS = {
    "midnight": "#2b2f3a", "starlight": "#e3dccf", "blue": "#6b8db5", "deep purple": "#6a5585",
    "purple": "#8c73ad", "pink": "#eaa9c6", "natural titanium": "#aaa398", "black titanium": "#3b3b3f",
    "white titanium": "#d9d6cf", "desert titanium": "#c7a989", "ultramarine": "#7387e0",
    "teal": "#6fb1ad", "green": "#8fb59a", "red": "#c9434f", "yellow": "#e7cf73", "silver": "#cfcfd3",
    "gold": "#d9c08a", "graphite": "#4a4b50", "biru": "#6b8db5", "hitam": "#2b2f3a", "putih": "#e8e4dc",
}


def body_color(name):
    return BODY_COLORS.get((name or "").strip().lower(), "#7f7683")


def mix(hex_a, hex_b, t):
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))
