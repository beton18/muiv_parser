# -*- coding: utf-8 -*-
"""
Конфигурация системы мониторинга.
Загружает переменные окружения из .env файла.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Загрузка переменных окружения
load_dotenv()

# === Пути ===
BASE_DIR = Path(__file__).parent  # Корневая директория проекта
DB_PATH = BASE_DIR / "data" / "monitor.db"  # Путь к SQLite базе
LOGS_DIR = BASE_DIR / "logs"  # Директория логов
REPORTS_DIR = BASE_DIR / "reports"  # Директория отчётов

# === API ключи ===
AI_API_KEY = os.getenv("AI_API_KEY", "")  # OpenRouter API ключ
AI_MODEL = "google/gemini-2.0-flash-lite-001"  # Модель для анализа
AI_BASE_URL = "https://openrouter.ai/api/v1"  # OpenRouter endpoint

# === Карты: URL организации ===
MAPS_URLS = {
    "yandex": "https://yandex.ru/maps/org/moskovskiy_universitet_imeni_s_yu_vitte/1384213316/reviews/?ll=37.655150%2C55.700339&tab=reviews&z=17.78",
    "2gis": "https://2gis.ru/moscow/inside/4504235282612090/firm/4504127908592168/tab/reviews?m=37.59292%2C55.720522%2F11.86",
    "google": "https://www.google.com/maps/place/%D0%9C%D0%BE%D1%81%D0%BA%D0%BE%D0%B2%D1%81%D0%BA%D0%B8%D0%B9+%D1%83%D0%BD%D0%B8%D0%B2%D0%B5%D1%80%D1%81%D0%B8%D1%82%D0%B5%D1%82+%D0%B8%D0%BC.+%D0%A1.%D0%AE.+%D0%92%D0%B8%D1%82%D1%82%D0%B5/@55.700469,37.6522492,17z/data=!4m8!3m7!1s0x4141010dbb46dbd9:0x28b441644cae4321!8m2!3d55.700466!4d37.6548241!9m1!1b1!16s%2Fg%2F1tj2gfdf?entry=ttu&g_ep=EgoyMDI1MTEyMy4xIKXMDSoASAFQAw%3D%3D",
}

# === Сайты отзывов ===
REVIEW_SITES = {
    "yell": "https://www.yell.ru/moscow/com/moskovskiy-universitet-imeni-s-yu-vitte_11756378/reviews/",
    "ros-obrazovanie": "https://ros-obrazovanie.ru/uz/33/reviews/",
    "srp": "https://www.spr.ru/moskva/vuzi/reviews/moskovskiy-universitet-im-s-yu-vitte.html",
    "vuzopedia": "https://vuzopedia.ru/vuz/1209/otziv",
    "rubrikator": "https://rubrikator.org/items/moskovskiy-universitet_261207",
    "vuz.edunetwork": "https://vuz.edunetwork.ru/77/v399/opinions/",
    "flamp": "https://moscow.flamp.ru/firm/moskovskijj_universitet_im_s_yu_vitte_chou-4504127908592168",
    "otzovik": "https://otzovik.com/reviews/moskovskiy_universitet_imeni_s_yu_vitte_muiv/",
    "ucheba": "https://www.ucheba.ru/uz/5904/opinions",
    "zoon": "https://zoon.ru/msk/education/universitet_moskovskij_universitet_im_syu_vitte_vo_2-m_kozhuhovskom_proezde_12_str_1-5380/reviews/"
}

# === Playwright ===
BROWSER_HEADLESS = False  # Запуск без GUI
REQUEST_DELAY = 2  # Задержка между запросами (секунды)



def ensure_dirs():
    """Создаёт необходимые директории если их нет."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

