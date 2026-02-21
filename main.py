# -*- coding: utf-8 -*-
"""
Главный модуль системы мониторинга упоминаний вуза.
Точка входа: CLI и оркестрация коллекторов.

Использование:
    python main.py --collect          # Сбор из всех источников
    python main.py --collect-maps     # Только карты
    python main.py --collect-reviews  # Только сайты отзывов
    python main.py --analyze          # AI-анализ
    python main.py --report           # Генерация отчёта
    python main.py --stats            # Статистика
"""

import argparse
import asyncio
import sys
# Инициализация директорий
from config import ensure_dirs, DB_PATH, LOGS_DIR
ensure_dirs()

from db.storage import Storage
from ai.analyzer import AIAnalyzer
from utils.logger import get_logger

# Коллекторы
from collectors.maps import MapsCollector
from collectors.review_sites import ReviewSitesCollector


log = get_logger("main", LOGS_DIR)

# === Категории коллекторов ===
COLLECTORS_MAPS = [MapsCollector]
COLLECTORS_REVIEWS = [ReviewSitesCollector]
COLLECTORS_ALL = COLLECTORS_MAPS + COLLECTORS_REVIEWS


async def run_collector(collector_class, storage: Storage):
    """Запускает один коллектор."""
    collector = collector_class(storage)
    try:
        await collector.collect()
    except Exception as e:
        log.warning(f"{collector_class.__name__} err: {e}")
    finally:
        if hasattr(collector, "close"):
            await collector.close()


async def run_collectors(collectors: list, storage: Storage, label: str):
    """Запускает список коллекторов."""
    log.info(f"=== {label} ===")
    for collector_class in collectors:
        await run_collector(collector_class, storage)
    log.info(f"=== {label} DONE ===")


async def collect_all(storage: Storage):
    """Запускает все коллекторы."""
    await run_collectors(COLLECTORS_ALL, storage, "COLLECT ALL")


async def collect_maps(storage: Storage):
    """Запускает коллекторы карт."""
    await run_collectors(COLLECTORS_MAPS, storage, "COLLECT MAPS")


async def collect_reviews(storage: Storage):
    """Запускает коллекторы сайтов отзывов."""
    await run_collectors(COLLECTORS_REVIEWS, storage, "COLLECT REVIEWS")


def analyze(storage: Storage):
    """AI-анализ неразмеченных записей."""
    log.info("=== ANALYSIS ===")
    analyzer = AIAnalyzer(storage)
    count = analyzer.analyze_unprocessed()
    log.info(f"=== ANALYSIS DONE: {count} ===")


def generate_report(storage: Storage) -> str:
    """Генерирует и сохраняет отчёт."""
    log.info("=== REPORT ===")
    analyzer = AIAnalyzer(storage)
    report = analyzer.generate_report()
    filepath = analyzer.save_report(report)
    
    print("\n" + "=" * 50)
    print(report)
    print("=" * 50 + "\n")
    
    log.info(f"=== REPORT SAVED: {filepath} ===")
    return filepath


def show_stats(storage: Storage):
    """Показывает статистику БД."""
    stats = storage.get_stats()
    
    print("\n=== СТАТИСТИКА ===")
    print(f"Всего записей: {stats['total']}")
    print("\nПо источникам:")
    for source, count in stats["by_source"].items():
        print(f"  {source}: {count}")
    print("\nПо тональности:")
    for sentiment, count in stats["by_sentiment"].items():
        print(f"  {sentiment}: {count}")
    print()


def main():
    """Главная функция с парсингом аргументов."""
    parser = argparse.ArgumentParser(
        description="Система мониторинга упоминаний вуза"
    )
    
    parser.add_argument(
        "--collect", "-c",
        action="store_true",
        help="Сбор из всех источников"
    )
    
    parser.add_argument(
        "--collect-maps",
        action="store_true",
        help="Сбор с карт (Яндекс, 2ГИС, Google)"
    )
    
    parser.add_argument(
        "--collect-reviews",
        action="store_true",
        help="Сбор с сайтов отзывов"
    )
    
    parser.add_argument(
        "--analyze", "-a",
        action="store_true",
        help="AI-анализ"
    )
    
    parser.add_argument(
        "--report", "-r",
        action="store_true",
        help="Генерация отчёта"
    )
    
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Показать статистику"
    )
    
    args = parser.parse_args()
    
    # Если не указаны аргументы — показать помощь
    if not any([
        args.collect, args.collect_maps, args.collect_reviews,
        args.analyze, args.report, args.stats
    ]):
        parser.print_help()
        sys.exit(0)
    
    storage = Storage(DB_PATH)
    
    if args.stats:
        show_stats(storage)
    
    if args.collect:
        asyncio.run(collect_all(storage))
    
    if args.collect_maps:
        asyncio.run(collect_maps(storage))
    
    if args.collect_reviews:
        asyncio.run(collect_reviews(storage))
    
    if args.analyze:
        analyze(storage)
    
    if args.report:
        generate_report(storage)


if __name__ == "__main__":
    main()
