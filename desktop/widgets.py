"""Komponen kecil yang dipakai ulang di semua halaman."""
import sys
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import theme
from .theme import ASSETS, C, STATUS_TONE, font, icon, mix


# ---------------------------------------------------------------- jendela
def set_window_icon(win):
    """CustomTkinter memasang ikon bawaannya di Windows; timpa dengan ikon iSewa."""
    try:
        if sys.platform.startswith("win"):
            win.after(250, lambda: win.iconbitmap(str(ASSETS / "isewa.ico")))
        else:
            from tkinter import PhotoImage
            win._icon_ref = PhotoImage(file=str(ASSETS / "isewa.png"))
            win.iconphoto(True, win._icon_ref)
    except Exception:
        pass


# ---------------------------------------------------------------- tombol & label
_KINDS = {
    "primary": dict(fg_color=C.pink, hover_color=C.pink_h, text_color=C.on_pink, border_width=0),
    "ghost": dict(fg_color="transparent", hover_color=C.raised, text_color=C.ink, border_width=1, border_color=C.line2),
    "quiet": dict(fg_color="transparent", hover_color=C.raised, text_color=C.ink2, border_width=0),
    "danger": dict(fg_color="transparent", hover_color=C.coral_bg, text_color=C.coral, border_width=1, border_color="#5a2634"),
}


def button(master, text="", kind="primary", icon_name=None, command=None, width=None, height=34, size=13):
    spec = dict(_KINDS[kind])
    img = icon(icon_name, spec["text_color"], 17 if text else 18) if icon_name else None
    if width is None:
        width = height if (icon_name and not text) else 0
    return ctk.CTkButton(
        master, text=text, image=img, command=command, height=height, width=width or 28,
        corner_radius=10, font=font(size, "bold"), compound="left", cursor="hand2", **spec)


def label(master, text, size=13, color=None, weight="normal", kind="sans", **kw):
    kw.setdefault("font", font(size, weight, kind))  # pemanggil boleh memberi font sendiri (mis. mono)
    return ctk.CTkLabel(master, text=text, text_color=color or C.ink, **kw)


def pill(master, key, text=None):
    name, fg, bg = STATUS_TONE[key]
    return ctk.CTkLabel(master, text=f"  {text or name}  ", font=font(11, "bold"), text_color=fg,
                        fg_color=bg, corner_radius=99, height=22)


def avatar(master, name, size=34, tone=None):
    palette = [C.pink, C.violet, C.green, C.amber, "#7fb2e5", C.coral]
    colour = tone or palette[sum(map(ord, name or "?")) % len(palette)]
    return ctk.CTkLabel(master, text=(name or "?")[:1].upper(), width=size, height=size, corner_radius=size,
                        fg_color=mix(C.panel, colour, .22), text_color=colour, font=font(int(size * .42), "bold"))


def divider(master, vertical=False):
    return ctk.CTkFrame(master, fg_color=C.line, width=1 if vertical else 0, height=0 if vertical else 1)


# ---------------------------------------------------------------- input
def entry(master, placeholder="", show=None, width=0, height=40):
    e = ctk.CTkEntry(master, placeholder_text=placeholder, show=show, height=height, width=width or 140,
                     corner_radius=10, border_width=1, border_color=C.line, fg_color=C.panel2,
                     text_color=C.ink, placeholder_text_color=C.faint, font=font(13))
    e.bind("<FocusIn>", lambda _e: e.configure(border_color=C.pink_d), add="+")
    e.bind("<FocusOut>", lambda _e: e.configure(border_color=C.line), add="+")
    return e


def combo(master, values, width=0, height=40, command=None):
    return ctk.CTkComboBox(
        master, values=values or [""], state="readonly", height=height, width=width or 140, corner_radius=10,
        border_width=1, border_color=C.line, fg_color=C.panel2, button_color=C.raised,
        button_hover_color=C.line2, dropdown_fg_color=C.panel2, dropdown_hover_color=C.raised,
        dropdown_text_color=C.ink, text_color=C.ink, font=font(13), dropdown_font=font(13), command=command)


