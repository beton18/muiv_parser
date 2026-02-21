# -*- coding: utf-8 -*-
"""
Коллектор отзывов с сайтов о вузах.
Динамически обрабатывает все сайты из REVIEW_SITES.
"""

import asyncio
import hashlib
import json
from playwright.async_api import async_playwright, Page

from db.storage import Item, Storage
from utils.logger import get_logger
from config import REVIEW_SITES, BROWSER_HEADLESS, REQUEST_DELAY, LOGS_DIR


# Селекторы для каждого сайта (без одинарных кавычек внутри!)
SITE_SELECTORS = {
    "yell": ".reviews__item-text > div, .reviews__item-content .reviews__item-text",
    "ros-obrazovanie": ".about_text .text p, .query .about_text p",
    "srp": ".reviewsListPositive > div, .reviewsListNegative > div, .reviewItem",
    "vuzopedia": ".sideContent > div, .review-text, .otz-text",
    "rubrikator": ".panel__comment-message > span, .panel__comment-content",
    "vuz.edunetwork": "section div p, .opinion-text, .review-content",
    "flamp": ".ugc-item__content p, article .review-text, .ugc-item p",
    "otzovik": ".review-body-wrap, .review-body, .item-right .review-body-wrap",
    "ucheba": ".cdIdOp, .opinion-text, .review-text, .GridColStyled p",
    "zoon": ".comment-item__body span, .comment-text, .js-comment-text span",
}


class ReviewSitesCollector:
    """Коллектор отзывов с образовательных порталов."""
    
    SOURCE_NAME = "review_sites"
    SCROLL_COUNT = 4
    SCROLL_DELAY = 1.5

    def __init__(self, storage: Storage):
        self.storage = storage
        self.log = get_logger(self.SOURCE_NAME, LOGS_DIR)

    @staticmethod
    def _text_hash(text: str) -> str:
        """Стабильный хеш текста."""
        return hashlib.md5(text.encode()).hexdigest()[:12]

    async def collect(self) -> list[Item]:
        """Собирает отзывы со всех сайтов из REVIEW_SITES."""
        items = []
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=BROWSER_HEADLESS)
            page = await browser.new_page()
            
            await page.set_extra_http_headers({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "ru-RU,ru;q=0.9"
            })
            
            try:
                for site_name, url in REVIEW_SITES.items():
                    self.log.info(f"fetch: {site_name}")
                    site_items = await self._fetch_site(page, site_name, url)
                    items.extend(site_items)
                    await asyncio.sleep(REQUEST_DELAY)
                    
            finally:
                await browser.close()
        
        saved = self.storage.save_batch(items)
        self.log.info(f"total: {len(items)} parsed, +{saved} saved")
        
        return items

    def _log_review(self, site: str, text: str):
        """Логирует первые 80 символов отзыва."""
        preview = text[:80].replace('\n', ' ')
        if len(text) > 80:
            preview += "..."
        self.log.info(f"[{site}] {preview}")

    async def _fetch_site(self, page: Page, site_name: str, url: str) -> list[Item]:
        """Универсальный парсер для любого сайта."""
        items = []
        collected_texts = set()
        new_count = 0
        
        # Получаем селектор для сайта или используем дефолтный
        selector = SITE_SELECTORS.get(site_name, "[class*='review'], [class*='comment'], [class*='text']")
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2)
            
            # Прокрутка и парсинг
            selector_json = json.dumps(selector)  # Экранируем для JS
            
            for i in range(self.SCROLL_COUNT):
                # Парсинг текущих отзывов
                reviews = await page.evaluate(f"""
                    () => {{
                        const reviews = [];
                        const selector = {selector_json};
                        
                        document.querySelectorAll(selector).forEach(el => {{
                            const text = el.textContent?.trim();
                            if (text && text.length > 20 && text.length < 5000) {{
                                reviews.push(text);
                            }}
                        }});
                        
                        return [...new Set(reviews)];
                    }}
                """)
                
                for text in reviews:
                    if text not in collected_texts:
                        collected_texts.add(text)
                        self._log_review(site_name, text)
                
                # Прокрутка
                await page.mouse.move(600, 400)
                await page.mouse.wheel(0, 600)
                await asyncio.sleep(self.SCROLL_DELAY)
            
            # Создание Item
            for text in collected_texts:
                review_url = f"{url}#r-{self._text_hash(text)}"
                
                if not self.storage.is_processed(self.SOURCE_NAME, review_url):
                    item_id = Storage.generate_id(self.SOURCE_NAME, review_url)
                    items.append(Item(
                        id=item_id,
                        source=f"{self.SOURCE_NAME}_{site_name}",
                        url=review_url,
                        title=site_name.capitalize(),
                        content=text
                    ))
                    new_count += 1
                    
        except Exception as e:
            self.log.warning(f"{site_name} err: {e}")
        
        self.log.info(f"{site_name}: {len(collected_texts)} parsed, +{new_count} new")
        return items
