# -*- coding: utf-8 -*-
"""
AI-анализатор на базе OpenRouter.
Выполняет sentiment-анализ и генерирует отчёты.
"""

import json
from datetime import datetime
from typing import Optional
from openai import OpenAI

from db.storage import Item, Storage
from utils.logger import get_logger
from config import AI_API_KEY, AI_MODEL, AI_BASE_URL, REPORTS_DIR, LOGS_DIR


class AIAnalyzer:
    """
    Анализатор на базе LLM через OpenRouter.
    Функции: sentiment-анализ, суммаризация, генерация отчётов.
    """

    def __init__(self, storage: Storage):
        """
        Инициализация анализатора.
        
        Args:
            storage: Объект Storage для работы с БД
        """
        self.storage = storage
        self.log = get_logger("ai_analyzer", LOGS_DIR)
        self.client = None
        
        if AI_API_KEY:
            self.client = OpenAI(
                api_key=AI_API_KEY,
                base_url=AI_BASE_URL
            )

    def _call_llm(self, prompt: str, max_tokens: int = 1000) -> Optional[str]:
        """
        Выполняет запрос к LLM.
        
        Args:
            prompt: Текст промпта
            max_tokens: Максимум токенов в ответе
            
        Returns:
            Ответ модели или None при ошибке
        """
        if not self.client:
            self.log.warning("API key not set")
            return None
        
        try:
            response = self.client.chat.completions.create(
                model=AI_MODEL,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=max_tokens,
                temperature=0.3  # Низкая температура для консистентности
            )
            return response.choices[0].message.content
        except Exception as e:
            self.log.warning(f"LLM err: {e}")
            return None

    def analyze_sentiment(self, text: str) -> str:
        """
        Определяет sentiment текста.
        
        Args:
            text: Текст для анализа
            
        Returns:
            positive/negative/neutral
        """
        prompt = f"""Определи тональность следующего текста об университете.
Ответь ТОЛЬКО одним словом: positive, negative или neutral.

Текст: {text[:500]}"""

        result = self._call_llm(prompt, max_tokens=10)
        
        if result:
            result = result.strip().lower()
            if result in ["positive", "negative", "neutral"]:
                return result
        
        return "neutral"

    def analyze_batch(self, items: list[Item]) -> int:
        """
        Выполняет sentiment-анализ для списка записей.
        
        Args:
            items: Список Item без sentiment
            
        Returns:
            Количество проанализированных записей
        """
        analyzed = 0
        
        for item in items:
            if item.sentiment:
                continue
            
            sentiment = self.analyze_sentiment(item.content)
            self.storage.update_sentiment(item.id, sentiment)
            analyzed += 1
        
        if analyzed:
            self.log.info(f"analyzed: {analyzed}")
        
        return analyzed

    def analyze_unprocessed(self, limit: int = 50) -> int:
        """
        Анализирует записи без sentiment.
        
        Args:
            limit: Максимум записей для анализа
            
        Returns:
            Количество проанализированных
        """
        items = self.storage.get_unanalyzed(limit)
        return self.analyze_batch(items)

    def generate_report(self, hours: int = 24) -> str:
        """
        Генерирует отчёт по собранным данным.
        
        Args:
            hours: За какой период генерировать отчёт
            
        Returns:
            Текст отчёта
        """
        # Получение данных
        items = self.storage.get_recent(hours=hours, limit=500)
        stats = self.storage.get_stats()
        
        if not items:
            return "Нет данных за указанный период."
        
        # Группировка по источникам
        by_source = {}
        for item in items:
            source = item.source
            if source not in by_source:
                by_source[source] = []
            by_source[source].append(item)
        
        # Формирование контекста для LLM
        context_parts = []
        for source, source_items in by_source.items():
            context_parts.append(f"\n=== {source.upper()} ({len(source_items)} записей) ===")
            for item in source_items[:10]:  # Ограничение для контекста
                sentiment_mark = ""
                if item.sentiment == "positive":
                    sentiment_mark = "[+]"
                elif item.sentiment == "negative":
                    sentiment_mark = "[-]"
                context_parts.append(f"{sentiment_mark} {item.title}")
                if item.content and item.content != item.title:
                    context_parts.append(f"   {item.content[:200]}...")
        
        context = "\n".join(context_parts)
        
        # Генерация отчёта через LLM
        prompt = f"""Сформируй краткий аналитический отчёт о мониторинге упоминаний университета.

Статистика:
- Всего записей в базе: {stats['total']}
- По источникам: {json.dumps(stats['by_source'], ensure_ascii=False)}
- По тональности: {json.dumps(stats['by_sentiment'], ensure_ascii=False)}

Данные за последние {hours} часов:
{context}

Требования к отчёту:
1. Краткое резюме (2-3 предложения)
2. Ключевые упоминания (положительные и отрицательные)
3. Источники с наибольшей активностью
4. Рекомендации (если есть негатив)

Формат: структурированный текст, без markdown."""

        report = self._call_llm(prompt, max_tokens=2000)
        
        if not report:
            # Fallback: простой отчёт без LLM
            report = self._generate_simple_report(items, stats, hours)
        
        return report

    def _generate_simple_report(
        self, 
        items: list[Item], 
        stats: dict, 
        hours: int
    ) -> str:
        """
        Генерирует простой отчёт без LLM.
        
        Args:
            items: Список записей
            stats: Статистика
            hours: Период
            
        Returns:
            Текст отчёта
        """
        lines = [
            f"ОТЧЁТ О МОНИТОРИНГЕ",
            f"Период: последние {hours} часов",
            f"Дата: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            "СТАТИСТИКА:",
            f"- Всего записей: {stats['total']}",
            f"- По источникам: {stats['by_source']}",
            f"- По тональности: {stats['by_sentiment']}",
            "",
            f"ПОСЛЕДНИЕ ЗАПИСИ ({len(items)}):",
        ]
        
        for item in items[:20]:
            sentiment = f"[{item.sentiment}]" if item.sentiment else ""
            lines.append(f"- {sentiment} {item.source}: {item.title}")
        
        return "\n".join(lines)

    def save_report(self, report: str, filename: str = None) -> str:
        """
        Сохраняет отчёт в файл.
        
        Args:
            report: Текст отчёта
            filename: Имя файла (опционально)
            
        Returns:
            Путь к сохранённому файлу
        """
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        
        if not filename:
            filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        
        filepath = REPORTS_DIR / filename
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(report)
        
        self.log.info(f"saved: {filepath}")
        return str(filepath)

