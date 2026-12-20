"""Wygląd aplikacji: kolory, czcionki i style ttk w jednym miejscu."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# --- kolory (zieleń dopasowana do ikony) ---
BG = "#e8f2ee"             # tło okna (jasna mięta)
CARD = "#ffffff"           # tło kart
SUBTLE = "#eef6f3"         # tło pól, liczników i przełącznika
SUBTLE_HOVER = "#d9ebe5"   # najechanie myszą na jasne elementy
BORDER = "#d3e5de"         # linie oddzielające
TEXT = "#12302a"
MUTED = "#5e756d"
ACCENT = "#0e6b5c"         # przyciski, zaznaczenia
ACCENT_HOVER = "#0a5649"
ACCENT_DARK = "#0a4d42"    # pasek nagłówka
ACCENT_SOFT = "#d6ece6"    # tło ikon w kafelkach
ON_DARK = "#ffffff"
ON_DARK_MUTED = "#b9ddd3"
DISABLED_BG = "#dfe9e5"
DISABLED_FG = "#93a59f"
ERROR = "#b42318"
ERROR_BG = "#fdeceb"
ERROR_BORDER = "#f2b8b2"
WARN = "#7a4a00"
WARN_BG = "#fdf4e3"
WARN_BORDER = "#efd5a2"

RADIUS = 14                # zaokrąglenie kart (px)

# czcionki - uzupełniane w setup(), bo wymagają istniejącego okna
FONT = {}

_PREFERRED_FAMILIES = ("Segoe UI", "Inter", "Helvetica Neue", "Ubuntu", "DejaVu Sans", "Arial")


def setup(root: tk.Tk) -> None:
    """Wywołać raz, zaraz po utworzeniu okna, przed budową kontrolek."""
    available = set(tkfont.families(root))
    family = next((f for f in _PREFERRED_FAMILIES if f in available),
                  tkfont.nametofont("TkDefaultFont").actual("family"))
    FONT.update({
        "title": (family, 16, "bold"),
        "subtitle": (family, 9),
        "eyebrow": (family, 8, "bold"),     # małe nagłówki sekcji
        "label": (family, 9, "bold"),
        "body": (family, 10),
        "value": (family, 10, "bold"),
        "small": (family, 9),
        "tiny": (family, 8),
        "tile_label": (family, 8),
        "tile_value": (family, 11, "bold"),
        "heading": (family, 10, "bold"),
        "button": (family, 10, "bold"),
        "link": (family, 8, "underline"),
    })

    root.configure(bg=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Accent.Horizontal.TProgressbar", troughcolor=SUBTLE, background=ACCENT,
                    bordercolor=SUBTLE, lightcolor=ACCENT, darkcolor=ACCENT, thickness=4)