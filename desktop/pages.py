"""Halaman-halaman utama dan dialognya."""
from datetime import date, timedelta

import customtkinter as ctk

from .service import ServiceError, SessionExpired, rupiah
from .theme import C, body_color, font, icon, mono_family
from .widgets import (ChipBar, Field, Modal, SearchBox, Segments, Track, avatar, button, combo, confirm, divider,
                      entry, label, phone_image, pill, spark_image, toast)

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]


def d(value):
    return value if isinstance(value, date) else date.fromisoformat(value)


def short(value):
    x = d(value)
    return f"{x.day:02d} {BULAN[x.month - 1]}"


def long_date(value):
    x = d(value)
    return f"{HARI[x.weekday()]}, {x.day} {BULAN[x.month - 1]} {x.year}"


def mono(size, weight="normal"):
    return ctk.CTkFont(family=mono_family(), size=size, weight=weight)


def panel(master, **kw):
    return ctk.CTkFrame(master, fg_color=C.panel, corner_radius=16, border_width=1, border_color=C.line, **kw)


def caption(master, text):
    return label(master, text.upper(), 10, C.muted, "bold")


def empty_state(master, icon_name, title, hint):
    box = ctk.CTkFrame(master, fg_color="transparent")
    ctk.CTkLabel(box, text="", image=icon(icon_name, C.faint, 34)).pack(pady=(46, 10))
    label(box, title, 15, C.ink2, "bold").pack()
    label(box, hint, 12, C.muted, wraplength=360).pack(pady=(4, 0))
    return box


class Page(ctk.CTkFrame):
    title, subtitle = "", ""

    def __init__(self, shell):
        super().__init__(shell.content, fg_color="transparent")
        self.shell, self.svc = shell, shell.svc

    def refresh(self):
        pass

    def primary_action(self):
        return None

    def run(self, fn, *args, ok=None, **kw):
        """Jalankan operasi layanan; galat ditampilkan sebagai toast, sesi habis mengunci aplikasi."""
        try:
            result = fn(*args, **kw)
        except SessionExpired as err:
            self.shell.app.lock(str(err))
            return None, False
        except ServiceError as err:
            toast(self.shell.app, str(err), "error")
            return None, False
        if ok:
            toast(self.shell.app, ok, "ok")
        return result, True


# ====================================================================== aksi sewa (dipakai 2 halaman)
def rental_actions(parent, page, rental, today, after):
    svc = page.svc
    box = ctk.CTkFrame(parent, fg_color="transparent")
    if rental["status"] != "aktif":
        return box
    if svc.can("rental.return"):
        button(box, "Kembalikan", "primary", "undo", lambda: ask_return(page, rental, after), height=30, size=12).pack(side="left")
    if svc.can("rental.cancel"):
        button(box, "", "danger", "ban", lambda: ask_cancel(page, rental, after), height=30, width=30).pack(side="left", padx=(6, 0))
    return box


def ask_return(page, rental, after):
    days, fee = page.svc.late_fee_preview(rental)
    msg = f"{rental['model']} ({rental['code']}) dari {rental['customer']} akan ditandai kembali dan unit tersedia lagi."
    if days:
        msg += f"\n\nTerlambat {days} hari. Denda {rupiah(fee)} ({days} × {rupiah(rental['daily_price'])}) akan dicatat."
    confirm(page, "Terima pengembalian?", msg, "Terima unit", lambda: _close(page, rental, "selesai", after), icon_name="undo")


def ask_cancel(page, rental, after):
    confirm(page, "Batalkan transaksi?",
            f"Transaksi #{rental['id']} ({rental['model']}, {rental['customer']}) dibatalkan tanpa denda. "
            "Unit kembali tersedia dan transaksi tidak dihitung sebagai pendapatan.",
            "Batalkan transaksi", lambda: _close(page, rental, "batal", after), danger=True, icon_name="ban")


def _close(page, rental, status, after):
    fee, ok = page.run(page.svc.rental_close, rental["id"], status,
                       ok="Unit dikembalikan." if status == "selesai" else "Transaksi dibatalkan.")
    if ok:
        after()