class Field(ctk.CTkFrame):
    """Label + isi + pesan galat di bawahnya (galat ditampilkan di tempat, bukan dialog pop-up)."""

    def __init__(self, master, text, hint=None):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        label(head, text, 12, C.ink2, "bold").pack(side="left")
        if hint:
            label(head, hint, 11, C.faint).pack(side="right")
        self.err = label(self, "", 11, C.coral, anchor="w", height=14)
        self.err.grid(row=2, column=0, sticky="w")

    def put(self, widget):
        widget.grid(in_=self, row=1, column=0, sticky="ew")
        return widget

    def fail(self, message):
        self.err.configure(text=message)

    def clear(self):
        self.err.configure(text="")


class SearchBox(ctk.CTkFrame):
    def __init__(self, master, placeholder="Cari", on_change=None, width=260):
        super().__init__(master, fg_color=C.panel2, corner_radius=10, border_width=1, border_color=C.line,
                         height=36, width=width)
        self.pack_propagate(False)
        ctk.CTkLabel(self, text="", image=icon("search", C.muted, 16), width=16).pack(side="left", padx=(11, 4))
        self.entry = ctk.CTkEntry(self, placeholder_text=placeholder, border_width=0,
                                  fg_color="transparent", text_color=C.ink, placeholder_text_color=C.faint,
                                  font=font(13), height=32)
        self.entry.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.entry.bind("<FocusIn>", lambda _e: self.configure(border_color=C.pink_d), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self.configure(border_color=C.line), add="+")
        if on_change:
            self.entry.bind("<KeyRelease>", lambda _e: on_change(self.entry.get()), add="+")

    def focus(self):
        self.entry.focus_set()


class ChipBar(ctk.CTkFrame):
    """Penyaring cepat: satu pilihan aktif, jumlah item tampil di samping nama."""

    def __init__(self, master, options, on_change, initial=None):
        super().__init__(master, fg_color="transparent")
        self.options, self.on_change, self.value = options, on_change, initial or options[0][0]
        self.buttons, self.counts = {}, {}
        for key, text in options:
            b = ctk.CTkButton(self, text=text, height=30, corner_radius=99, font=font(12, "bold"),
                              border_width=1, cursor="hand2", command=lambda k=key: self.select(k))
            b.pack(side="left", padx=(0, 6))
            self.buttons[key] = b
        self._paint()

    def select(self, key):
        self.value = key
        self._paint()
        self.on_change(key)

    def set_counts(self, counts):
        self.counts = counts
        self._paint()

    def _paint(self):
        for key, text in self.options:
            n = self.counts.get(key)
            b = self.buttons[key]
            b.configure(text=f"{text}  {n}" if n is not None else text)
            if key == self.value:
                b.configure(fg_color=C.pink_bg, hover_color=C.pink_bg, text_color=C.pink, border_color=C.pink_d)
            else:
                b.configure(fg_color="transparent", hover_color=C.raised, text_color=C.muted, border_color=C.line)


# ---------------------------------------------------------------- umpan balik
_toast = {"frame": None, "job": None}


def toast(root, text, tone="ok"):
    colour, ico = {"ok": (C.green, "check"), "error": (C.coral, "alert-circle"), "info": (C.pink, "info")}[tone]
    if _toast["frame"] is not None:
        try:
            root.after_cancel(_toast["job"])
            _toast["frame"].destroy()
        except Exception:
            pass
    f = ctk.CTkFrame(root, fg_color=C.raised, corner_radius=12, border_width=1, border_color=mix(C.raised, colour, .45))
    ctk.CTkFrame(f, fg_color=colour, width=3, corner_radius=2).pack(side="left", fill="y", padx=(10, 0), pady=10)
    ctk.CTkLabel(f, text="", image=icon(ico, colour, 18), width=18).pack(side="left", padx=(10, 6), pady=12)
    label(f, text, 13, C.ink, "bold", wraplength=320, justify="left").pack(side="left", padx=(0, 16), pady=12)
    f.place(relx=1.0, rely=1.0, anchor="se", x=-24, y=-24)
    f.lift()
    _toast["frame"] = f
    _toast["job"] = root.after(3600, lambda: (f.destroy(), _toast.update(frame=None)))


