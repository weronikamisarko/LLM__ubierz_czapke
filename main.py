"""'python main.py' - GUI, 'python main.py --cli' wersję konsolową do testów"""
import argparse


#tryb konsolowy
def run_cli():
    from llm import LLMError, ask_gemini, build_prompt
    from pogoda import WeatherError, build_report

    profile = {
        "city": input("Miejscowość: ") or "Kraków",
        "age": int(input("Wiek: ") or 30),
        "start_hour": int(input("Wychodzę o godzinie 0-23: ") or 8),
        "hours": int(input("Ile godzin na zewnątrz: ") or 4),
        "activity": input("Aktywność: ") or "Spacer",
        "sensitivity": "Normalnie",
    }
    try:
        report = build_report(profile["city"], profile["start_hour"], profile["hours"], profile["age"])
        for alert in report["alerts"]:
            print("UWAGA:", alert)
        print()
        print(ask_gemini(build_prompt(profile, report)))
    except (WeatherError, LLMError) as exc:
        print("Błąd:", exc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", action="store_true", help="tryb konsolowy")
    args = parser.parse_args()
    if args.cli:
        run_cli()
    else:
        from gui import run
        run()