# ====================================================================== ringkasan
class DashboardPage(Page):
    title, subtitle = "Ringkasan", "Kondisi etalase dan sewa yang sedang berjalan"

    def __init__(self, shell):
        super().__init__(shell)
        self.grid_columnconfigure(0, weight=1)
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.body.pack(fill="both", expand=True)
        self.body.grid_columnconfigure(0, weight=1)

    def refresh(self):
        data, ok = self.run(self.svc.dashboard)
        if not ok:
            return
        for w in self.body.winfo_children():
            w.destroy()
        today = d(data["today"])
        self.subtitle = long_date(today)
        top = ctk.CTkFrame(self.body, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(2, 14))
        top.grid_columnconfigure(0, weight=1)
        self._rack(top, data).grid(row=0, column=0, sticky="nsew")
        if data["revenue"] is not None:
            self._revenue(top, data).grid(row=0, column=1, sticky="nsew", padx=(14, 0))

        row = 1
        if data["terlambat"]:
            self._late_band(data, today).grid(row=row, column=0, sticky="ew", pady=(0, 14))
            row += 1
        if self.svc.can("rental.read"):
            self._active(data, today).grid(row=row, column=0, sticky="ew")
        else:
            self._available(data).grid(row=row, column=0, sticky="ew")

    # --- rak unit
    def _rack(self, master, data):
        p = panel(master)
        p.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(p, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 0))
        caption(head, "Rak unit").pack(side="left")
        if data["pelanggan"] is not None:
            label(head, f"{data['pelanggan']} pelanggan terdaftar", 12, C.muted).pack(side="right")
        big = ctk.CTkFrame(p, fg_color="transparent")
        big.grid(row=1, column=0, sticky="w", padx=22, pady=(6, 12))
        label(big, str(data["total"]), 46, C.ink, kind="display").pack(side="left")
        label(big, "unit di inventaris", 13, C.muted).pack(side="left", padx=(10, 0), pady=(18, 0))
        Segments(p, [(data["tersedia"], C.green), (data["disewa"], C.pink), (data["servis"], C.violet)]).grid(
            row=2, column=0, sticky="ew", padx=22)
        legend = ctk.CTkFrame(p, fg_color="transparent")
        legend.grid(row=3, column=0, sticky="ew", padx=22, pady=(14, 20))
        for i, (n, text, colour) in enumerate([(data["tersedia"], "Tersedia", C.green), (data["disewa"], "Sedang disewa", C.pink),
                                               (data["servis"], "Servis", C.violet)]):
            legend.grid_columnconfigure(i, weight=1, uniform="lg")
            cell = ctk.CTkFrame(legend, fg_color="transparent")
            cell.grid(row=0, column=i, sticky="w")
            ctk.CTkFrame(cell, fg_color=colour, width=9, height=9, corner_radius=5).grid(row=0, column=0, padx=(0, 7), pady=(6, 0), sticky="n")
            label(cell, str(n), 24, C.ink, "bold", kind="display").grid(row=0, column=1, sticky="w")
            label(cell, text, 12, C.muted).grid(row=1, column=1, sticky="w")
        return p

    # --- pendapatan
    def _revenue(self, master, data):
        p = panel(master, width=430)
        p.grid_columnconfigure(0, weight=1)
        caption(p, "Pendapatan (khusus admin)").grid(row=0, column=0, sticky="w", padx=22, pady=(18, 0))
        label(p, rupiah(data["revenue"]), 30, C.ink, kind="display").grid(row=1, column=0, sticky="w", padx=22, pady=(4, 0))
        last = sum(v for _, v in data["series"])
        label(p, f"{rupiah(last)} dari sewa baru 14 hari terakhir", 12, C.muted).grid(row=2, column=0, sticky="w", padx=22)
        ctk.CTkLabel(p, text="", image=spark_image([v for _, v in data["series"]], 386, 82)).grid(
            row=3, column=0, padx=22, pady=(8, 4))
        foot = ctk.CTkFrame(p, fg_color="transparent")
        foot.grid(row=4, column=0, sticky="ew", padx=26, pady=(0, 14))
        label(foot, short(data["series"][0][0]), 10, C.faint).pack(side="left")
        label(foot, "hari ini", 10, C.faint).pack(side="right")
        return p

    # --- sewa terlambat
    def _late_band(self, data, today):
        late = [r for r in data["active"] if d(r["due_date"]) < today]
        band = ctk.CTkFrame(self.body, fg_color=C.coral_bg, corner_radius=14, border_width=1, border_color="#5a2634")
        ctk.CTkLabel(band, text="", image=icon("alert", C.coral, 22)).pack(side="left", padx=(18, 12), pady=14)
        names = ", ".join(f"{r['customer']} ({r['model']})" for r in late[:3]) + (" dan lainnya" if len(late) > 3 else "")
        txt = ctk.CTkFrame(band, fg_color="transparent")
        txt.pack(side="left", fill="x", expand=True, pady=10)
        label(txt, f"{len(late)} sewa melewati jatuh tempo", 14, C.coral, "bold", anchor="w").pack(anchor="w")
        label(txt, names, 12, C.ink2, anchor="w").pack(anchor="w")
        button(band, "Tinjau", "ghost", "arrow", lambda: self.shell.go("rentals", filter_key="terlambat"), height=32).pack(side="right", padx=16)
        return band

    # --- sewa berjalan
    def _active(self, data, today):
        wrap = ctk.CTkFrame(self.body, fg_color="transparent")
        wrap.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(wrap, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(2, 8))
        label(head, "Sewa berjalan", 16, C.ink, "bold", kind="display").pack(side="left")
        label(head, f"{len(data['active'])} transaksi", 12, C.muted).pack(side="left", padx=10, pady=(3, 0))
        if not data["active"]:
            empty_state(wrap, "check", "Semua unit sudah kembali", "Tidak ada sewa berjalan saat ini.").grid(row=1, column=0, pady=10)
            return wrap
        for i, r in enumerate(data["active"]):
            self._rental_row(wrap, r, today).grid(row=i + 1, column=0, sticky="ew", pady=3)
        return wrap

    def _rental_row(self, master, r, today):
        row = ctk.CTkFrame(master, fg_color=C.panel, corner_radius=14, border_width=1, border_color=C.line)
        for i, (w, minsize) in enumerate([(3, 190), (2, 130), (3, 230), (1, 110), (0, 170)]):
            row.grid_columnconfigure(i, weight=w, minsize=minsize)
        late = d(r["due_date"]) < today
        u = ctk.CTkFrame(row, fg_color="transparent")
        u.grid(row=0, column=0, sticky="w", padx=(18, 8), pady=12)
        label(u, r["model"], 14, C.ink, "bold", anchor="w").pack(anchor="w")
        label(u, r["code"], 11, C.muted, anchor="w", font=mono(11)).pack(anchor="w")
        c = ctk.CTkFrame(row, fg_color="transparent")
        c.grid(row=0, column=1, sticky="w", padx=8)
        avatar(c, r["customer"], 26).pack(side="left")
        label(c, r["customer"], 13, C.ink2).pack(side="left", padx=8)
        t = ctk.CTkFrame(row, fg_color="transparent")
        t.grid(row=0, column=2, sticky="w", padx=8)
        Track(t, d(r["start_date"]), d(r["due_date"]), today).pack(anchor="w")
        if late:
            late_days = (today - d(r["due_date"])).days
            label(t, f"Terlambat {late_days} hari · jatuh tempo {short(r['due_date'])}", 11, C.coral, "bold").pack(anchor="w", pady=(5, 0))
        else:
            left = (d(r["due_date"]) - today).days
            when = "hari ini" if left == 0 else f"{left} hari lagi"
            label(t, f"{short(r['start_date'])} → {short(r['due_date'])} · {when}", 11, C.muted).pack(anchor="w", pady=(5, 0))
        label(row, rupiah(r["total"]), 13, C.ink, "bold", font=mono(13, "bold")).grid(row=0, column=3, sticky="w", padx=8)
        rental_actions(row, self, r, today, self.refresh).grid(row=0, column=4, sticky="e", padx=(8, 16))
        return row

    # --- untuk role tanpa akses sewa
    def _available(self, data):
        wrap = ctk.CTkFrame(self.body, fg_color="transparent")
        wrap.grid_columnconfigure(0, weight=1)
        label(wrap, "Unit siap disewa", 16, C.ink, "bold", kind="display").grid(row=0, column=0, sticky="w", pady=(2, 8))
        if not data["available"]:
            empty_state(wrap, "phone", "Belum ada unit tersedia", "Semua unit sedang disewa atau diservis.").grid(row=1, column=0)
        for i, u in enumerate(data["available"]):
            r = ctk.CTkFrame(wrap, fg_color=C.panel, corner_radius=12, border_width=1, border_color=C.line)
            r.grid(row=i + 1, column=0, sticky="ew", pady=3)
            r.grid_columnconfigure(1, weight=1)
            label(r, u["code"], 12, C.muted, font=mono(12)).grid(row=0, column=0, padx=18, pady=12)
            label(r, f"{u['model']} · {u['storage']} · {u['color']}", 13, C.ink, "bold", anchor="w").grid(row=0, column=1, sticky="w")
            label(r, rupiah(u["daily_price"]) + " / hari", 13, C.ink2, font=mono(13)).grid(row=0, column=2, padx=18)
        return wrap


