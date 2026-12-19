"""Interfejs graficzny."""
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from llm import LLMError, ask_gemini, build_prompt
from pogoda import WeatherError, build_report

RED = "#9a1c1c"

OTHER = "Inna"
ACTIVITIES = [ "Spacer", "Dojazd do pracy lub szkoły (komunikacja)", "Rower", "Bieganie / sport", 
                "Wycieczka w góry", "Zabawa dziecka na dworze", "Praca na zewnątrz", OTHER]
SENSITIVITY = ["Łatwo marznę", "Normalna", "Rzadko marznę"]
DISCLAIMER = ("Rekomendacja ma charakter pomocniczy i opiera się na prognozie, która może być niedokładna. "
            "To nie jest porada medyczna. W razie wątpliwości (zwłaszcza przy dzieciach i seniorach) kieruj się własnym osądem.")

class App(ttk.Frame):
    def __init__(self, master: tk.Tk):
        super().__init__(master, padding=12)
        self.pack(fill="both", expand=True)
        self.results: queue.Queue = queue.Queue()
        self._build_form()
        self._build_output()

    def _build_form(self):
        form = ttk.LabelFrame(self, text="Twój plan na dziś", padding=10)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        self.city = tk.StringVar(value="Kraków")
        self.age = tk.IntVar(value=30)
        self.start = tk.IntVar(value=8)
        self.hours = tk.IntVar(value=4)
        self.activity = tk.StringVar(value=ACTIVITIES[0])
        self.sensitivity = tk.StringVar(value=SENSITIVITY[1])
        self.custom_activity = tk.StringVar()

        self.activity_box = ttk.Combobox(form, textvariable=self.activity, values=ACTIVITIES, state="readonly")
        self.activity_box.bind("<<ComboboxSelected>>", self._on_activity_change)
        self.custom_entry = ttk.Entry(form, textvariable=self.custom_activity, state="disabled")
        rows = [
            ("Miejscowość", ttk.Entry(form, textvariable=self.city)),
            ("Wiek (lata)", ttk.Spinbox(form, from_=0, to=110, textvariable=self.age, width=6)),
            ("Wychodzę o godzinie", ttk.Spinbox(form, from_=0, to=23, textvariable=self.start, width=6)),
            ("Czas na zewnątrz (godz.)", ttk.Spinbox(form, from_=1, to=12, textvariable=self.hours, width=6)),
            ("Aktywność", self.activity_box),
            ("Jaka aktywność?", self.custom_entry),
            ("Wrażliwość na zimno", ttk.Combobox(form, textvariable=self.sensitivity, values=SENSITIVITY, state="readonly")),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            widget.grid(row=i, column=1, sticky="ew", pady=3)

        self.button = ttk.Button(form, text="Co mam ubrać?", command=self.on_submit)
        self.button.grid(row=len(rows), column=0, columnspan=2, pady=(10, 0), sticky="ew")

        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.pack(fill="x", pady=(8, 0))
        self.status = ttk.Label(self, text="", foreground="#555", wraplength=520, justify="left")
        self.status.pack(fill="x", pady=(4, 0))

    def _build_output(self):
        self.alert_label = ttk.Label(self, text="", foreground=RED, justify="left",
                                     wraplength=520, font=("Segoe UI", 10, "bold"))
        self.alert_label.pack(fill="x", pady=(4, 0))
        self.output = tk.Text(self, wrap="word", height=14, width=64, state="disabled",
                              font=("Segoe UI", 11), relief="flat", padx=8, pady=8)
        self.output.pack(fill="both", expand=True, pady=6)
        ttk.Label(self, text=DISCLAIMER, wraplength=520, foreground="#555", justify="left").pack(fill="x")

        source = ttk.Label(self, text="Dane pogodowe: Open-Meteo.com", foreground="#1a5fb4", cursor="hand2")
        source.pack(anchor="w", pady=(6, 0))
        source.bind("<Button-1>", lambda _e: webbrowser.open("https://open-meteo.com/"))

    def _read_profile(self) -> dict:
        try:
            profile = {
                "city": self.city.get().strip(),
                "age": int(self.age.get()),
                "start_hour": int(self.start.get()),
                "hours": int(self.hours.get()),
                "activity": self.activity.get(),
                "sensitivity": self.sensitivity.get(),
            }
        except (tk.TclError, ValueError):
            raise ValueError("Wiek i godziny muszą być liczbami.")
        if not profile["city"]:
            raise ValueError("Podaj miejscowość.")
        if not 0 <= profile["age"] <= 110:
            raise ValueError("Wiek musi być z zakresu 0-110.")
        if not 0 <= profile["start_hour"] <= 23:
            raise ValueError("Godzina wyjścia musi być z zakresu 0-23.")
        if not 1 <= profile["hours"] <= 16:
            raise ValueError("Czas na zewnątrz musi być z zakresu 1-16 godzin.")
        if profile["activity"] == OTHER:
            custom = " ".join(self.custom_activity.get().split())[:60]
            if not custom:
                raise ValueError("Wpisz, jaką aktywność planujesz.")
            profile["activity"] = custom
        return profile

    def on_submit(self):
        try:
            profile = self._read_profile()
        except ValueError as exc:
            self.status.config(text=str(exc), foreground=RED)
            return
        self.button.state(["disabled"])
        self.progress.start(12)
        self.status.config(text="Pobieram prognozę i pytam model...", foreground="#555")
        self._set_output("")
        self.alert_label.config(text="")
        threading.Thread(target=self._worker, args=(profile,), daemon=True).start()
        self.after(100, self._poll)

    def _worker(self, profile: dict):
        try:
            report = build_report(profile["city"], profile["start_hour"], profile["hours"], profile["age"])
            answer = ask_gemini(build_prompt(profile, report))
            self.results.put(("ok", report, answer))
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
        self.progress.stop()
        self.button.state(["!disabled"])
        if item[0] == "error":
            self.status.config(text=item[1], foreground=RED)
            return
        _, report, answer = item
        s = report["summary"]
        place = report["place"]
        where = f"{place['name']}, {place['region']}" if place["region"] else place["name"]
        self.status.config(
            text=(f"{where}: odczuwalna {s['apparent_min']:.0f} do {s['apparent_max']:.0f}°C, "
                  f"opady do {s['precip_prob_max']:.0f}%, wiatr do {s['wind_max']:.0f} km/h, UV do {s['uv_max']:.0f}"),
            foreground="#222")
        if report["alerts"]:
            self.alert_label.config(text="Uwaga:\n" + "\n".join("- " + a for a in report["alerts"]))
        self._set_output(answer)

    def _set_output(self, text: str):
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.config(state="disabled")

    #pole na własną aktywność jest aktywne po wybraniu opcji "Inna"
    def _on_activity_change(self, _event=None):
        if self.activity.get() == OTHER:
            self.custom_entry.config(state="normal")
            self.custom_entry.focus()
        else:
            self.custom_entry.config(state="disabled")

def run():
    root = tk.Tk()
    root.title("Ubierz czapkę!")
    root.minsize(560, 660)
    ttk.Style().theme_use("clam")
    App(root)
    root.mainloop()