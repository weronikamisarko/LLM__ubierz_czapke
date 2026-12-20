"""Własne kontrolki interfejsu. Zaokrąglone tła i ikony z folderu img/ przygotowuje Pillow;
kontrolki nie znają logiki aplikacji - tylko wygląd i zachowanie."""
from __future__ import annotations

import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import font as tkfont

from PIL import Image, ImageChops, ImageDraw, ImageTk

import theme as t

IMG_DIR = Path(__file__).with_name("img")
_SS = 3   # rysowanie w 3x większej skali i zmniejszenie = wygładzone krawędzie


# ---------- obrazki ----------

def _remove_light_background(img: Image.Image) -> Image.Image:
    """Obrazek bez przezroczystości: jasne (białe) tło staje się przezroczyste, z łagodną krawędzią."""
    r, g, b, _ = img.split()
    darkest = ImageChops.darker(r, ImageChops.darker(g, b))
    img.putalpha(darkest.point(lambda v: 0 if v >= 245 else 255 if v <= 200 else (245 - v) * 255 // 45))
    return img


@lru_cache(maxsize=None)
def icon(name: str, size: int, rotate: int = 0) -> ImageTk.PhotoImage | None:
    """Ikona img/<name>.png: przycięta do zawartości, wyśrodkowana w kwadracie size x size.
    Zwraca None, gdy pliku brak (wtedy w tym miejscu po prostu nie ma ikony)."""
    try:
        img = Image.open(IMG_DIR / f"{name}.png").convert("RGBA")
    except (OSError, ValueError):
        return None
    if img.getchannel("A").getextrema()[0] == 255:
        img = _remove_light_background(img)
    bbox = img.getchannel("A").getbbox()
    if bbox:
        img = img.crop(bbox)
    if rotate:
        img = img.rotate(rotate, expand=True)
    side = max(img.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return ImageTk.PhotoImage(square.resize((size, size), Image.LANCZOS))


@lru_cache(maxsize=None)
def app_icon(size: int, bg: str | None = None) -> ImageTk.PhotoImage | None:
    """img/ikona.jpeg z zaokrąglonymi rogami. bg=None: przezroczyste rogi (ikona okna)."""
    try:
        img = Image.open(IMG_DIR / "ikona.jpeg").convert("RGB")
    except (OSError, ValueError):
        return None
    s = size * _SS
    img = img.resize((s, s), Image.LANCZOS)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill=255)
    out = Image.new("RGBA", (s, s), (0, 0, 0, 0)) if bg is None else Image.new("RGB", (s, s), bg)
    out.paste(img, (0, 0), mask)
    return ImageTk.PhotoImage(out.resize((size, size), Image.LANCZOS))


@lru_cache(maxsize=512)
def _rounded_photo(w: int, h: int, r: int, fill: str, outline: str, outer: str) -> ImageTk.PhotoImage:
    """Zaokrąglony prostokąt (opcjonalnie z 1 px obramowaniem) na tle 'outer'."""
    s = _SS
    img = Image.new("RGB", (w * s, h * s), outer)
    draw = ImageDraw.Draw(img)
    box = (0, 0, w * s - 1, h * s - 1)
    if outline:
        draw.rounded_rectangle(box, radius=r * s, fill=outline)
        box = (s, s, w * s - 1 - s, h * s - 1 - s)
        r = max(r - 1, 0)
    draw.rounded_rectangle(box, radius=r * s, fill=fill)
    return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))


def icon_label(master, name: str, size: int) -> tk.Label:
    """Label z ikoną img/<name>.png (pusty, gdy pliku brak)."""
    return tk.Label(master, image=icon(name, size) or "", bg=master.cget("bg"), bd=0)


# ---------- drobne elementy ----------

def separator(master) -> tk.Frame:
    """Pozioma linia oddzielająca."""
    return tk.Frame(master, bg=t.BORDER, height=1)


def bind_wheel(widgets, callback):
    """Kółko myszy na Windows/macOS (<MouseWheel>) i Linuksie (Button-4/5). callback(kierunek: +1/-1)."""
    for w in widgets:
        w.bind("<MouseWheel>", lambda e: callback(1 if e.delta > 0 else -1))
        w.bind("<Button-4>", lambda _e: callback(1))
        w.bind("<Button-5>", lambda _e: callback(-1))


# ---------- zaokrąglone kontrolki ----------