# ====================================================================== etalase unit
class UnitsPage(Page):
    title, subtitle = "Etalase unit", "Semua iPhone yang bisa disewa"
    CARD_W = 240

    def __init__(self, shell):
        super().__init__(shell)
        self.rows, self.query, self.status = [], "", "semua"
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.search = SearchBox(bar, "Cari model, kode, atau warna", self._on_search, width=290)
        self.search.pack(side="left")
        self.chips = ChipBar(bar, [("semua", "Semua"), ("tersedia", "Tersedia"), ("disewa", "Disewa"), ("servis", "Servis")],
                             self._on_chip)
        self.chips.pack(side="left", padx=16)
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.pack(fill="both", expand=True)
        self.cards, self._job, self._cols = [], None, 0
        self.bind("<Configure>", self._on_resize)

    def primary_action(self):
        if self.svc.can("unit.manage"):
            return ("Tambah unit", "plus", lambda: UnitDialog(self, None, self.refresh))

    def focus_search(self):
        self.search.focus()

    def refresh(self):
        rows, ok = self.run(self.svc.units)
        if ok:
            self.rows = rows
            self.chips.set_counts({"semua": len(rows), **{s: sum(1 for r in rows if r["status"] == s) for s in ("tersedia", "disewa", "servis")}})
            self._render()

    def _on_search(self, text):
        self.query = text.strip().lower()
        self._render()

    def _on_chip(self, key):
        self.status = key
        self._render()

    def _render(self):
        for c in self.cards:
            c.destroy()
        self.cards = []
        for w in self.scroll.winfo_children():
            if w not in self.cards:
                w.destroy()
        shown = [r for r in self.rows if (self.status == "semua" or r["status"] == self.status)
                 and self.query in f"{r['code']} {r['model']} {r['color']} {r['storage']}".lower()]
        if not shown:
            empty_state(self.scroll, "search", "Tidak ada unit yang cocok", "Ubah kata kunci atau penyaring status.").grid(row=0, column=0, columnspan=6)
            return
        self.cards = [self._card(r) for r in shown]
        self._cols = 0
        self._layout()

    def _on_resize(self, _e):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(120, self._layout)

    def _layout(self):
        self._job = None
        width = max(self.scroll.winfo_width(), self.winfo_width() - 20)
        cols = max(1, width // (self.CARD_W + 16))
        if cols == self._cols and all(c.winfo_manager() for c in self.cards):
            return
        self._cols = cols
        for c in range(8):
            self.scroll.grid_columnconfigure(c, weight=1 if c < cols else 0)
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols, padx=8, pady=8, sticky="n")

    def _card(self, r):
        free = r["status"] == "tersedia"
        card = ctk.CTkFrame(self.scroll, fg_color=C.panel, corner_radius=18, border_width=1, border_color=C.line, width=self.CARD_W)
        card.grid_columnconfigure(0, weight=1)
        stage = ctk.CTkFrame(card, fg_color=C.panel2, corner_radius=14, height=196)
        stage.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        stage.grid_propagate(False)
        ctk.CTkLabel(stage, text="", image=phone_image(body_color(r["color"]), 82, 158, faded=not free)).place(relx=.5, rely=.5, anchor="center")
        pill(stage, r["status"]).place(x=10, y=10)
        label(stage, r["code"], 11, C.muted, font=mono(11)).place(relx=1.0, x=-12, y=11, anchor="ne")
        label(card, r["model"], 15, C.ink, "bold", anchor="w").grid(row=1, column=0, sticky="w", padx=16)
        label(card, f"{r['storage']}  ·  {r['color']}", 12, C.muted, anchor="w").grid(row=2, column=0, sticky="w", padx=16)
        price = ctk.CTkFrame(card, fg_color="transparent")
        price.grid(row=3, column=0, sticky="w", padx=16, pady=(8, 0))
        label(price, rupiah(r["daily_price"]), 15, C.ink, "bold", font=mono(15, "bold")).pack(side="left")
        label(price, "/ hari", 11, C.muted).pack(side="left", padx=(5, 0), pady=(3, 0))
        foot = ctk.CTkFrame(card, fg_color="transparent")
        foot.grid(row=4, column=0, sticky="ew", padx=12, pady=(10, 14))
        foot.grid_columnconfigure(0, weight=1)
        if free and self.svc.can("rental.create"):
            button(foot, "Sewakan", "primary", "arrow", lambda u=r: RentalDialog(self, u["id"], self._after_rent), height=32, size=12).grid(row=0, column=0, sticky="w", padx=4)
        elif r["status"] == "disewa":
            txt = f"Kembali {short(r['due_date'])}" if r.get("due_date") else "Sedang disewa"
            label(foot, txt, 12, C.amber, "bold").grid(row=0, column=0, sticky="w", padx=6)
        elif r["status"] == "servis":
            label(foot, "Sedang diservis", 12, C.violet, "bold").grid(row=0, column=0, sticky="w", padx=6)
        if self.svc.can("unit.manage"):
            tools = ctk.CTkFrame(foot, fg_color="transparent")
            tools.grid(row=0, column=1, sticky="e")
            button(tools, "", "quiet", "pencil", lambda u=r: UnitDialog(self, u, self.refresh), height=30, width=30).pack(side="left")
            button(tools, "", "quiet", "trash", lambda u=r: self._delete(u), height=30, width=30).pack(side="left")
        return card

    def _after_rent(self):
        self.refresh()

    def _delete(self, unit):
        if unit["status"] == "disewa":
            toast(self.shell.app, "Unit sedang disewa, kembalikan dulu sebelum menghapus.", "error")
            return
        confirm(self, "Hapus unit?", f"{unit['model']} ({unit['code']}) dihapus dari inventaris. "
                "Unit yang punya riwayat sewa tidak dapat dihapus.", "Hapus unit",
                lambda: self._do_delete(unit), danger=True)

    def _do_delete(self, unit):
        _, ok = self.run(self.svc.unit_delete, unit["id"], ok="Unit dihapus.")
        if ok:
            self.refresh()


