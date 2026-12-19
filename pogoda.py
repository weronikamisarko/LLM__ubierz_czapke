"""POGODA - geokodowanie, prognoza godzinowa i jakość powietrza z Open-Meteo"""

from __future__ import annotations
from datetime import datetime, timedelta
import requests
from config import REQUEST_TIMEOUT #limit czekania z config.py

#adresy usług z Open-Meteo
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"          #współrzedne miasta
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"                   #prognoza  
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality" #jakość powietrza

#kody pogody WMO używane przez OpenMeteo - Weather variable documentation
WEATHER_CODES = {
    0: "bezchmurnie", 1: "przeważnie słonecznie", 2: "częściowe zachmurzenie", 3: "pochmurno",
    45: "mgła", 48: "mgła osadzająca szadź",
    51: "lekka mżawka", 53: "mżawka", 55: "silna mżawka",
    56: "marznąca mżawka", 57: "silna marznąca mżawka",
    61: "lekki deszcz", 63: "deszcz", 65: "silny deszcz",
    66: "marznący deszcz", 67: "silny marznący deszcz",
    71: "lekki śnieg", 73: "śnieg", 75: "silny śnieg", 77: "ziarna śnieżne",
    80: "przelotny deszcz", 81: "silny przelotny deszcz", 82: "ulewa",
    85: "przelotny śnieg", 86: "silny przelotny śnieg",
    95: "burza", 96: "burza z gradem", 99: "silna burza z gradem",
}

class WeatherError(Exception):
    """Błąd pobierania lub przetwarzania danych pogodowych"""

# wysyła zapytanie do open-meteo i zwraca odpowiedź jako słownik
def _get_json(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        raise WeatherError("Serwis pogodowy nie odpowiada (przekroczono czas oczekiwania).")
    except requests.exceptions.RequestException as exc:
        raise WeatherError(f"Nie udało się pobrać danych pogodowych: {exc}")
    except ValueError:
        raise WeatherError("Serwis pogodowy zwrócił nieprawidłową odpowiedź.")


#zamiana nazwy miejscowości na współrzędne
def geocode(city: str) -> dict:
    city = city.strip()
    if not city:
        raise WeatherError("Podaj nazwę miejscowości.")
    data = _get_json(GEOCODING_URL, {"name": city, "count": 1, "language": "pl"})
    results = data.get("results")
    if not results:
        raise WeatherError(f"Nie znaleziono miejscowości: {city}")
    place = results[0]
    return {
        "name": place["name"],
        "region": place.get("admin1", ""),
        "country": place.get("country", ""),
        "latitude": place["latitude"],
        "longitude": place["longitude"],
    }

#prognoza godzinowa na dziś i jutro
def fetch_hourly(latitude: float, longitude: float) -> list[dict]:
    data = _get_json(FORECAST_URL, { "latitude": latitude, "longitude": longitude,
        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,wind_speed_10m,uv_index,weather_code",
        "timezone": "auto",
        "forecast_days": 2,
    })
    hourly = data.get("hourly")
    if not hourly or "time" not in hourly:
        raise WeatherError("Brak prognozy godzinowej z serwisu Open-Meteo.")
    
    #łączenie osobnych list z API w jeden słownik na godzinę 
    rows = []
    for i, time in enumerate(hourly["time"]):
        rows.append({
            "time": time,
            "temp": hourly["temperature_2m"][i],
            "apparent": hourly["apparent_temperature"][i],
            "precip_prob": hourly["precipitation_probability"][i],
            "precip": hourly["precipitation"][i],
            "wind": hourly["wind_speed_10m"][i],
            "uv": hourly["uv_index"][i],
            "code": hourly["weather_code"][i],
        })
    return rows

#jakoś powietrza godzina po godzinie
def fetch_air_quality(latitude: float, longitude: float) -> dict[str, float]:
    try:
        data = _get_json(AIR_QUALITY_URL, {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "european_aqi",
            "timezone": "auto",
            "forecast_days": 2,
        })
        hourly = data["hourly"]
        return {t: v for t, v in zip(hourly["time"], hourly["european_aqi"]) if v is not None}
    except (WeatherError, KeyError):
        return {}

#wybór godzin kiedy użytkowinik bedzie na zewnątrz
def select_window(rows: list[dict], start_hour: int, hours: int) -> list[dict]:
    if not rows:
        return []
    first_day = datetime.fromisoformat(rows[0]["time"]).replace(hour=0, minute=0)
    start = first_day + timedelta(hours=start_hour)
    end = start + timedelta(hours=hours)
    return [r for r in rows if start <= datetime.fromisoformat(r["time"]) < end]

#pomija brakujące wartości z api
def _values(window: list[dict], key: str) -> list[float]:
    return [r[key] for r in window if r.get(key) is not None]

#podsumowanie okna czasowego - min i max dla zmiennych
def summarize(window: list[dict]) -> dict:
    if not window:
        raise WeatherError("Brak danych pogodowych dla wybranych godzin.")
    codes = sorted({r["code"] for r in window if r.get("code") is not None})
    aqi = _values(window, "aqi")
    return {
        "temp_min": min(_values(window, "temp")),
        "temp_max": max(_values(window, "temp")),
        "apparent_min": min(_values(window, "apparent")),
        "apparent_max": max(_values(window, "apparent")),
        "precip_prob_max": max(_values(window, "precip_prob") or [0]),
        "precip_sum": round(sum(_values(window, "precip")), 1),
        "wind_max": max(_values(window, "wind") or [0]),
        "uv_max": max(_values(window, "uv") or [0]),
        "aqi_max": max(aqi) if aqi else None,
        "codes": codes,
        "conditions": [WEATHER_CODES.get(c, f"kod {c}") for c in codes],
    }

#OSTRZEŻENIA POGODOWE 
def compute_alerts(summary: dict, age: int) -> list[str]:
    alerts = []
    if summary["apparent_min"] <= -10:
        alerts.append("Silny mróz (temperatura odczuwalna poniżej -10°C): ogranicz czas na zewnątrz.")
    if summary["apparent_max"] >= 30:
        alerts.append("Upał (temperatura odczuwalna 30°C lub więcej): pij dużo wody, unikaj słońca.")
    if summary["wind_max"] >= 50:
        alerts.append("Bardzo silny wiatr (50 km/h lub więcej).")
    if summary["uv_max"] >= 6:
        alerts.append("Wysoki indeks UV: nakrycie głowy, okulary i krem z filtrem.")
    if any(c >= 95 for c in summary["codes"]):
        alerts.append("Prognozowana burza: rozważ zmianę planów.")
    if summary["aqi_max"] is not None and summary["aqi_max"] >= 60:
        alerts.append("Pogorszona jakość powietrza: rozważ ograniczenie wysiłku na zewnątrz.")
    if age < 3 or age >= 65:
        if summary["apparent_min"] <= 0 or summary["apparent_max"] >= 27:
            alerts.append("Osoby najmłodsze i starsze są wrażliwsze na zimno i upał: zachowaj dodatkową ostrożność.")
    return alerts

#zwraca komplet danych pogodowych dla promptu 
def build_report(city: str, start_hour: int, hours: int, age: int = 30) -> dict:
    place = geocode(city)
    rows = fetch_hourly(place["latitude"], place["longitude"])
    aqi = fetch_air_quality(place["latitude"], place["longitude"])
    for r in rows:
        r["aqi"] = aqi.get(r["time"])
    window = select_window(rows, start_hour, hours)
    summary = summarize(window)
    return {
        "place": place,
        "window": window,
        "summary": summary,
        "alerts": compute_alerts(summary, age),
    }