"""konfiguracja aplikacji- klucz API z .env"""
import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
REQUEST_TIMEOUT = 20  #sekund -oczekiwanie na odp swerwisu pogodowego