class UnitDialog(Modal):
    def __init__(self, page, unit, done):
        super().__init__(page, "Ubah unit" if unit else "Unit baru",
                         f"Kode {unit['code']}" if unit else "Tambahkan iPhone ke inventaris", width=440)
        self.page, self.unit, self.done = page, unit, done
        self.fields = {}
        spec = [("code", "Kode unit", "IP-009"), ("model", "Model", "iPhone 15 Pro"), ("storage", "Kapasitas", "256 GB"),
                ("color", "Warna", "Natural Titanium"), ("daily_price", "Tarif per hari (Rp)", "150000")]
        for i, (key, text, ph) in enumerate(spec):
            f = Field(self.body, text)
            f.grid(row=i, column=0, sticky="ew", pady=(0, 8))
            e = f.put(entry(f, ph))
            if unit:
                e.insert(0, str(unit[key]))
            self.fields[key] = e
        if unit and unit["status"] != "disewa":
            f = Field(self.body, "Status")
            f.grid(row=len(spec), column=0, sticky="ew")
            self.status = f.put(combo(f, ["tersedia", "servis"]))
            self.status.set(unit["status"])
        else:
            self.status = None
        self.err = label(self.body, "", 12, C.coral, anchor="w", wraplength=390, justify="left")
        self.err.grid(row=10, column=0, sticky="w", pady=(4, 0))
        self.actions(button(self.foot, "Simpan", "primary", "check", self.save, height=36), button(self.foot, "Batal", "quiet", None, self.destroy, height=36))
        self.after(120, self.fields["code"].focus_set)

    def save(self):
        form = {k: e.get() for k, e in self.fields.items()}
        if self.status:
            form["status"] = self.status.get()
        try:
            self.page.svc.unit_save(self.unit["id"] if self.unit else None, form)
        except SessionExpired as err:
            self.destroy()
            self.page.shell.app.lock(str(err))
            return
        except ServiceError as err:
            self.err.configure(text=str(err))
            return
        toast(self.page.shell.app, "Unit diperbarui." if self.unit else "Unit ditambahkan.")
        self.destroy()
        self.done()


