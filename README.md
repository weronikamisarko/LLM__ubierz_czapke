# Ubierz czapkę! (asystent ubioru AI)

Aplikacja w Pythonie, która na podstawie godzinowej prognozy pogody z Open-Meteo
i modelu Gemini podpowiada, w co się ubrać. Uwzględnia miejscowość, wiek, aktywność,
wrażliwość na zimno i czas spędzony na zewnątrz.

## Funkcje

- prognoza godzinowa na wybrany przedział czasu (temperatura, temperatura odczuwalna, opady, wiatr, UV)
- informacja o jakości powietrza
- ostrzeżenia m.in. o mrozie, upale, silnym wietrze, wysokim UV, burzy i złej jakości powietrza
- porada dopasowana do wieku, aktywności i wrażliwości na zimno
- interfejs graficzny oraz tryb konsolowy

## Wymagania

- Python 3.10 lub nowszy
- połączenie z internetem
- klucz API Gemini z [Google AI Studio](https://aistudio.google.com/apikey)

Open-Meteo nie wymaga klucza API.

## Instalacja

1. Otwórz terminal w folderze projektu i zainstaluj biblioteki:

   ```
   python -m pip install -r requirements.txt
   ```

2. Utwórz plik `.env` na podstawie wzoru (Windows):

   ```
   copy .env.example .env
   ```

   Na Linuksie i macOS użyj `cp .env.example .env`.

3. Wpisz w pliku `.env` swój klucz:

   ```
   GEMINI_API_KEY=twój_klucz
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```

Nie udostępniaj pliku `.env`. Jest wpisany do `.gitignore`, więc nie trafi do repozytorium.

## Uruchomienie

Interfejs graficzny:

```
python main.py
```

Tryb konsolowy:

```
python main.py --cli
```

## Jak to działa

1. Aplikacja zamienia nazwę miejscowości na współrzędne.
2. Pobiera z Open-Meteo prognozę godzinową i dane o jakości powietrza.
3. Wybiera godziny pobytu na zewnątrz, tworzy podsumowanie i ostrzeżenia.
4. Wysyła do Gemini profil użytkownika i dane pogodowe.
5. Wyświetla propozycję ubioru, akcesoriów i uzasadnienie.

## Struktura projektu

| Plik | Opis |
|---|---|
| `main.py` | uruchamianie aplikacji (okno lub konsola) |
| `gui.py` | główne okno |
| `widgets.py` | własne kontrolki interfejsu |
| `theme.py` | wygląd interfejsu |
| `pogoda.py` | pobieranie i przetwarzanie danych pogodowych |
| `llm.py` | prompt i komunikacja z Gemini |
| `config.py` | wczytywanie ustawień z `.env` |
| `img/` | ikony |


## Źródła danych

- pogoda i jakość powietrza: [Open-Meteo](https://open-meteo.com/)
- porady: Google Gemini API