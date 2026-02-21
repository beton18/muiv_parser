# -*- coding: utf-8 -*-
"""
Модуль работы с SQLite базой данных.
Хранение обработанных записей для предотвращения дублирования.
"""

import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional
from dataclasses import dataclass


@dataclass
class Item:
    """Структура данных для записи."""
    id: str  # Уникальный идентификатор (hash)
    source: str  # Источник: yandex_zen, telegram, vk, maps, reviews
    url: str  # URL или идентификатор записи
    title: str  # Заголовок
    content: str  # Содержимое
    sentiment: Optional[str] = None  # positive/negative/neutral
    created_at: Optional[datetime] = None  # Дата создания записи
    processed_at: Optional[datetime] = None  # Дата обработки


class Storage:
    """
    Класс для работы с SQLite базой данных.
    Обеспечивает CRUD-операции и дедупликацию.
    """

    def __init__(self, db_path: Path):
        """
        Инициализация хранилища.
        
        Args:
            db_path: Путь к файлу базы данных
        """
        # Создание директории если не существует
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Создаёт подключение к БД."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Доступ к колонкам по имени
        return conn

    def _init_db(self):
        """Инициализация схемы базы данных."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS processed_items (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    url TEXT,
                    title TEXT,
                    content TEXT,
                    sentiment TEXT,
                    created_at DATETIME,
                    processed_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Индекс для быстрого поиска по источнику
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_source 
                ON processed_items(source)
            """)
            # Индекс для поиска по дате
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_processed_at 
                ON processed_items(processed_at)
            """)
            conn.commit()

    @staticmethod
    def generate_id(source: str, url: str) -> str:
        """
        Генерирует уникальный ID на основе источника и URL.
        
        Args:
            source: Название источника
            url: URL или уникальный идентификатор записи
            
        Returns:
            SHA256 хеш в виде строки
        """
        data = f"{source}:{url}"
        return hashlib.sha256(data.encode()).hexdigest()[:32]

    def exists(self, item_id: str) -> bool:
        """
        Проверяет существование записи в БД.
        
        Args:
            item_id: Уникальный идентификатор записи
            
        Returns:
            True если запись существует
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT 1 FROM processed_items WHERE id = ?", 
                (item_id,)
            )
            return cursor.fetchone() is not None

    def is_processed(self, source: str, url: str) -> bool:
        """
        Проверяет, была ли запись уже обработана.
        
        Args:
            source: Название источника
            url: URL записи
            
        Returns:
            True если уже обработана
        """
        item_id = self.generate_id(source, url)
        return self.exists(item_id)

    def save(self, item: Item) -> bool:
        """
        Сохраняет запись в БД.
        
        Args:
            item: Объект Item для сохранения
            
        Returns:
            True если сохранено успешно, False если дубликат
        """
        # Проверка на дубликат
        if self.exists(item.id):
            return False

        with self._get_connection() as conn:
            conn.execute("""
                INSERT INTO processed_items 
                (id, source, url, title, content, sentiment, created_at, processed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                item.id,
                item.source,
                item.url,
                item.title,
                item.content,
                item.sentiment,
                item.created_at,
                item.processed_at or datetime.now()
            ))
            conn.commit()
        return True

    def save_batch(self, items: list[Item]) -> int:
        """
        Сохраняет пакет записей, пропуская дубликаты.
        
        Args:
            items: Список объектов Item
            
        Returns:
            Количество успешно сохранённых записей
        """
        saved = 0
        for item in items:
            if self.save(item):
                saved += 1
        return saved

    def get_by_source(self, source: str, limit: int = 100) -> list[Item]:
        """
        Получает записи по источнику.
        
        Args:
            source: Название источника
            limit: Максимальное количество записей
            
        Returns:
            Список объектов Item
        """
        with self._get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM processed_items 
                WHERE source = ? 
                ORDER BY processed_at DESC 
                LIMIT ?
            """, (source, limit))
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def get_recent(self, hours: int = 24, limit: int = 100) -> list[Item]:
        """
        Получает недавние записи.
        
        Args:
            hours: За сколько часов получить записи
            limit: Максимальное количество записей
            
        Returns:
            Список объектов Item
        """
        with self._get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM processed_items 
                WHERE processed_at >= datetime('now', ?)
                ORDER BY processed_at DESC 
                LIMIT ?
            """, (f"-{hours} hours", limit))
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def get_unanalyzed(self, limit: int = 50) -> list[Item]:
        """
        Получает записи без sentiment-анализа.
        
        Args:
            limit: Максимальное количество записей
            
        Returns:
            Список объектов Item
        """
        with self._get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM processed_items 
                WHERE sentiment IS NULL 
                ORDER BY processed_at DESC 
                LIMIT ?
            """, (limit,))
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def update_sentiment(self, item_id: str, sentiment: str):
        """
        Обновляет sentiment записи.
        
        Args:
            item_id: ID записи
            sentiment: Значение sentiment (positive/negative/neutral)
        """
        with self._get_connection() as conn:
            conn.execute("""
                UPDATE processed_items 
                SET sentiment = ? 
                WHERE id = ?
            """, (sentiment, item_id))
            conn.commit()

    def get_stats(self) -> dict:
        """
        Возвращает статистику по базе данных.
        
        Returns:
            Словарь со статистикой
        """
        with self._get_connection() as conn:
            # Общее количество записей
            total = conn.execute(
                "SELECT COUNT(*) FROM processed_items"
            ).fetchone()[0]
            
            # По источникам
            by_source = {}
            cursor = conn.execute("""
                SELECT source, COUNT(*) as cnt 
                FROM processed_items 
                GROUP BY source
            """)
            for row in cursor.fetchall():
                by_source[row["source"]] = row["cnt"]
            
            # По sentiment
            by_sentiment = {}
            cursor = conn.execute("""
                SELECT sentiment, COUNT(*) as cnt 
                FROM processed_items 
                WHERE sentiment IS NOT NULL
                GROUP BY sentiment
            """)
            for row in cursor.fetchall():
                by_sentiment[row["sentiment"]] = row["cnt"]
            
            return {
                "total": total,
                "by_source": by_source,
                "by_sentiment": by_sentiment
            }

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> Item:
        """Конвертирует строку БД в объект Item."""
        return Item(
            id=row["id"],
            source=row["source"],
            url=row["url"],
            title=row["title"],
            content=row["content"],
            sentiment=row["sentiment"],
            created_at=row["created_at"],
            processed_at=row["processed_at"]
        )