class Modal(ctk.CTkToplevel):
    """Dialog tengah layar: judul, isi, tombol bawah. Esc menutup, Enter menjalankan aksi utama."""

    def __init__(self, master, title, subtitle=None, width=460):
        super().__init__(master, fg_color=C.panel)
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self._parent = master.winfo_toplevel()
        self.transient(self._parent)
        set_window_icon(self)
        self.primary = None
        self.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=26, pady=(22, 0))
        head.grid_columnconfigure(0, weight=1)
        label(head, title, 19, C.ink, "bold", kind="display", anchor="w").grid(row=0, column=0, sticky="w")
        button(head, "", "quiet", "x", self.destroy, height=30).grid(row=0, column=1, sticky="e")
        if subtitle:
            label(head, subtitle, 12, C.muted, anchor="w", wraplength=width - 100, justify="left").grid(
                row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.body = ctk.CTkFrame(self, fg_color="transparent", width=width)
        self.body.grid(row=1, column=0, sticky="ew", padx=26, pady=(18, 4))
        self.body.grid_columnconfigure(0, weight=1)
        self.foot = ctk.CTkFrame(self, fg_color="transparent")
        self.foot.grid(row=2, column=0, sticky="e", padx=26, pady=(8, 22))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.primary and self.primary.invoke())
        self.after(20, self._present)

    def actions(self, *buttons):
        for b in buttons:
            b.pack(side="right", padx=(8, 0))
        self.primary = buttons[0]

    def _present(self):
        self.update_idletasks()
        p = self._parent
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + max((p.winfo_height() - self.winfo_reqheight()) // 3, 20)
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.lift()
        self.after(60, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass


def confirm(master, title, message, action_text, on_confirm, danger=False, icon_name=None):
    m = Modal(master, title, width=420)
    label(m.body, message, 13, C.ink2, anchor="w", wraplength=400, justify="left").grid(row=0, column=0, sticky="w")

    def go():
        m.destroy()
        on_confirm()

    m.actions(button(m.foot, action_text, "danger" if danger else "primary", icon_name, go, height=36),
              button(m.foot, "Batal", "quiet", None, m.destroy, height=36))
    return m


# ---------------------------------------------------------------- gambar (PIL, anti-alias)
@lru_cache(maxsize=None)
def phone_image(color, w=78, h=150, faded=False):
    """Punggung ponsel kecil untuk etalase, digambar 4x lalu diperkecil agar tepinya halus."""
    S, out = 4, 2
    W, H = w * S, h * S
    r = int(W * .21)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=255)
    grad = Image.new("RGBA", (W, H))
    gd = ImageDraw.Draw(grad)
    top, bottom = mix(color, "#ffffff", .20), mix(color, "#000000", .42)
    for y in range(H):
        gd.line([(0, y), (W, y)], fill=mix(top, bottom, y / H))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, outline=mix(color, "#ffffff", .38), width=S)
    # kilau vertikal di sisi kiri
    shine = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shine).rounded_rectangle((W * .10, H * .30, W * .17, H * .92), radius=int(W * .035),
                                            fill=(255, 255, 255, 34))
    img.alpha_composite(Image.composite(shine, Image.new("RGBA", (W, H), (0, 0, 0, 0)), mask))
    # modul kamera
    px1, py1, px2, py2 = W * .09, H * .045, W * .63, H * .285
    d.rounded_rectangle((px1, py1, px2, py2), radius=int(W * .13), fill=mix(color, "#000000", .55),
                        outline=mix(color, "#ffffff", .30), width=int(S * .8))
    lens_r = W * .095
    for cx, cy in ((px1 + (px2 - px1) * .34, py1 + (py2 - py1) * .30),
                   (px1 + (px2 - px1) * .34, py1 + (py2 - py1) * .72),
                   (px1 + (px2 - px1) * .73, py1 + (py2 - py1) * .51)):
        d.ellipse((cx - lens_r, cy - lens_r, cx + lens_r, cy + lens_r), fill="#0d0a10",
                  outline=mix(color, "#ffffff", .45), width=int(S * .9))
        ir = lens_r * .58
        d.ellipse((cx - ir, cy - ir, cx + ir, cy + ir), fill="#262a52")
        hr = lens_r * .2
        d.ellipse((cx - ir * .55 - hr, cy - ir * .55 - hr, cx - ir * .55 + hr, cy - ir * .55 + hr), fill="#aab2ff")
    fx, fy = px2 - (px2 - px1) * .17, py1 + (py2 - py1) * .17
    d.ellipse((fx - S * 2, fy - S * 2, fx + S * 2, fy + S * 2), fill="#f4d9b5")
    img = img.resize((w * out, h * out), Image.LANCZOS)
    if faded:
        img.putalpha(img.getchannel("A").point(lambda a: int(a * .38)))
    return ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))