# ====================================================================== pelanggan
class CustomersPage(Page):
    title, subtitle = "Pelanggan", ""
    COLS = [(3, 200), (2, 130), (2, 150), (4, 200), (0, 70), (0, 90)]

    def __init__(self, shell):
        super().__init__(shell)
        self.rows, self.query = [], ""
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.search = SearchBox(bar, "Cari nama, HP, atau alamat", self._on_search, width=290)
        self.search.pack(side="left")
        self.count = label(bar, "", 12, C.muted)
        self.count.pack(side="left", padx=14)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=(2, 18))
        for i, (w, m) in enumerate(self.COLS):
            head.grid_columnconfigure(i, weight=w, minsize=m)
        for i, t in enumerate(["Nama", "No. HP", "NIK", "Alamat", "Sewa", ""]):
            caption(head, t).grid(row=0, column=i, sticky="w", padx=(18 if i == 0 else 8, 8), pady=(0, 6))
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.pack(fill="both", expand=True)
        self.scroll.grid_columnconfigure(0, weight=1)

    def primary_action(self):
        if self.svc.can("customer.write"):
            return ("Pelanggan baru", "plus", lambda: CustomerDialog(self, None, self.refresh))

    def focus_search(self):
        self.search.focus()

    def refresh(self):
        rows, ok = self.run(self.svc.customers)
        if ok:
            self.rows = rows
            self._render()

    def _on_search(self, text):
        self.query = text.strip().lower()
        self._render()

    def _render(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        shown = [r for r in self.rows if self.query in f"{r['name']} {r['phone']} {r['address']}".lower()]
        self.count.configure(text=f"{len(shown)} dari {len(self.rows)} pelanggan")
        if not shown:
            empty_state(self.scroll, "users", "Belum ada pelanggan" if not self.rows else "Tidak ada yang cocok",
                        "Tambahkan pelanggan sebelum membuat transaksi sewa." if not self.rows else "Coba kata kunci lain.").grid(row=0, column=0)
            return
        for i, r in enumerate(shown):
            row = ctk.CTkFrame(self.scroll, fg_color=C.panel, corner_radius=12, border_width=1, border_color=C.line)
            row.grid(row=i, column=0, sticky="ew", pady=3)
            for c, (w, m) in enumerate(self.COLS):
                row.grid_columnconfigure(c, weight=w, minsize=m)
            n = ctk.CTkFrame(row, fg_color="transparent")
            n.grid(row=0, column=0, sticky="w", padx=(14, 8), pady=10)
            avatar(n, r["name"], 32).pack(side="left")
            label(n, r["name"], 13, C.ink, "bold").pack(side="left", padx=10)
            label(row, r["phone"], 12, C.ink2, font=mono(12)).grid(row=0, column=1, sticky="w", padx=8)
            label(row, r["nik"], 12, C.muted, font=mono(12)).grid(row=0, column=2, sticky="w", padx=8)
            label(row, r["address"], 12, C.ink2, anchor="w", wraplength=260, justify="left").grid(row=0, column=3, sticky="w", padx=8)
            label(row, str(r["n_sewa"]), 12, C.ink2 if r["n_sewa"] else C.faint, font=mono(12)).grid(row=0, column=4, sticky="w", padx=8)
            tools = ctk.CTkFrame(row, fg_color="transparent")
            tools.grid(row=0, column=5, sticky="e", padx=(0, 10))
            if self.svc.can("customer.write"):
                button(tools, "", "quiet", "pencil", lambda c=r: CustomerDialog(self, c, self.refresh), height=30, width=30).pack(side="left")
            if self.svc.can("customer.delete"):
                button(tools, "", "quiet", "trash", lambda c=r: self._delete(c), height=30, width=30).pack(side="left")

    def _delete(self, c):
        confirm(self, "Hapus pelanggan?", f"{c['name']} dihapus dari daftar. Pelanggan yang punya riwayat sewa tidak dapat dihapus.",
                "Hapus pelanggan", lambda: self._do_delete(c), danger=True)

    def _do_delete(self, c):
        _, ok = self.run(self.svc.customer_delete, c["id"], ok="Pelanggan dihapus.")
        if ok:
            self.refresh()


class CustomerDialog(Modal):
    def __init__(self, page, customer, done):
        super().__init__(page, "Ubah pelanggan" if customer else "Pelanggan baru",
                         customer["name"] if customer else "NIK 16 digit, nomor HP aktif", width=440)
        self.page, self.customer, self.done = page, customer, done
        raw = page.svc.customer_raw(customer["id"]) if customer else None
        self.fields = {}
        spec = [("name", "Nama lengkap", "Sesuai KTP"), ("nik", "NIK", "16 digit"), ("phone", "No. HP", "08123456789"), ("address", "Alamat", "Jalan, kota")]
        for i, (key, text, ph) in enumerate(spec):
            f = Field(self.body, text)
            f.grid(row=i, column=0, sticky="ew", pady=(0, 8))
            e = f.put(entry(f, ph))
            if raw:
                e.insert(0, str(raw[key]))
            if key == "nik" and raw and not page.svc.can("customer.view_nik"):
                e.configure(state="disabled")
            self.fields[key] = e
        self.err = label(self.body, "", 12, C.coral, anchor="w", wraplength=390, justify="left")
        self.err.grid(row=10, column=0, sticky="w", pady=(4, 0))
        self.actions(button(self.foot, "Simpan", "primary", "check", self.save, height=36), button(self.foot, "Batal", "quiet", None, self.destroy, height=36))
        self.after(120, self.fields["name"].focus_set)

    def save(self):
        form = {k: e.get() for k, e in self.fields.items()}
        try:
            self.page.svc.customer_save(self.customer["id"] if self.customer else None, form)
        except SessionExpired as err:
            self.destroy()
            self.page.shell.app.lock(str(err))
            return
        except ServiceError as err:
            self.err.configure(text=str(err))
            return
        toast(self.page.shell.app, "Data pelanggan disimpan.")
        self.destroy()
        self.done()


# ====================================================================== transaksi sewa
class RentalsPage(Page):
    title, subtitle = "Transaksi sewa", "Denda keterlambatan = hari terlambat × tarif harian"
    COLS = [(0, 52), (3, 180), (2, 130), (2, 160), (2, 130), (0, 80), (0, 100), (0, 150)]

    def __init__(self, shell):
        super().__init__(shell)
        self.rows, self.query, self.key = [], "", "aktif"
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.search = SearchBox(bar, "Cari unit atau pelanggan", self._on_search, width=260)
        self.search.pack(side="left")
        self.chips = ChipBar(bar, [("aktif", "Berjalan"), ("terlambat", "Terlambat"), ("selesai", "Selesai"), ("batal", "Batal"), ("semua", "Semua")],
                             self._on_chip, initial="aktif")
        self.chips.pack(side="left", padx=16)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=(2, 18))
        for i, (w, m) in enumerate(self.COLS):
            head.grid_columnconfigure(i, weight=w, minsize=m)
        for i, t in enumerate(["#", "Unit", "Pelanggan", "Periode", "Biaya", "Denda", "Status", ""]):
            caption(head, t).grid(row=0, column=i, sticky="w", padx=(14 if i == 0 else 8, 8), pady=(0, 6))
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.pack(fill="both", expand=True)
        self.scroll.grid_columnconfigure(0, weight=1)

    def primary_action(self):
        if self.svc.can("rental.create"):
            return ("Sewa baru", "plus", lambda: RentalDialog(self, None, self.refresh))

    def focus_search(self):
        self.search.focus()

    def show_filter(self, key):
        self.key = key
        self.chips.value = key
        self.chips._paint()

    def refresh(self):
        rows, ok = self.run(self.svc.rentals)
        if not ok:
            return
        today = self.svc.today()
        for r in rows:
            r["_late"] = r["status"] == "aktif" and d(r["due_date"]) < today
        self.rows = rows
        self.chips.set_counts({
            "aktif": sum(r["status"] == "aktif" for r in rows), "terlambat": sum(r["_late"] for r in rows),
            "selesai": sum(r["status"] == "selesai" for r in rows), "batal": sum(r["status"] == "batal" for r in rows),
            "semua": len(rows)})
        self._render()

    def _on_search(self, text):
        self.query = text.strip().lower()
        self._render()

    def _on_chip(self, key):
        self.key = key
        self._render()

    def _match(self, r):
        if self.key == "terlambat" and not r["_late"]:
            return False
        if self.key in ("aktif", "selesai", "batal") and r["status"] != self.key:
            return False
        return self.query in f"{r['model']} {r['code']} {r['customer']}".lower()

    def _render(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        shown = [r for r in self.rows if self._match(r)]
        if not shown:
            empty_state(self.scroll, "receipt", "Tidak ada transaksi", "Belum ada transaksi di kategori ini.").grid(row=0, column=0)
            return
        today = self.svc.today()
        for i, r in enumerate(shown):
            row = ctk.CTkFrame(self.scroll, fg_color=C.panel, corner_radius=12, border_width=1,
                               border_color="#4a2431" if r["_late"] else C.line)
            row.grid(row=i, column=0, sticky="ew", pady=3)
            for c, (w, m) in enumerate(self.COLS):
                row.grid_columnconfigure(c, weight=w, minsize=m)
            label(row, f"{r['id']}", 12, C.muted, font=mono(12)).grid(row=0, column=0, sticky="w", padx=(14, 8))
            u = ctk.CTkFrame(row, fg_color="transparent")
            u.grid(row=0, column=1, sticky="w", padx=8, pady=10)
            label(u, r["model"], 13, C.ink, "bold", anchor="w").pack(anchor="w")
            label(u, r["code"], 11, C.muted, font=mono(11), anchor="w").pack(anchor="w")
            label(row, r["customer"], 13, C.ink2, anchor="w").grid(row=0, column=2, sticky="w", padx=8)
            days = (d(r["due_date"]) - d(r["start_date"])).days
            p = ctk.CTkFrame(row, fg_color="transparent")
            p.grid(row=0, column=3, sticky="w", padx=8)
            label(p, f"{short(r['start_date'])} → {short(r['due_date'])}", 12, C.ink2, anchor="w").pack(anchor="w")
            label(p, f"{days} hari" + (f" · oleh {r['officer']}" if r.get("officer") else ""), 11, C.muted, anchor="w").pack(anchor="w")
            label(row, rupiah(r["total"]), 12, C.ink, font=mono(12, "bold")).grid(row=0, column=4, sticky="w", padx=8)
            label(row, rupiah(r["late_fee"]) if r["late_fee"] else "—", 12, C.coral if r["late_fee"] else C.faint, font=mono(12)).grid(row=0, column=5, sticky="w", padx=8)
            pill(row, "terlambat" if r["_late"] else r["status"]).grid(row=0, column=6, sticky="w", padx=8)
            rental_actions(row, self, r, today, self.refresh).grid(row=0, column=7, sticky="e", padx=(8, 12))


class RentalDialog(Modal):
    """Sewa baru. Total dan jatuh tempo dihitung langsung saat tarif/lama sewa berubah."""

    def __init__(self, page, unit_id, done):
        super().__init__(page, "Sewa baru", "Harga diambil dari tarif unit saat transaksi dibuat", width=460)
        self.page, self.done = page, done
        units, ok1 = page.run(lambda: [u for u in page.svc.units() if u["status"] == "tersedia"])
        customers, ok2 = page.run(page.svc.customers)
        self.units, self.customers = units or [], customers or []
        self.unit_label = {f"{u['code']}  ·  {u['model']} {u['storage']}  ·  {rupiah(u['daily_price'])}/hari": u for u in self.units}
        self.cust_label = {f"{c['name']}  ·  {c['phone']}": c for c in self.customers}

        f1 = Field(self.body, "Unit")
        f1.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.unit_box = f1.put(combo(f1, list(self.unit_label), command=lambda _v: self.update_summary()))
        f2 = Field(self.body, "Pelanggan")
        f2.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.cust_box = f2.put(combo(f2, list(self.cust_label)))
        for box, options in ((self.unit_box, self.unit_label), (self.cust_box, self.cust_label)):
            box.set(next(iter(options), ""))
        if unit_id is not None:
            for text, u in self.unit_label.items():
                if u["id"] == unit_id:
                    self.unit_box.set(text)
        f3 = Field(self.body, "Lama sewa", "maksimal 30 hari")
        f3.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        row = ctk.CTkFrame(f3, fg_color="transparent")
        f3.put(row)
        self.days = ctk.IntVar(value=1)
        button(row, "", "ghost", "minus", lambda: self.step(-1), height=38, width=38).pack(side="left")
        self.days_entry = entry(row, "", width=64, height=38)
        self.days_entry.configure(justify="center", font=font(15, "bold"))
        self.days_entry.insert(0, "1")
        self.days_entry.pack(side="left", padx=6)
        self.days_entry.bind("<KeyRelease>", lambda _e: self.update_summary())
        button(row, "", "ghost", "plus", lambda: self.step(1), height=38, width=38).pack(side="left")
        for n in (1, 3, 7, 14):
            button(row, f"{n} hr", "quiet", None, lambda n=n: self.set_days(n), height=30, width=46, size=12).pack(side="left", padx=(8 if n == 1 else 2, 0))

        box = ctk.CTkFrame(self.body, fg_color=C.panel2, corner_radius=12)
        box.grid(row=3, column=0, sticky="ew")
        box.grid_columnconfigure(1, weight=1)
        self.sum_start = self._line(box, 0, "Mulai")
        self.sum_due = self._line(box, 1, "Jatuh tempo")
        divider(box).grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=4)
        label(box, "Total", 13, C.ink2, "bold").grid(row=3, column=0, sticky="w", padx=16, pady=(4, 14))
        self.sum_total = label(box, "—", 20, C.pink, "bold", font=mono(20, "bold"))
        self.sum_total.grid(row=3, column=1, sticky="e", padx=16, pady=(4, 14))
        self.err = label(self.body, "", 12, C.coral, anchor="w", wraplength=410, justify="left")
        self.err.grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.create_btn = button(self.foot, "Buat transaksi", "primary", "check", self.save, height=36)
        self.actions(self.create_btn, button(self.foot, "Batal", "quiet", None, self.destroy, height=36))
        if not self.units or not self.customers:
            self.err.configure(text="Belum ada unit tersedia." if not self.units else "Tambahkan pelanggan terlebih dahulu.")
            self.create_btn.configure(state="disabled")
        self.update_summary()

    def _line(self, box, r, text):
        label(box, text, 12, C.muted).grid(row=r, column=0, sticky="w", padx=16, pady=(12 if r == 0 else 3, 0))
        v = label(box, "—", 13, C.ink, "bold")
        v.grid(row=r, column=1, sticky="e", padx=16, pady=(12 if r == 0 else 3, 0))
        return v

    def _days(self):
        try:
            return max(1, min(int(self.days_entry.get()), 30))
        except ValueError:
            return None

    def set_days(self, n):
        self.days_entry.delete(0, "end")
        self.days_entry.insert(0, str(max(1, min(n, 30))))
        self.update_summary()

    def step(self, delta):
        self.set_days((self._days() or 1) + delta)

    def update_summary(self):
        n = self._days()
        unit = self.unit_label.get(self.unit_box.get())
        if n is None or unit is None:
            self.sum_total.configure(text="—")
            return
        start = self.page.svc.today()
        self.sum_start.configure(text=long_date(start))
        self.sum_due.configure(text=long_date(start + timedelta(days=n)))
        self.sum_total.configure(text=rupiah(unit["daily_price"] * n))

    def save(self):
        unit, cust = self.unit_label.get(self.unit_box.get()), self.cust_label.get(self.cust_box.get())
        if unit is None or cust is None:
            self.err.configure(text="Pilih unit dan pelanggan.")
            return
        try:
            self.page.svc.rental_create(unit["id"], cust["id"], self.days_entry.get())
        except SessionExpired as err:
            self.destroy()
            self.page.shell.app.lock(str(err))
            return
        except ServiceError as err:
            self.err.configure(text=str(err))
            return
        toast(self.page.shell.app, f"Transaksi dibuat: {unit['model']} untuk {cust['name']}.")
        self.destroy()
        self.done()
        self.page.shell.refresh_current()