class _Rounded(tk.Canvas):
    """Canvas z zaokrąglonym tłem przerysowywanym przy każdej zmianie rozmiaru."""

    def __init__(self, master, fill, outline=None, radius=t.RADIUS, **kw):
        self.outer = master.cget("bg")
        kw.setdefault("width", 1)
        kw.setdefault("height", 1)
        super().__init__(master, bg=self.outer, highlightthickness=0, bd=0, **kw)
        self.fill, self.outline, self.radius = fill, outline, radius
        self._bg_item = self.create_image(0, 0, anchor="nw")
        self._photo = None
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, _e=None):
        self._paint()

    def set_colors(self, fill: str | None = None, outline: str | None = None):
        self.fill = fill or self.fill
        self.outline = outline or self.outline
        self._paint()

    def _paint(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        r = min(self.radius, w // 2, h // 2)
        self._photo = _rounded_photo(w, h, r, self.fill, self.outline or "", self.outer)
        self.itemconfig(self._bg_item, image=self._photo)
        self.tag_lower(self._bg_item)


class RoundedBox(_Rounded):
    """Zaokrąglony kontener. Kontrolki wkłada się do .inner.
    fit=True: wysokość dopasowuje się do zawartości; fit=False: zawartość wypełnia przydzielone miejsce."""

    def __init__(self, master, fill=t.CARD, outline=None, radius=t.RADIUS, pad=12, fit=True, **kw):
        super().__init__(master, fill, outline, radius, **kw)
        self.pad, self.fit = pad, fit
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, window=self.inner, anchor="nw")
        if fit:
            # Tk nie pokazuje okna w canvasie, które się w nim nie mieści, więc rozmiar
            # ustawiamy od razu i przy każdym pokazaniu, a potem przy zmianach zawartości
            self.inner.bind("<Configure>", self._fit_to_content)
            self.bind("<Map>", self._fit_to_content, add="+")
            self.after_idle(self._fit_to_content)

    def _on_resize(self, _e=None):
        super()._on_resize()
        self.itemconfig(self._win, width=max(1, self.winfo_width() - 2 * self.pad))
        if not self.fit:
            self.itemconfig(self._win, height=max(1, self.winfo_height() - 2 * self.pad))

    def _fit_to_content(self, _e=None):
        w = self.inner.winfo_reqwidth() + 2 * self.pad
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if (int(self.cget("width")), int(self.cget("height"))) != (w, h):
            self.config(width=w, height=h)


class RoundedButton(_Rounded):
    """Zaokrąglony przycisk. repeat=True: przytrzymanie powtarza akcję (przyciski +/-).
    anchor="w": tekst wyrównany do lewej (opcje listy)."""

    KINDS = {   # kolor tła, kolor tekstu, tło po najechaniu
        "primary": (t.ACCENT, t.ON_DARK, t.ACCENT_HOVER),
        "soft": (t.SUBTLE, t.ACCENT, t.SUBTLE_HOVER),
        "segment": (t.SUBTLE, t.TEXT, t.SUBTLE_HOVER),
        "selected": (t.ACCENT, t.ON_DARK, t.ACCENT),
    }

    def __init__(self, master, text, command, kind="primary", font=None, padx=16, pady=9,
                 repeat=False, radius=None, anchor="center"):
        self.font = font or t.FONT["button"]
        metrics = tkfont.Font(root=master, font=self.font)
        height = metrics.metrics("linespace") + 2 * pady
        width = metrics.measure(text) + 2 * padx
        self.base, self.fg, self.hover = self.KINDS[kind]
        super().__init__(master, self.base, None, t.RADIUS - 4 if radius is None else radius,
                         width=width, height=height, cursor="hand2")
        self.padx, self.anchor = padx, anchor
        self._text = self.create_text(0, 0, text=text, fill=self.fg, font=self.font, anchor=anchor)
        self.command, self.repeat = command, repeat
        self.enabled = True
        self._inside = False
        self._job = None
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _on_resize(self, _e=None):
        super()._on_resize()
        x = self.padx if self.anchor == "w" else self.winfo_width() / 2
        self.coords(self._text, x, self.winfo_height() / 2)

    def set_kind(self, kind: str):
        self.base, self.fg, self.hover = self.KINDS[kind]
        self.itemconfig(self._text, fill=self.fg)
        self.set_colors(fill=self.hover if self._inside else self.base)

    def set_enabled(self, enabled: bool, text: str | None = None):
        self.enabled = enabled
        if text is not None:
            self.itemconfig(self._text, text=text)
        self.itemconfig(self._text, fill=self.fg if enabled else t.DISABLED_FG)
        self.config(cursor="hand2" if enabled else "arrow")
        self.set_colors(fill=(self.hover if self._inside else self.base) if enabled else t.DISABLED_BG)

    def _enter(self, _e):
        self._inside = True
        if self.enabled:
            self.set_colors(fill=self.hover)

    def _leave(self, _e):
        self._inside = False
        if self.enabled:
            self.set_colors(fill=self.base)

    def _press(self, _e):
        if self.enabled and self.repeat:
            self.command()
            self._job = self.after(400, self._repeat_step)

    def _repeat_step(self):
        self.command()
        self._job = self.after(70, self._repeat_step)

    def _release(self, e):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        inside = 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()
        if self.enabled and not self.repeat and inside:
            self.command()


class IconBadge(_Rounded):
    """Jasnozielony zaokrąglony kwadrat z ikoną."""

    def __init__(self, master, name: str, size=34, icon_size=20):
        super().__init__(master, t.ACCENT_SOFT, None, 10, width=size, height=size)
        image = icon(name, icon_size)
        if image:
            self.create_image(size / 2, size / 2, image=image)


# ---------- pola formularza ----------

class TextField(tk.Frame):
    """Pole tekstowe z podpowiedzią (placeholder) i komunikatem błędu pod spodem."""

    def __init__(self, master, placeholder="", value=""):
        super().__init__(master, bg=master.cget("bg"))
        self.placeholder = placeholder
        self._placeholder_on = False
        self._focused = False
        self._error = False

        self.box = RoundedBox(self, fill=t.SUBTLE, outline=t.SUBTLE, pad=8, radius=t.RADIUS - 4, cursor="xterm")
        self.box.pack(fill="x")
        self.entry = tk.Entry(self.box.inner, relief="flat", bd=0, bg=t.SUBTLE, fg=t.TEXT,
                              insertbackground=t.TEXT, font=t.FONT["body"], highlightthickness=0)
        self.entry.pack(fill="x", padx=4)
        self.error_label = tk.Label(self, text="", bg=self.cget("bg"), fg=t.ERROR, font=t.FONT["small"],
                                    anchor="w", justify="left")

        self.set(value)
        self.box.bind("<Button-1>", lambda _e: self.focus())
        self.box.inner.bind("<Button-1>", lambda _e: self.focus())
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        self.entry.bind("<Key>", lambda _e: self._error and self.set_error(None))

    def get(self) -> str:
        return "" if self._placeholder_on else self.entry.get()

    def set(self, value: str):
        self.entry.delete(0, "end")
        self.entry.config(fg=t.TEXT)
        self._placeholder_on = False
        self.entry.insert(0, value)
        if not self._focused:
            self._show_placeholder()

    def focus(self):
        self.entry.focus_set()

    def set_error(self, message: str | None):
        self._error = bool(message)
        if message:
            self.error_label.config(text=message)
            self.error_label.pack(fill="x", pady=(4, 0))
        else:
            self.error_label.pack_forget()
        self._paint_border()

    def _show_placeholder(self):
        if not self.entry.get() and self.placeholder:
            self._placeholder_on = True
            self.entry.insert(0, self.placeholder)
            self.entry.config(fg=t.MUTED)

    def _focus_in(self, _e):
        if self._placeholder_on:
            self.entry.delete(0, "end")
            self.entry.config(fg=t.TEXT)
            self._placeholder_on = False
        self._focused = True
        self._paint_border()

    def _focus_out(self, _e):
        self._focused = False
        self._show_placeholder()
        self._paint_border()

    def _paint_border(self):
        self.box.set_colors(outline=t.ERROR if self._error else t.ACCENT if self._focused else t.SUBTLE)


class Dropdown(tk.Frame):
    """Lista wyboru w stylu reszty formularza: pole, które po kliknięciu rozwija listę opcji.
    Lista ma ograniczoną wysokość (mieści się w oknie) i przewija się kółkiem myszy."""

    GAP = 2              # odstęp między opcjami
    MAX_ROWS = 4.5       # ile opcji widać naraz (połówka podpowiada, że lista się przewija)
    MIN_ROWS = 2.5
    ROOM_BELOW = 70      # miejsce pod listą na przycisk "Co mam ubrać?"

    def __init__(self, master, options, value, on_change=None):
        super().__init__(master, bg=master.cget("bg"))
        self.var = tk.StringVar(value=value)
        self.on_change = on_change
        self.options = list(options)
        self.is_open = False

        self.head = RoundedBox(self, fill=t.SUBTLE, outline=t.SUBTLE, pad=8, radius=t.RADIUS - 4, cursor="hand2")
        self.head.pack(fill="x")
        label = tk.Label(self.head.inner, textvariable=self.var, bg=t.SUBTLE, fg=t.TEXT, font=t.FONT["body"],
                         anchor="w", cursor="hand2")
        label.pack(side="left", fill="x", expand=True, padx=4)
        self.arrow = tk.Label(self.head.inner, bg=t.SUBTLE, bd=0, cursor="hand2")
        self.arrow.pack(side="right", padx=(0, 4))
        for w in (self.head, self.head.inner, label, self.arrow):
            w.bind("<Button-1>", lambda _e: self.toggle())

        # panel z przewijanym obszarem: canvas (okno widoku) + ramka z opcjami w środku
        self.panel = RoundedBox(self, fill=t.SUBTLE, pad=4, radius=t.RADIUS - 4, fit=False)
        self.view = tk.Canvas(self.panel.inner, bg=t.SUBTLE, highlightthickness=0, bd=0, height=1)
        self.view.pack(fill="both", expand=True)
        rows = tk.Frame(self.view, bg=t.SUBTLE)
        rows_item = self.view.create_window(0, 0, window=rows, anchor="nw")
        self._buttons = {}
        for i, option in enumerate(self.options):
            btn = RoundedButton(rows, option, lambda o=option: self._select(o), kind="segment",
                                font=t.FONT["small"], padx=10, pady=6, radius=8, anchor="w")
            btn.pack(fill="x", pady=(0 if i == 0 else self.GAP, 0))
            self._buttons[option] = btn
        self.row_height = btn.winfo_reqheight() + self.GAP
        self.rows = rows

        def fit_rows(_e=None):
            self.view.itemconfig(rows_item, width=self.view.winfo_width())
            self.view.config(scrollregion=(0, 0, self.view.winfo_width(), rows.winfo_reqheight()))
        self.view.bind("<Configure>", fit_rows)
        rows.bind("<Configure>", fit_rows)
        bind_wheel((self.view, rows, *self._buttons.values()), self._scroll)
        self._render()

    def get(self) -> str:
        return self.var.get()

    def toggle(self):
        self.is_open = not self.is_open
        if self.is_open:
            self.panel.config(height=self._panel_height())
            self.panel.pack(fill="x", pady=(4, 0))
            self.after_idle(self._scroll_to_selected)
        else:
            self.panel.pack_forget()
        self._render()

    def _panel_height(self) -> int:
        """Wysokość listy: najwyżej MAX_ROWS opcji, ale tyle, żeby zmieściła się w oknie."""
        top = self.head.winfo_rooty() + self.head.winfo_height()
        window = self.winfo_toplevel()
        free = window.winfo_rooty() + window.winfo_height() - top - self.ROOM_BELOW
        rows = max(self.MIN_ROWS, min(self.MAX_ROWS, len(self.options), free / self.row_height))
        return int(rows * self.row_height) + 2 * self.panel.pad

    def _scroll(self, direction: int):
        """Przesuwa listę o jeden wiersz; yview_moveto pilnuje, żeby nie wyjechać poza listę."""
        total = self.rows.winfo_reqheight()
        self.view.yview_moveto(self.view.yview()[0] - direction * self.row_height / total)

    def _scroll_to_selected(self):
        index = self.options.index(self.var.get())
        self.view.yview_moveto(max(0, index - 1) / len(self.options))

    def _select(self, option: str):
        self.var.set(option)
        self.toggle()
        if self.on_change:
            self.on_change()

    def _render(self):
        self.arrow.config(image=icon("strzalka", 14, rotate=180 if self.is_open else 0) or "")
        self.head.set_colors(outline=t.ACCENT if self.is_open else t.SUBTLE)
        for option, btn in self._buttons.items():
            btn.set_kind("selected" if option == self.var.get() else "segment")


class Stepper(RoundedBox):
    """Licznik [−] wartość [+]. Obsługuje przytrzymanie przycisku i kółko myszy.
    editable=True pozwala wpisać liczbę z klawiatury (np. wiek)."""

    def __init__(self, master, value, minimum, maximum, fmt=str, wrap=False, editable=False,
                 on_change=None, width=5):
        super().__init__(master, fill=t.SUBTLE, pad=3, radius=t.RADIUS - 4)
        self.min, self.max = minimum, maximum
        self.fmt, self.wrap, self.editable, self.on_change = fmt, wrap, editable, on_change
        self._value = max(minimum, min(maximum, value))

        minus = RoundedButton(self.inner, "−", lambda: self.step(-1), kind="soft", padx=11, pady=5,
                              repeat=True, radius=8)
        plus = RoundedButton(self.inner, "+", lambda: self.step(1), kind="soft", padx=11, pady=5,
                             repeat=True, radius=8)
        self.entry = tk.Entry(self.inner, width=width, justify="center", relief="flat", bd=0, bg=t.SUBTLE,
                              fg=t.TEXT, readonlybackground=t.SUBTLE, insertbackground=t.TEXT,
                              font=t.FONT["value"], highlightthickness=0)
        minus.grid(row=0, column=0)
        self.entry.grid(row=0, column=1, sticky="ew", padx=2)
        plus.grid(row=0, column=2)
        self.inner.columnconfigure(1, weight=1)

        if editable:
            vcmd = (self.register(lambda p: p == "" or (p.isdigit() and len(p) <= 3)), "%P")
            self.entry.config(validate="key", validatecommand=vcmd)
            self.entry.bind("<FocusOut>", self._commit)
        else:
            self.entry.config(state="readonly", cursor="arrow")
        self._render()
        bind_wheel((self.entry, minus, plus), self.step)

    def get(self) -> int:
        if self.editable:
            self._commit()
        return self._value

    def step(self, delta: int):
        if self.editable:
            self._commit()
        value = self._value + delta
        if self.wrap:
            value = (value - self.min) % (self.max - self.min + 1) + self.min
        else:
            value = max(self.min, min(self.max, value))
        self._set(value)

    def _commit(self, _e=None):
        text = self.entry.get().strip()
        if text.isdigit():
            self._set(max(self.min, min(self.max, int(text))))
        self._render()   # przywraca poprawną wartość, jeśli pole jest puste

    def _set(self, value: int):
        changed = value != self._value
        self._value = value
        self._render()
        if changed and self.on_change:
            self.on_change()

    def _render(self):
        state = self.entry.cget("state")
        self.entry.config(state="normal")
        self.entry.delete(0, "end")
        self.entry.insert(0, self.fmt(self._value))
        self.entry.config(state=state)


class Segmented(RoundedBox):
    """Przełącznik kilku opcji obok siebie (jedna zaznaczona)."""

    def __init__(self, master, options, value):
        super().__init__(master, fill=t.SUBTLE, pad=3, radius=t.RADIUS - 4)
        self.var = tk.StringVar(value=value)
        self._buttons = {}
        for i, option in enumerate(options):
            btn = RoundedButton(self.inner, option, lambda o=option: self.set(o), kind="segment",
                                font=t.FONT["small"], padx=6, pady=6, radius=8)
            btn.grid(row=0, column=i, sticky="ew", padx=(0, 0 if i == len(options) - 1 else 2))
            self.inner.columnconfigure(i, weight=1, uniform="segment")
            self._buttons[option] = btn
        self._render()

    def get(self) -> str:
        return self.var.get()

    def set(self, value: str):
        self.var.set(value)
        self._render()

    def _render(self):
        for option, btn in self._buttons.items():
            btn.set_kind("selected" if option == self.var.get() else "segment")


# ---------- wyniki ----------

class Tile(RoundedBox):
    """Kafelek z jedną wartością pogodową."""

    def __init__(self, master, icon_name, label):
        super().__init__(master, fill=t.CARD, pad=10)
        IconBadge(self.inner, icon_name).grid(row=0, column=0, rowspan=2, padx=(0, 10))
        tk.Label(self.inner, text=label, bg=t.CARD, fg=t.MUTED, font=t.FONT["tile_label"]).grid(
            row=0, column=1, sticky="sw")
        self.value = tk.Label(self.inner, text="–", bg=t.CARD, fg=t.TEXT, font=t.FONT["tile_value"])
        self.value.grid(row=1, column=1, sticky="nw")

    def set(self, value: str):
        self.value.config(text=value)


class Banner(RoundedBox):
    """Zaokrąglony pasek z ostrzeżeniem (kind="warn") albo błędem (kind="error")."""

    KINDS = {
        "warn": (t.WARN_BG, t.WARN_BORDER, t.WARN, "ostrzezenie"),
        "error": (t.ERROR_BG, t.ERROR_BORDER, t.ERROR, "blad"),
    }

    def __init__(self, master, kind="warn"):
        bg, border, fg, icon_name = self.KINDS[kind]
        super().__init__(master, fill=bg, outline=border, pad=10, radius=t.RADIUS - 2)
        icon_label(self.inner, icon_name, 18).pack(side="left", anchor="n", padx=(2, 8), pady=1)
        self.text = tk.Label(self.inner, text="", bg=bg, fg=fg, font=t.FONT["small"], justify="left", anchor="w")
        self.text.pack(side="left", fill="x", expand=True, pady=2)

    def _on_resize(self, _e=None):
        super()._on_resize()
        self.text.config(wraplength=max(100, self.winfo_width() - 2 * self.pad - 40))

    def set_lines(self, lines: list[str]):
        self.text.config(text="\n".join(lines))
        self.after_idle(self._fit_to_content)


class EmptyState(RoundedBox):
    """Karta z ikoną i tekstem obok (przed pierwszym zapytaniem i podczas ładowania)."""

    def __init__(self, master, icon_name, text):
        super().__init__(master, fill=t.CARD, pad=12, fit=False)
        self.center = tk.Frame(self.inner, bg=t.CARD)
        IconBadge(self.center, icon_name, size=40, icon_size=24).pack(side="left", padx=(0, 12))
        self.label = tk.Label(self.center, text=text, bg=t.CARD, fg=t.MUTED, font=t.FONT["body"],
                              wraplength=230, justify="left")
        self.label.pack(side="left")

    def _on_resize(self, _e=None):
        # za mało miejsca (np. rozwinięta lista aktywności): karta znika, zamiast ucinać treść
        fits = self.winfo_height() >= self.center.winfo_reqheight() + 2 * self.pad
        if fits:
            self.center.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.center.place_forget()
        self.fill = t.CARD if fits else self.outer
        self.inner.config(bg=self.fill)
        super()._on_resize()

    def set_text(self, text: str):
        self.label.config(text=text)


class Recommendation(RoundedBox):
    """Karta z rekomendacją podzieloną na sekcje. Przewijana kółkiem myszy, bez paska przewijania."""

    ICONS = {"ubiór": "ubior", "warstwy": "warstwy", "akcesoria": "parasol", "dlaczego": "dlaczego"}
    PADX = 10

    def __init__(self, master):
        super().__init__(master, fill=t.CARD, pad=8, fit=False)
        self.text = tk.Text(self.inner, wrap="word", relief="flat", bd=0, bg=t.CARD, fg=t.TEXT,
                            font=t.FONT["body"], padx=self.PADX, pady=6, height=4, highlightthickness=0,
                            spacing2=2, cursor="arrow")
        self.text.pack(fill="both", expand=True)
        self.text.tag_configure("h", font=t.FONT["heading"], spacing1=4, spacing3=4)
        self.text.tag_configure("body", lmargin1=26, lmargin2=26, spacing3=6)
        self.text.tag_configure("plain", spacing3=6)
        self.text.config(state="disabled")
        self._separators = []
        self.text.bind("<Configure>", self._resize_separators)
        # przewijanie kółkiem także nad marginesem karty
        bind_wheel((self, self.inner), lambda d: self.text.yview_scroll(-d * 2, "units"))

    def show(self, sections: list[tuple[str | None, str]]):
        """sections: lista (nagłówek albo None, treść)."""
        txt = self.text
        txt.config(state="normal")
        for sep in self._separators:
            sep.destroy()
        self._separators.clear()
        txt.delete("1.0", "end")

        for i, (title, body) in enumerate(sections):
            if i:
                sep = tk.Frame(txt, bg=t.BORDER, height=1, width=self._separator_width())
                txt.window_create("end", window=sep, pady=6)
                txt.insert("end", "\n")
                self._separators.append(sep)
            if title:
                self._insert_icon(title)
                txt.insert("end", "  " + title + "\n", "h")
                txt.insert("end", body + "\n", "body")
            else:
                txt.insert("end", body + "\n", "plain")

        txt.config(state="disabled")
        txt.yview_moveto(0)

    def _insert_icon(self, title: str):
        key = title.lower()
        name = next((n for prefix, n in self.ICONS.items() if key.startswith(prefix)), None)
        image = icon(name, 18) if name else None
        if image:
            self.text.image_create("end", image=image, align="center")

    def _separator_width(self) -> int:
        return max(20, self.text.winfo_width() - 2 * self.PADX - 4)

    def _resize_separators(self, _e=None):
        for sep in self._separators:
            sep.config(width=self._separator_width())