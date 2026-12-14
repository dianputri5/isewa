"""Jendela utama: layar login, rel navigasi, header, dan kunci otomatis saat tidak aktif."""
import logging
import time

import customtkinter as ctk

from . import theme
from .pages import (AccountDialog, CustomersPage, DashboardPage, LogsPage, RentalsPage, UnitsPage, long_date)
from .service import Service, ServiceError
from .theme import C, font, icon, picture
from .widgets import button, label, set_window_icon, toast

IDLE_LOCK_SECONDS = 30 * 60  # sama dengan masa sesi versi web (30 menit)


class IconEntry(ctk.CTkFrame):
    """Kolom isian berbentuk pil dengan ikon di kiri; opsional tombol lihat/sembunyikan password."""

    def __init__(self, master, icon_name, placeholder, secret=False):
        super().__init__(master, fg_color=C.panel2, corner_radius=24, height=48, border_width=1, border_color=C.line)
        self.pack_propagate(False)
        ctk.CTkLabel(self, text="", image=icon(icon_name, C.pink, 18), width=18).pack(side="left", padx=(16, 6))
        self.secret = secret
        self.entry = ctk.CTkEntry(self, placeholder_text=placeholder, show="•" if secret else "", border_width=0,
                                  fg_color="transparent", text_color=C.ink, placeholder_text_color=C.faint,
                                  font=font(14), height=40)
        self.entry.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=2)
        if secret:
            self.eye = ctk.CTkButton(self, text="", image=icon("eye", C.muted, 18), width=34, height=34, corner_radius=17,
                                     fg_color="transparent", hover_color=C.raised, cursor="hand2", command=self.toggle)
            self.eye.pack(side="right", padx=(0, 8))
        self.entry.bind("<FocusIn>", lambda _e: self.configure(border_color=C.pink_d), add="+")
        self.entry.bind("<FocusOut>", lambda _e: self.configure(border_color=C.line), add="+")

    def toggle(self):
        self.secret = not self.secret
        self.entry.configure(show="•" if self.secret else "")
        self.eye.configure(image=icon("eye" if self.secret else "eye-off", C.muted, 18))


class LoginView(ctk.CTkFrame):
    def __init__(self, app, message=None, tone="error"):
        super().__init__(app, fg_color=C.bg, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=6)
        self.grid_columnconfigure(1, weight=5)
        self.grid_rowconfigure(0, weight=1)
        art = ctk.CTkFrame(self, fg_color="transparent")
        art.grid(row=0, column=0, sticky="nsew")
        ctk.CTkLabel(art, text="", image=picture("phone-art.png", 520)).place(relx=.5, rely=.5, anchor="center")

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        self.card = ctk.CTkFrame(right, fg_color=C.panel, corner_radius=26, border_width=1, border_color=C.line, width=400)
        self.card.place(relx=.5, rely=.5, anchor="center")
        self._x = 0
        brand = ctk.CTkFrame(self.card, fg_color="transparent")
        brand.pack(pady=(34, 4), padx=36)
        ctk.CTkLabel(brand, text="", image=icon("logo", C.pink, 40)).pack(side="left", padx=(0, 10))
        label(brand, "iSewa", 42, C.pink_h, kind="display").pack(side="left")
        label(self.card, "Sistem Sewa iPhone", 16, C.ink, "bold").pack()
        label(self.card, "Masuk untuk melanjutkan", 12, C.muted).pack(pady=(2, 20))

        self.user = IconEntry(self.card, "user", "Username")
        self.user.pack(fill="x", padx=36, pady=(0, 10))
        self.password = IconEntry(self.card, "lock", "Password", secret=True)
        self.password.pack(fill="x", padx=36)
        self.msg = ctk.CTkLabel(self.card, text="", font=font(12, "bold"), text_color=C.coral, wraplength=320, justify="left",
                                compound="left", anchor="w")
        self.msg.pack(fill="x", padx=38, pady=(10, 0))
        self.go = ctk.CTkButton(self.card, text="Masuk", image=icon("arrow", C.on_pink, 18), compound="left", height=48,
                                corner_radius=24, fg_color=C.pink, hover_color=C.pink_h, text_color=C.on_pink,
                                font=font(15, "bold"), cursor="hand2", command=self.submit)
        self.go.pack(fill="x", padx=36, pady=(14, 0))
        label(self.card, "Akun dikunci 15 menit setelah 5 kali gagal.\nSemua percobaan login dicatat.", 11, C.muted,
              justify="center").pack(pady=(16, 28))
        for w in (self.user.entry, self.password.entry):
            w.bind("<Return>", lambda _e: self.submit())
        if message:
            self.say(message, tone)
        self.after(150, self.user.entry.focus_set)

    def say(self, text, tone="error"):
        colour, ico = (C.coral, "alert-circle") if tone == "error" else (C.green, "check")
        self.msg.configure(text="  " + text, text_color=colour, image=icon(ico, colour, 16))

    def submit(self):
        username, password = self.user.entry.get(), self.password.entry.get()
        if not username.strip() or not password:
            self.say("Isi username dan password.")
            return self.shake()
        self.go.configure(text="Memeriksa…", state="disabled")
        self.update_idletasks()
        try:
            self.app.svc.login(username, password)
        except ServiceError as err:
            self.go.configure(text="Masuk", state="normal")
            self.password.entry.delete(0, "end")
            self.say(str(err))
            return self.shake()
        self.app.show_shell()

    def shake(self, step=0):
        offsets = [-12, 11, -8, 6, -3, 0]
        if step < len(offsets):
            self.card.place_configure(x=offsets[step])
            self.after(34, lambda: self.shake(step + 1))