def spark_image(values, w, h, color=C.pink):
    """Grafik garis kecil dengan area di bawahnya. Nilai nol tetap tergambar (garis datar di dasar)."""
    S = 3
    W, H = w * S, h * S
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad_x, pad_t, pad_b = 8 * S, 14 * S, 10 * S
    top = max(values) or 1
    pts = []
    for i, v in enumerate(values):
        x = pad_x + (W - 2 * pad_x) * i / max(len(values) - 1, 1)
        y = H - pad_b - (H - pad_t - pad_b) * (v / top)
        pts.append((x, y))
    for frac in (0, .5, 1):
        y = H - pad_b - (H - pad_t - pad_b) * frac
        d.line([(pad_x, y), (W - pad_x, y)], fill=mix(C.panel, C.line2, .55), width=S)
    area = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(area)
    ad.polygon(pts + [(pts[-1][0], H - pad_b), (pts[0][0], H - pad_b)], fill=color + "2e")
    img.alpha_composite(area)
    d.line(pts, fill=color, width=int(2.2 * S), joint="curve")
    for i, (x, y) in enumerate(pts):
        if values[i] > 0 or i == len(pts) - 1:
            rr = (4.2 if i == len(pts) - 1 else 2.6) * S
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=color if i == len(pts) - 1 else C.panel,
                      outline=color, width=int(1.6 * S))
    img = img.resize((w * 2, h * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))


class Track(ctk.CTkFrame):
    """Garis waktu sewa: terisi dari tanggal mulai ke jatuh tempo; melewati batas jadi merah muda tua."""

    def __init__(self, master, start, due, today, width=170):
        super().__init__(master, fg_color=C.raised, corner_radius=4, height=8, width=width)
        total = max((due - start).days, 1)
        used = (today - start).days
        ratio = max(min(used / total, 1.0), 0.02)
        late = today > due
        fill = ctk.CTkFrame(self, fg_color=C.coral if late else (C.amber if used / total > .75 else C.pink),
                            corner_radius=4)
        fill.place(relx=0, rely=0, relwidth=ratio, relheight=1)


class Segments(ctk.CTkFrame):
    """Satu batang berisi beberapa segmen proporsional (tersedia / disewa / servis)."""

    def __init__(self, master, parts, height=16):
        super().__init__(master, fg_color=C.raised, corner_radius=height // 2, height=height)
        total = sum(v for v, _ in parts) or 1
        x = 0.0
        shown = [(v, c) for v, c in parts if v > 0]
        for i, (v, colour) in enumerate(shown):
            share = v / total
            seg = ctk.CTkFrame(self, fg_color=colour, corner_radius=height // 2)
            seg.place(relx=x, rely=0, relwidth=max(share - (0.006 if i < len(shown) - 1 else 0), 0.01), relheight=1)
            x += share
