"""LLM: prompt i wywołanie Gemini API"""
from __future__ import annotations
import json
import time
import requests

from config import GEMINI_API_KEY, GEMINI_MODEL
from pogoda import WEATHER_CODES

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SYSTEM_PROMPT = """Jesteś asystentem, który doradza, w co się ubrać, na podstawie prognozy pogody.
ZASADY:
1. Opieraj się WYŁĄCZNIE na danych pogodowych podanych w wiadomości użytkownika. Nie zgaduj pogody ani nie dodawaj danych, których nie ma.
2. Zajmujesz się tylko doborem ubioru i akcesoriów (kurtka, warstwy, czapka, rękawiczki, buty, parasol, krem z filtrem). Nie udzielaj porad medycznych ani nie diagnozuj.
3. Dostosuj radę do wieku, aktywności, wrażliwości na zimno i czasu spędzonego na zewnątrz.
4. Uwzględnij zmiany pogody w ciągu wskazanych godzin (np. chłodny poranek i cieplejsze popołudnie: ubranie warstwowe).
5. Dla dzieci poniżej 3 lat i osób od 65 lat zalecaj ubiór ostrożniejszy (cieplejszy przy zimnie, lżejszy i przewiewny przy upale).
6. Jeśli dane wskazują skrajne warunki, powiedz o tym wprost i zasugeruj skrócenie czasu na zewnątrz.
7. Odpowiadaj zwięźle, prostym tekstem BEZ formatowania markdown (bez gwiazdek i nagłówków z #).

FORMAT ODPOWIEDZI:
Ubiór: (2-5 konkretnych elementów, od góry do dołu)
Warstwy i zmiany w ciągu dnia: (1-2 zdania)
Akcesoria: (parasol, czapka, rękawiczki, okulary, krem itp., tylko jeśli potrzebne, nie wymieniaj tego samego co w ubiorze, jeśli nie potrzeba, napisz "brak")
Dlaczego: (1-3 zdania z odwołaniem do liczb z danych)
"""


class LLMError(Exception):
    """Błąd komunikacji z modelem."""


def age_profile(age: int) -> tuple[str, str]:
    if age < 3:
        return (
            "małe dziecko (poniżej 3 lat)",
            "Zwracaj się do rodzica. Przy chłodzie dodaj jedną warstwę więcej niż dla dorosłego "
            "(zwłaszcza w wózku), stawiaj na łatwe do zdejmowania warstwy oraz ochronę przed wiatrem i słońcem.",
        )
    if age < 7:
        return (
            "przedszkolak (3-6 lat)",
            "Zwracaj się do rodzica. Proponuj wygodne ubrania do ruchu, odporne na wiatr "
            "i przemoczenie przy zabawie (np. nieprzemakalne buty lub kurtka przy opadach).",
        )
    if age < 13:
        return (
            "dziecko szkolne (7-12 lat)",
            "Zwracaj się do rodzica lub dziecka. Postaw na praktyczne warstwy łatwe do zdjęcia "
            "w pomieszczeniu i przypomnij o nakryciu głowy lub ochronie UV, gdy pogoda tego wymaga.",
        )
    if age < 18:
        return (
            "nastolatek (13-17 lat)",
            "Pisz naturalnie, zwięźle i bez pouczania, jednocześnie nie rezygnuj z ciepłego ubrania, gdy uważasz to za potrzebne. Proponuj praktyczne, codzienne warstwy.",
        )
    if age < 65:
        return (
            "dorosły (18-64 lat)",
            "Pisz konkretnie i rzeczowo, skup się na komforcie podczas wybranej aktywności.",
        )
    return (
        "senior (65 lat lub więcej)",
        "Pisz uprzejmie i jasno. Zachowaj większą ostrożność przy chłodzie, wietrze i upale; "
        "przy deszczu lub mrozie zwróć uwagę na stabilne, antypoślizgowe obuwie.",
    )


def build_prompt(profile: dict, report: dict) -> str:
    group, age_note = age_profile(profile["age"])
    hours = [
        {
            "godzina": r["time"][11:16],
            "temp_C": r["temp"],
            "odczuwalna_C": r["apparent"],
            "szansa_opadow_proc": r["precip_prob"],
            "opad_mm": r["precip"],
            "wiatr_kmh": r["wind"],
            "uv": r["uv"],
            "warunki": WEATHER_CODES.get(r["code"], "brak danych"),
        }
        for r in report["window"]
    ]
    data = {
        "miejsce": f'{report["place"]["name"]}, {report["place"]["country"]}',
        "podsumowanie": report["summary"],
        "ostrzezenia": report.get("alerts", []),
        "godziny": hours,
    }
    return (
        "PROFIL UŻYTKOWNIKA:\n"
        f'- wiek: {profile["age"]} lat ({group})\n'
        f'- wskazówki dla wieku: {age_note}\n'
        f'- aktywność: "{profile["activity"]}"\n'
        f'- wrażliwość na zimno: {profile["sensitivity"]}\n'
        f'- czas na zewnątrz: od {profile["start_hour"]}:00, przez {profile["hours"]} godz.\n\n'
        "DANE POGODOWE:\n"
        f"{json.dumps(data, ensure_ascii=False, indent=1)}\n\n"
        "Zaproponuj ubiór zgodnie z zasadami i wskazówkami dla wieku."
    )



def ask_gemini(prompt: str, retries: int = 2) -> str:
    if not GEMINI_API_KEY or GEMINI_API_KEY.startswith("wklej"):
        raise LLMError("Brak klucza GEMINI_API_KEY!! Uzupełnij plik .env!!")

    url = API_URL.format(model=GEMINI_MODEL)
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY}

    for attempt in range(retries + 1):
        try:
            response = requests.post(url, headers=headers, json=body, timeout=60)
        except requests.exceptions.RequestException as exc:
            raise LLMError(f"Nie udało się połączyć z Gemini API: {exc}")

        if response.status_code in (429, 500, 503) and attempt < retries:
            time.sleep(2 * (attempt + 1))  # krótka przerwa i ponowna próba
            continue
        if response.status_code in (400, 401, 403, 404):
            raise LLMError(f"Gemini odrzuciło zapytanie (HTTP {response.status_code}): {response.text[:300]}")
        if response.status_code == 429:
            raise LLMError("Przekroczono limit zapytań do Gemini. Spróbuj za chwilę.")
        if not response.ok:
            raise LLMError(f"Błąd Gemini API (HTTP {response.status_code}).")

        try:
            data = response.json()
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, ValueError):
            raise LLMError("Model nie zwrócił odpowiedzi. Spróbuj ponownie.")
    raise LLMError("Nie udało się uzyskać odpowiedzi od modelu.")