# ====================================================================== log
class LogsPage(Page):
    title, subtitle = "Log aktivitas", "200 catatan audit terakhir, termasuk percobaan login"
    COLS = [(0, 150), (0, 100), (0, 190), (1, 300)]

    def __init__(self, shell):
        super().__init__(shell)
        self.rows, self.key, self.query = [], "semua", ""
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.search = SearchBox(bar, "Cari pengguna atau aksi", self._on_search, width=260)
        self.search.pack(side="left")
        self.chips = ChipBar(bar, [("semua", "Semua"), ("warn", "Peringatan")], self._on_chip)
        self.chips.pack(side="left", padx=16)
        self.scroll = ctk.CTkScrollableFrame(self, fg_color=C.panel, corner_radius=14, border_width=1, border_color=C.line)
        self.scroll.pack(fill="both", expand=True)
        self.scroll.grid_columnconfigure(3, weight=1)

    def focus_search(self):
        self.search.focus()

    @staticmethod
    def _warn(r):
        return any(w in r["action"] for w in ("GAGAL", "TOLAK", "KUNCI"))

    def refresh(self):
        rows, ok = self.run(self.svc.logs)
        if ok:
            self.rows = rows
            self.chips.set_counts({"semua": len(rows), "warn": sum(map(self._warn, rows))})
            self._render()

    def _on_search(self, text):
        self.query = text.strip().lower()
        self._render()

    def _on_chip(self, key):
        self.key = key
        self._render()

    def _render(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        shown = [r for r in self.rows if (self.key == "semua" or self._warn(r))
                 and self.query in f"{r['username']} {r['action']} {r['detail']}".lower()]
        if not shown:
            empty_state(self.scroll, "list", "Tidak ada catatan", "Coba ubah penyaring.").grid(row=0, column=0, columnspan=4)
            return
        for i, r in enumerate(shown):
            warn = self._warn(r)
            base = {"padx": (16, 8), "pady": 6}
            label(self.scroll, r["at"], 11, C.muted, font=mono(11)).grid(row=i, column=0, sticky="w", **base)
            label(self.scroll, r["username"], 12, C.ink, "bold").grid(row=i, column=1, sticky="w", padx=8, pady=6)
            tone = "terlambat" if warn else "selesai"
            ctk.CTkLabel(self.scroll, text=f"  {r['action']}  ", font=font(10, "bold"),
                         text_color=C.on_pink if warn else C.violet, fg_color=C.pink if warn else C.violet_bg,
                         corner_radius=99, height=20).grid(row=i, column=2, sticky="w", padx=8, pady=6)
            label(self.scroll, r["detail"] or "—", 12, C.ink2, anchor="w", wraplength=420, justify="left").grid(row=i, column=3, sticky="w", padx=8, pady=6)
            if tone and False:
                pass


# ====================================================================== akun
class AccountDialog(Modal):
    def __init__(self, shell):
        user = shell.svc.user
        super().__init__(shell, "Akun", f"Masuk sebagai {user['username']} · {user['role'].upper()}", width=400)
        self.shell = shell
        self.fields = {}
        for i, (key, text, ph) in enumerate([("old", "Password lama", ""), ("new", "Password baru", "min. 10 karakter")]):
            f = Field(self.body, text)
            f.grid(row=i, column=0, sticky="ew", pady=(0, 8))
            e = f.put(entry(f, ph, show="•"))
            self.fields[key] = e
        label(self.body, "Wajib memuat huruf kecil, huruf besar, angka, dan simbol. Setelah diganti Anda perlu masuk lagi.",
              11, C.muted, anchor="w", wraplength=350, justify="left").grid(row=2, column=0, sticky="w")
        self.err = label(self.body, "", 12, C.coral, anchor="w", wraplength=350, justify="left")
        self.err.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.actions(button(self.foot, "Ganti password", "primary", "key", self.save, height=36),
                     button(self.foot, "Tutup", "quiet", None, self.destroy, height=36))
        self.after(120, self.fields["old"].focus_set)

    def save(self):
        try:
            self.shell.svc.change_password(self.fields["old"].get(), self.fields["new"].get())
        except SessionExpired as err:
            self.destroy()
            self.shell.app.lock(str(err))
            return
        except ServiceError as err:
            self.err.configure(text=str(err))
            return
        self.destroy()
        self.shell.app.lock("Password diganti. Silakan masuk dengan password baru.", tone="ok")
