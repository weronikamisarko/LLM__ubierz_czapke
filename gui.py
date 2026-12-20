"""Interfejs graficzny: układ okna i logika formularza."""
from __future__ import annotations

import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import ttk

import theme as t
from llm import LLMError, ask_gemini, build_prompt
from pogoda import WeatherError, build_report
from widgets import (Banner, Dropdown, EmptyState, Recommendation, RoundedBox, RoundedButton, Segmented,
                     Stepper, TextField, Tile, app_icon, icon_label, separator)

WINDOW_WIDTH = 400           # proporcje ekranu smartfona
WINDOW_HEIGHT = 740
DEFAULT_CITY = ""            # np. "Kraków", jeśli pole ma być od razu wypełnione
MAX_HOURS = 12
OTHER = "Inna"
ACTIVITIES = ["Spacer", "Dojazd do pracy lub szkoły (komunikacja)", "Rower", "Bieganie / sport",
              "Wycieczka w góry", "Zabawa dziecka na dworze", "Praca na zewnątrz", OTHER]
SENSITIVITY = ["Łatwo marznę", "Normalnie", "Rzadko marznę"]
DISCLAIMER = ("Rekomendacja ma charakter pomocniczy i opiera się na prognozie, która może być niedokładna. "
              "To nie jest porada medyczna. W razie wątpliwości (zwłaszcza przy dzieciach i seniorach) "
              "kieruj się własnym osądem.")
BUTTON_TEXT = "Co mam ubrać?"
EMPTY_TEXT = "Wypełnij formularz i kliknij „Co mam ubrać?”"
LOADING_TEXT = "Sprawdzam pogodę i pytam model…"
# początki komunikatów z pogoda.py, które dotyczą pola "Miejscowość"
CITY_ERRORS = ("Nie znaleziono miejscowości", "Podaj nazwę miejscowości")


class FieldError(Exception):
    """Błąd walidacji przypisany do konkretnego pola formularza."""

    def __init__(self, field: TextField, message: str):
        super().__init__(message)
        self.field = field


def time_range(start: int, hours: int) -> str:
    end = start + hours
    text = f"{start:02d}:00 – {end % 24:02d}:00"
    return text + " (do jutra)" if end > 24 else text


def temp_range(low: float, high: float) -> str:
    """np. '4°C' albo 'od −2 do 3°C' (z typograficznym minusem)."""
    low, high = (str(round(v)).replace("-", "−") for v in (low, high))
    return f"{low}°C" if low == high else f"od {low} do {high}°C"


# nagłówki sekcji z odpowiedzi modelu (format z SYSTEM_PROMPT w llm.py)
_HEADING = re.compile(r"^[\s#-]*(Ubiór|Warstwy[^:\n]*|Akcesoria|Dlaczego)\s*:\s*", re.IGNORECASE | re.MULTILINE)


def parse_answer(text: str) -> list[tuple[str | None, str]]:
    """Dzieli odpowiedź na sekcje. Gdy model nie trzyma się formatu, zwraca całość jako jedną sekcję."""
    text = text.replace("*", "")
    matches = list(_HEADING.finditer(text))
    if not matches:
        return [(None, text.strip())]
    sections = []
    intro = text[:matches[0].start()].strip()
    if intro:
        sections.append((None, intro))
    for match, nxt in zip(matches, matches[1:] + [None]):
        body = text[match.end():nxt.start() if nxt else len(text)].strip()
        sections.append((match.group(1).strip(), body))
    return sections


