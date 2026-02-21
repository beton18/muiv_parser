# MUIV Parser - система мониторинга упоминаний и отзывов МУИВ
Автоматический сбор отзывов с 13 источников (3 карты + 10 сайтов отзывов), AI-анализ тональности через OpenRouter, генерация аналитических отчётов. SQLite для хранения с дедупликацией.
## Требования
- Python 3.10+
- Chromium (устанавливается через Playwright)
## Установка
```bash
pip install -r requirements.txt
playwright install chromium
```
## Конфигурация
### .env
```
AI_API_KEY=
```
### config.py
| Параметр | Описание | Значение по умолчанию |
|----------|----------|----------------------|
| `AI_MODEL` | LLM-модель для анализа | `google/gemini-2.0-flash-lite-001` |
| `AI_BASE_URL` | Endpoint OpenRouter | `https://openrouter.ai/api/v1` |
| `BROWSER_HEADLESS` | Запуск браузера без GUI | `False` |
| `REQUEST_DELAY` | Задержка между запросами (сек) | `2` |

## CLI
```bash
python main.py --collect           # Сбор из всех источников
python main.py --collect-maps      # Только карты (Яндекс, 2ГИС, Google)
python main.py --collect-reviews   # Только сайты отзывов
python main.py --analyze           # AI-анализ тональности неразмеченных записей
python main.py --report            # Генерация аналитического отчёта
python main.py --stats             # Статистика БД
```
Флаги комбинируются: `python main.py --collect --analyze --report`
## Источники
### Карты (3)
Сбор через Playwright: переход на страницу отзывов, скроллинг (10 итераций), извлечение текстов через JS-селекторы.
| Сервис | Механизм скроллинга |
|--------|-------------------|
| Яндекс Карты | `div.scroll__container` + mouse wheel |
| 2ГИС | mouse wheel в центр страницы |
| Google Maps | контейнер `div.m6QErb` или PageDown |

### Сайты отзывов (10)
Универсальный парсер: для каждого сайта задан CSS-селектор в `SITE_SELECTORS` (`collectors/review_sites.py`). Прокрутка 4 итерации.
| Сайт | Селектор (ключевой) |
|------|-------------------|
| yell.ru | `.reviews__item-text` |
| ros-obrazovanie.ru | `.about_text .text p` |
| spr.ru | `.reviewsListPositive`, `.reviewsListNegative` |
| vuzopedia.ru | `.review-text`, `.otz-text` |
| rubrikator.org | `.panel__comment-message` |
| vuz.edunetwork.ru | `.opinion-text` |
| flamp.ru | `.ugc-item__content p` |
| otzovik.com | `.review-body-wrap` |
| ucheba.ru | `.cdIdOp`, `.opinion-text` |
| zoon.ru | `.comment-item__body span` |
## Архитектура
```
muiv_parser/
├── main.py                  # CLI: argparse, оркестрация коллекторов
├── config.py                # Пути, API-ключи, URL источников, настройки
├── collectors/
│   ├── maps.py              # MapsCollector: Яндекс, 2ГИС, Google Maps
│   └── review_sites.py      # ReviewSitesCollector: 10 сайтов отзывов
├── ai/
│   └── analyzer.py          # AIAnalyzer: sentiment-анализ, генерация отчётов через LLM
├── db/
│   └── storage.py           # Storage: SQLite CRUD, дедупликация, статистика
└── utils/
    └── logger.py            # Компактный логгер (консоль + файл по дням)
```
## База данных
SQLite: `data/monitor.db`. Создаётся автоматически при первом запуске.
### Схема
```sql
CREATE TABLE processed_items (
    id TEXT PRIMARY KEY,          -- SHA256(source:url)[:32]
    source TEXT NOT NULL,         -- Источник (maps_yandex, review_sites_yell, ...)
    url TEXT,                     -- URL или идентификатор отзыва
    title TEXT,                   -- Заголовок
    content TEXT,                 -- Текст отзыва
    sentiment TEXT,               -- positive / negative / neutral (заполняется AI)
    created_at DATETIME,          -- Дата публикации отзыва
    processed_at DATETIME         -- Дата сбора
);
```
Индексы: `idx_source` (по источнику), `idx_processed_at` (по дате обработки).
### Дедупликация
4 уровня защиты от дублей:
1. **PRIMARY KEY** на `id` (уровень БД)
2. **`exists()`** -- проверка перед INSERT в методе `save()` (уровень приложения)
3. **`is_processed()`** -- проверка перед созданием Item в коллекторах
4. **`set()`** -- in-memory дедупликация текстов в рамках одного запуска парсера
ID = `SHA256(source:url)[:32]`. URL отзыва формируется как `base_url#r-MD5(text)[:12]`.
### Прямой доступ
```bash
python main.py --stats
sqlite3 data/monitor.db "SELECT source, COUNT(*) FROM processed_items GROUP BY source"
```
## AI-анализ
Использует OpenRouter API (совместимый с OpenAI SDK). Модель: `gemini-2.0-flash-lite-001`.
### Sentiment-анализ
Определяет тональность каждого отзыва: `positive`, `negative`, `neutral`. Обрабатывает только записи с `sentiment IS NULL`. Температура 0.3 для консистентности.
### Генерация отчётов
Формирует аналитический отчёт по данным за последние 24 часа:
- Резюме
- Ключевые упоминания (позитив/негатив)
- Активные источники
- Рекомендации при наличии негатива
При отсутствии API-ключа генерируется fallback-отчёт (статистика без LLM). Отчёты сохраняются в `reports/`.
## Логирование
Формат: `HH:MM:SS | I/W/E | module | message`. Вывод в консоль + файл по дням (`logs/YYYY-MM-DD.log`).