class NavItem(ctk.CTkFrame):
    def __init__(self, master, key, text, icon_name, command):
        super().__init__(master, fg_color="transparent", corner_radius=14, width=72, height=62)
        self.key, self.icon_name, self.command, self.active = key, icon_name, command, False
        self.pack_propagate(False)
        self.ico = ctk.CTkLabel(self, text="", image=icon(icon_name, C.muted, 22))
        self.ico.pack(pady=(10, 2))
        self.txt = label(self, text, 10, C.muted, "bold")
        self.txt.pack()
        self.notch = ctk.CTkFrame(master, fg_color=C.pink, width=3, height=26, corner_radius=2)
        self.bind("<Configure>", lambda _e: self._place_notch(), add="+")
        for w in (self, self.ico, self.txt):
            w.bind("<Button-1>", lambda _e: self.command())
            w.bind("<Enter>", lambda _e: self._hover(True))
            w.bind("<Leave>", lambda _e: self._hover(False))
            w.configure(cursor="hand2")

    def _hover(self, on):
        if not self.active:
            self.configure(fg_color=C.panel if on else "transparent")

    def _place_notch(self):
        if self.active:
            self.notch.place(in_=self.master, x=0, y=self.winfo_y() + 18)
            self.notch.lift()

    def set_active(self, on):
        self.active = on
        self.configure(fg_color=C.panel2 if on else "transparent")
        colour = C.pink if on else C.muted
        self.ico.configure(image=icon(self.icon_name, colour, 22))
        self.txt.configure(text_color=C.ink if on else C.muted)
        if on:
            self.after(40, self._place_notch)
        else:
            self.notch.place_forget()