class App(tk.Frame):
    def __init__(self, master: tk.Tk):
        super().__init__(master, bg=t.BG)
        self.pack(fill="both", expand=True)
        self.results: queue.Queue = queue.Queue()
        self.busy = False
        self.form_collapsed = False

        self._build_header()
        content = tk.Frame(self, bg=t.BG, padx=14, pady=10)
        content.pack(fill="both", expand=True)
        self._build_form(content)
        self._build_footer(content)      # przed wynikami, żeby stopka zawsze była widoczna na dole
        self._build_results(content)
        self._update_range()
        master.bind("<Return>", self.on_submit)

    # ---------- budowa okna ----------

    def _build_header(self):
        bar = tk.Frame(self, bg=t.ACCENT_DARK, padx=16, pady=12)
        bar.pack(fill="x")
        logo = app_icon(42, bg=t.ACCENT_DARK)
        if logo:
            tk.Label(bar, image=logo, bg=t.ACCENT_DARK, bd=0).pack(side="left", padx=(0, 12))
        texts = tk.Frame(bar, bg=t.ACCENT_DARK)
        texts.pack(side="left", fill="x", expand=True)
        tk.Label(texts, text="Ubierz czapkę!", bg=t.ACCENT_DARK, fg=t.ON_DARK, font=t.FONT["title"]).pack(anchor="w")
        tk.Label(texts, text="Powiedz, co planujesz, a podpowiem, w co się ubrać.", bg=t.ACCENT_DARK,
                 fg=t.ON_DARK_MUTED, font=t.FONT["subtitle"], justify="left", wraplength=280).pack(anchor="w")

    def _section(self, parent, title: str, first=False) -> tk.Frame:
        if not first:
            separator(parent).pack(fill="x", pady=10)
        tk.Label(parent, text=title.upper(), bg=t.CARD, fg=t.ACCENT, font=t.FONT["eyebrow"]).pack(
            anchor="w", pady=(0, 6))
        frame = tk.Frame(parent, bg=t.CARD)
        frame.pack(fill="x")
        return frame

    def _label(self, parent, text) -> tk.Label:
        return tk.Label(parent, text=text, bg=t.CARD, fg=t.TEXT, font=t.FONT["label"])

    def _build_form(self, parent):
        self.form = RoundedBox(parent, fill=t.CARD, pad=12)
        self.form.pack(fill="x")
        body = self.form_body = tk.Frame(self.form.inner, bg=t.CARD)
        body.pack(fill="x")

        # --- Gdzie i kiedy ---
        where = self._section(body, "Gdzie i kiedy", first=True)
        where.columnconfigure((0, 1), weight=1, uniform="where")
        self._label(where, "Miejscowość").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.city = TextField(where, placeholder="np. Kraków", value=DEFAULT_CITY)
        self.city.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self._label(where, "Wychodzę o").grid(row=2, column=0, sticky="w", pady=(0, 4))
        self._label(where, "Na jak długo").grid(row=2, column=1, sticky="w", pady=(0, 4), padx=(8, 0))
        self.start = Stepper(where, datetime.now().hour, 0, 23, fmt=lambda v: f"{v:02d}:00", wrap=True,
                             on_change=self._update_range, width=5)
        self.start.grid(row=3, column=0, sticky="ew")
        self.hours = Stepper(where, 4, 1, MAX_HOURS, fmt=lambda v: f"{v} h", on_change=self._update_range, width=4)
        self.hours.grid(row=3, column=1, sticky="ew", padx=(8, 0))
        self.range_label = tk.Label(where, text="", bg=t.CARD, fg=t.MUTED, font=t.FONT["small"])
        self.range_label.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # --- O Tobie ---
        about = self._section(body, "O Tobie")
        about.columnconfigure(0, weight=1)
        self._label(about, "Wiek (lata)").grid(row=0, column=0, sticky="w")
        self.age = Stepper(about, 30, 0, 110, editable=True, width=4)
        self.age.grid(row=0, column=1, sticky="e")
        self._label(about, "Wrażliwość na zimno").grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 4))
        self.sensitivity = Segmented(about, SENSITIVITY, SENSITIVITY[1])
        self.sensitivity.grid(row=2, column=0, columnspan=2, sticky="ew")

        # --- Aktywność ---
        act = self._section(body, "Aktywność")
        self.activity = Dropdown(act, ACTIVITIES, ACTIVITIES[0], on_change=self._on_activity_change)
        self.activity.pack(fill="x")
        self.custom = TextField(act, placeholder="Jaka aktywność? np. grzybobranie")
        # pole self.custom jest pokazywane dopiero po wybraniu "Inna"

        # --- przycisk i pasek postępu ---
        self.button = RoundedButton(body, BUTTON_TEXT, self.on_submit, pady=10)
        self.button.pack(fill="x", pady=(12, 0))
        progress_slot = tk.Frame(body, bg=t.CARD, height=6)   # stałe miejsce, żeby układ nie skakał
        progress_slot.pack(fill="x", pady=(4, 0))
        self.progress = ttk.Progressbar(progress_slot, mode="indeterminate", style="Accent.Horizontal.TProgressbar")

        # --- zwinięty formularz (po pokazaniu wyniku): jedna linijka z podsumowaniem ---
        self.form_summary = tk.Frame(self.form.inner, bg=t.CARD)
        RoundedButton(self.form_summary, "Zmień", self._expand_form, kind="soft", font=t.FONT["label"],
                      padx=12, pady=6).pack(side="right", anchor="n")
        self.summary_label = tk.Label(self.form_summary, text="", bg=t.CARD, fg=t.TEXT, font=t.FONT["small"],
                                      justify="left", anchor="w", wraplength=270)
        self.summary_label.pack(side="left", fill="x", expand=True, padx=(0, 10))

    def _build_results(self, parent):
        area = tk.Frame(parent, bg=t.BG)
        area.pack(fill="both", expand=True, pady=(10, 0))

        self.empty_view = EmptyState(area, "parasol", EMPTY_TEXT)
        self.error_view = Banner(area, "error")

        self.result_view = tk.Frame(area, bg=t.BG)
        place_row = tk.Frame(self.result_view, bg=t.BG)
        place_row.pack(fill="x", padx=2)
        icon_label(place_row, "lokalizacja", 14).pack(side="left", padx=(0, 6))
        self.place_label = tk.Label(place_row, text="", bg=t.BG, fg=t.MUTED, font=t.FONT["small"], anchor="w")
        self.place_label.pack(side="left", fill="x")

        tiles = tk.Frame(self.result_view, bg=t.BG)
        tiles.pack(fill="x", pady=(6, 8))
        tiles.columnconfigure((0, 1), weight=1, uniform="tile")
        self.tiles = {}
        for i, (key, icon_name, label) in enumerate([("apparent", "temperatura", "Odczuwalna"),
                                                     ("precip", "opady", "Szansa opadów"),
                                                     ("wind", "wiatr", "Wiatr"),
                                                     ("uv", "uv", "Indeks UV")]):
            row, col = divmod(i, 2)
            self.tiles[key] = Tile(tiles, icon_name, label)
            self.tiles[key].grid(row=row, column=col, sticky="ew",
                                 padx=(0, 4) if col == 0 else (4, 0), pady=(0, 8) if row == 0 else 0)
        self.alert_view = Banner(self.result_view, "warn")
        disclaimer = tk.Label(self.result_view, text=DISCLAIMER, bg=t.BG, fg=t.MUTED, font=t.FONT["tiny"],
                              justify="left", anchor="w")
        disclaimer.pack(side="bottom", fill="x", pady=(8, 0))
        self.result_view.bind("<Configure>", lambda e: disclaimer.config(wraplength=e.width - 8))
        self.recommendation = Recommendation(self.result_view)
        self.recommendation.pack(fill="both", expand=True)

        self._views = (self.empty_view, self.error_view, self.result_view)
        self._current = None
        self._show(self.empty_view)

    def _build_footer(self, parent):
        link = tk.Label(parent, text="Dane pogodowe: Open-Meteo.com", bg=t.BG, fg=t.ACCENT, font=t.FONT["link"],
                        cursor="hand2")
        link.pack(side="bottom", anchor="w", pady=(8, 0))
        link.bind("<Button-1>", lambda _e: webbrowser.open("https://open-meteo.com/"))

    # ---------- zachowanie ----------

    def _show(self, view):
        for v in self._views:
            v.pack_forget()
        if view is self.error_view:
            view.pack(fill="x", anchor="n")
        else:
            view.pack(fill="both", expand=True)
        self._current = view

    def _collapse_form(self, profile: dict):
        self.summary_label.config(text=" · ".join([
            profile["city"], time_range(profile["start_hour"], profile["hours"]),
            profile["activity"], f'{profile["age"]} lat', profile["sensitivity"]]))
        self.form_body.pack_forget()
        self.form_summary.pack(fill="x")
        self.form_collapsed = True

    def _expand_form(self):
        self.form_summary.pack_forget()
        self.form_body.pack(fill="x")
        self.form_collapsed = False
        self._show(self.empty_view)   # stary wynik nie mieści się pod pełnym formularzem

    def _update_range(self):
        self.range_label.config(text="Przedział prognozy: " + time_range(self.start.get(), self.hours.get()))

    def _on_activity_change(self):
        if self.activity.get() == OTHER:
            self.custom.pack(fill="x", pady=(8, 0))
            self.custom.focus()
        else:
            self.custom.set_error(None)
            self.custom.pack_forget()

    def _read_profile(self) -> dict:
        city = self.city.get().strip()
        if not city:
            raise FieldError(self.city, "Podaj miejscowość.")
        activity = self.activity.get()
        if activity == OTHER:
            activity = " ".join(self.custom.get().split())[:60]
            if not activity:
                raise FieldError(self.custom, "Wpisz, jaką aktywność planujesz.")
        return {
            "city": city,
            "age": self.age.get(),
            "start_hour": self.start.get(),
            "hours": self.hours.get(),
            "activity": activity,
            "sensitivity": self.sensitivity.get(),
        }

    def on_submit(self, _event=None):
        if self.busy or self.form_collapsed:
            return
        self.city.set_error(None)
        self.custom.set_error(None)
        try:
            profile = self._read_profile()
        except FieldError as exc:
            exc.field.set_error(str(exc))
            exc.field.focus()
            return
        self._set_busy(True)
        threading.Thread(target=self._worker, args=(profile,), daemon=True).start()
        self.after(100, self._poll)

    def _set_busy(self, busy: bool):
        self.busy = busy
        if busy:
            self.button.set_enabled(False, "Sprawdzam pogodę…")
            self.progress.place(relx=0, rely=0.5, relwidth=1, anchor="w")
            self.progress.start(12)
            self.empty_view.set_text(LOADING_TEXT)
            self._show(self.empty_view)
        else:
            self.progress.stop()
            self.progress.place_forget()
            self.button.set_enabled(True, BUTTON_TEXT)
            self.empty_view.set_text(EMPTY_TEXT)

    def _worker(self, profile: dict):
        try:
            report = build_report(profile["city"], profile["start_hour"], profile["hours"], profile["age"])
            answer = ask_gemini(build_prompt(profile, report))
            self.results.put(("ok", profile, report, answer))
        except (WeatherError, LLMError) as exc:
            self.results.put(("error", str(exc)))
        except Exception as exc:
            self.results.put(("error", f"Nieoczekiwany błąd: {exc}"))

    def _poll(self):
        try:
            item = self.results.get_nowait()
        except queue.Empty:
            self.after(100, self._poll)
            return
        self._set_busy(False)
        if item[0] == "error":
            self._show_error(item[1])
        else:
            self._show_result(*item[1:])

    def _show_error(self, message: str):
        if message.startswith(CITY_ERRORS):
            self.city.set_error(message)
            self.city.focus()
            self._show(self.empty_view)
        else:
            self.error_view.set_lines([message])
            self._show(self.error_view)

    def _show_result(self, profile: dict, report: dict, answer: str):
        s = report["summary"]
        place = report["place"]
        region = place["region"].replace("Województwo", "woj.")
        where = ", ".join(p for p in (place["name"], region) if p)
        self.place_label.config(text=f"{where} · {time_range(profile['start_hour'], profile['hours'])}")

        self.tiles["apparent"].set(temp_range(s["apparent_min"], s["apparent_max"]))
        self.tiles["precip"].set(f"{s['precip_prob_max']:.0f}%")
        self.tiles["wind"].set(f"do {s['wind_max']:.0f} km/h")
        self.tiles["uv"].set(f"{s['uv_max']:.0f}")

        if report["alerts"]:
            self.alert_view.set_lines(report["alerts"])
            self.alert_view.pack(fill="x", pady=(0, 8), before=self.recommendation)
        else:
            self.alert_view.pack_forget()

        self.recommendation.show(parse_answer(answer))
        self._show(self.result_view)
        self._collapse_form(profile)


def run():
    if sys.platform == "win32":   # żeby pasek zadań Windows pokazywał naszą ikonę, a nie ikonę Pythona
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ubierz.czapke")
        except Exception:
            pass
    root = tk.Tk()
    root.title("Ubierz czapkę!")
    t.setup(root)
    window_icons = [img for img in (app_icon(64), app_icon(32)) if img]
    if window_icons:
        root.iconphoto(True, *window_icons)
    height = min(WINDOW_HEIGHT, root.winfo_screenheight() - 90)
    root.geometry(f"{WINDOW_WIDTH}x{height}")
    root.minsize(360, min(620, height))
    App(root)
    root.mainloop()