class Shell(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app, fg_color=C.bg, corner_radius=0)
        self.app, self.svc = app, app.svc
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.current = None
        self.pages, self.nav = {}, {}

        rail = ctk.CTkFrame(self, fg_color=C.rail, corner_radius=0, width=92)
        rail.grid(row=0, column=0, sticky="ns")
        rail.grid_propagate(False)
        ctk.CTkLabel(rail, text="", image=icon("logo", C.pink, 30)).pack(pady=(22, 20))
        items = [("dashboard", "Ringkasan", "home", DashboardPage, None),
                 ("units", "Unit", "phone", UnitsPage, "unit.read"),
                 ("customers", "Pelanggan", "users", CustomersPage, "customer.read"),
                 ("rentals", "Sewa", "receipt", RentalsPage, "rental.read"),
                 ("logs", "Log", "activity", LogsPage, "log.read")]
        for key, text, ico, cls, perm in items:
            if perm and not self.svc.can(perm):
                continue
            item = NavItem(rail, key, text, ico, lambda k=key: self.go(k))
            item.pack(pady=3, padx=10)
            self.nav[key] = item
            self.pages[key] = cls
        bottom = ctk.CTkFrame(rail, fg_color="transparent")
        bottom.pack(side="bottom", pady=16)
        button(bottom, "", "quiet", "logout", self.app.sign_out, height=38, width=38).pack(pady=(0, 6))
        acct = ctk.CTkButton(bottom, text=self.svc.user["username"][:1].upper(), width=40, height=40, corner_radius=20,
                             fg_color=C.pink_bg, hover_color=C.raised, text_color=C.pink, font=font(15, "bold"),
                             border_width=1, border_color=C.pink_d, cursor="hand2", command=lambda: AccountDialog(self))
        acct.pack()

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=(26, 26), pady=(0, 18))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(main, fg_color="transparent", height=84)
        head.grid(row=0, column=0, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        titles = ctk.CTkFrame(head, fg_color="transparent")
        titles.grid(row=0, column=0, sticky="w", pady=(22, 14))
        self.h_title = label(titles, "", 26, C.ink, kind="display", anchor="w")
        self.h_title.pack(anchor="w")
        self.h_sub = label(titles, "", 12, C.muted, anchor="w")
        self.h_sub.pack(anchor="w")
        right = ctk.CTkFrame(head, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e", pady=(22, 0))
        self.clock = label(right, "", 12, C.muted)
        self.clock.pack(side="left", padx=(0, 16))
        self.action = ctk.CTkButton(right, text="", height=38, corner_radius=11, font=font(13, "bold"), compound="left",
                                    fg_color=C.pink, hover_color=C.pink_h, text_color=C.on_pink, cursor="hand2")
        self.content = ctk.CTkFrame(main, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._tick()
        self.go("dashboard")

    def _tick(self):
        now = self.svc.app and __import__("db").now()
        self.clock.configure(text=f"{long_date(now.date())}  ·  {now:%H:%M} WIB")
        self.after(20_000, self._tick)

    def go(self, key, filter_key=None):
        if key not in self.pages:
            return
        if self.current is not None:
            self.current.grid_forget()
        if isinstance(self.pages[key], type):
            self.pages[key] = self.pages[key](self)
        page = self.pages[key]
        self.current, self.current_key = page, key
        for k, item in self.nav.items():
            item.set_active(k == key)
        if filter_key and hasattr(page, "show_filter"):
            page.show_filter(filter_key)
        page.grid(row=0, column=0, sticky="nsew")
        page.refresh()
        self.h_title.configure(text=page.title)
        self.h_sub.configure(text=page.subtitle)
        act = page.primary_action()
        if act:
            text, ico, cmd = act
            self.action.configure(text=text, image=icon(ico, C.on_pink, 17), command=cmd)
            self.action.pack(side="left")
        else:
            self.action.pack_forget()

    def refresh_current(self):
        if self.current is not None:
            self.current.refresh()
            self.h_sub.configure(text=self.current.subtitle)

    def focus_search(self):
        if hasattr(self.current, "focus_search"):
            self.current.focus_search()


class App(ctk.CTk):
    def __init__(self, svc):
        super().__init__(fg_color=C.bg)
        theme.init_fonts()
        self.svc = svc
        self.title("iSewa · Sistem Sewa iPhone")
        self.geometry("1320x820")
        self.minsize(1120, 700)
        set_window_icon(self)
        self.view = None
        self.last_activity = time.monotonic()
        for ev in ("<Key>", "<Button>", "<Motion>"):
            self.bind_all(ev, self._touch, add="+")
        self.bind_all("<Control-l>", lambda _e: self.sign_out())
        self.bind_all("<Control-f>", lambda _e: self.view_is_shell() and self.view.focus_search())
        self.bind_all("<F5>", lambda _e: self.view_is_shell() and self.view.refresh_current())
        for n, key in enumerate(("dashboard", "units", "customers", "rentals", "logs"), start=1):
            self.bind_all(f"<Control-Key-{n}>", lambda _e, k=key: self.view_is_shell() and self.view.go(k))
        self.bind_all("<Control-n>", lambda _e: self.view_is_shell() and self._new_shortcut())
        self.after(30_000, self._idle_check)
        self.show_login()

    def view_is_shell(self):
        return isinstance(self.view, Shell)

    def _new_shortcut(self):
        act = self.view.current.primary_action() if self.view.current else None
        if act:
            act[2]()

    def _touch(self, _e=None):
        self.last_activity = time.monotonic()

    def _swap(self, view):
        if self.view is not None:
            self.view.destroy()
        self.view = view
        view.pack(fill="both", expand=True)

    def show_login(self, message=None, tone="error"):
        self._swap(LoginView(self, message, tone))

    def show_shell(self):
        self.last_activity = time.monotonic()
        self._swap(Shell(self))

    def sign_out(self):
        self.svc.logout()
        self.show_login()

    def lock(self, message, tone="error"):
        """Kembali ke layar login (sesi habis, password diganti, atau tidak aktif)."""
        self.svc.user = None
        self.show_login(message, tone)

    def _idle_check(self):
        if self.view_is_shell() and time.monotonic() - self.last_activity > IDLE_LOCK_SECONDS:
            self.svc.logout()
            self.show_login("Layar dikunci karena tidak ada aktivitas selama 30 menit.")
        self.after(30_000, self._idle_check)


def _fatal(message):
    ctk.set_appearance_mode("dark")
    win = ctk.CTk(fg_color=C.bg)
    win.title("iSewa tidak dapat dibuka")
    win.geometry("520x240")
    ctk.CTkLabel(win, text="iSewa belum bisa dijalankan", font=ctk.CTkFont(size=18, weight="bold"), text_color=C.pink_h).pack(pady=(30, 8))
    ctk.CTkLabel(win, text=message, wraplength=440, justify="left", text_color=C.ink2).pack(padx=30)
    ctk.CTkButton(win, text="Tutup", command=win.destroy, fg_color=C.pink, hover_color=C.pink_h, text_color=C.on_pink).pack(pady=24)
    win.mainloop()


def main():
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    logging.getLogger("app").setLevel(logging.WARNING)  # log audit tetap masuk database
    try:
        svc = Service()
    except Exception as err:  # noqa: BLE001 - tampilkan pesan apa pun ke pengguna
        _fatal(str(err))
        return
    svc.app.logger.setLevel(logging.WARNING)
    App(svc).mainloop()
