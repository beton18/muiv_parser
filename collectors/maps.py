# -*- coding: utf-8 -*-
"""
Коллектор отзывов с карт.
Парсит отзывы с Яндекс Карт, 2ГИС и Google Maps через Playwright.
"""

import asyncio
import hashlib
from playwright.async_api import async_playwright, Page

from db.storage import Item, Storage
from utils.logger import get_logger
from config import MAPS_URLS, BROWSER_HEADLESS, REQUEST_DELAY, LOGS_DIR


class MapsCollector:
    """Коллектор отзывов с картографических сервисов."""
    
    SOURCE_NAME = "maps"
    SCROLL_COUNT = 10
    SCROLL_DELAY = 2.0

    def __init__(self, storage: Storage):
        self.storage = storage
        self.log = get_logger(self.SOURCE_NAME, LOGS_DIR)

    @staticmethod
    def _text_hash(text: str) -> str:
        """Стабильный хеш текста (не зависит от PYTHONHASHSEED)."""
        return hashlib.md5(text.encode()).hexdigest()[:12]

    async def collect(self) -> list[Item]:
        """Собирает отзывы со всех настроенных карт."""
        items = []
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=BROWSER_HEADLESS)
            page = await browser.new_page()
            
            await page.set_extra_http_headers({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
            })
            
            try:
                if MAPS_URLS.get("yandex"):
                    self.log.info("fetch: yandex")
                    yandex_items = await self._fetch_yandex(page)
                    items.extend(yandex_items)
                    await asyncio.sleep(REQUEST_DELAY)
                
                if MAPS_URLS.get("2gis"):
                    self.log.info("fetch: 2gis")
                    gis_items = await self._fetch_2gis(page)
                    items.extend(gis_items)
                    await asyncio.sleep(REQUEST_DELAY)
                
                if MAPS_URLS.get("google"):
                    self.log.info("fetch: google")
                    google_items = await self._fetch_google(page)
                    items.extend(google_items)
                    
            finally:
                await browser.close()
        
        # Сохранение и подсчёт реально новых
        saved = self.storage.save_batch(items)
        self.log.info(f"total: {len(items)} parsed, +{saved} saved")
        
        return items

    def _log_review(self, source: str, text: str):
        """Логирует первые 80 символов отзыва."""
        preview = text[:80].replace('\n', ' ')
        if len(text) > 80:
            preview += "..."
        self.log.info(f"[{source}] {preview}")

    async def _fetch_yandex(self, page: Page) -> list[Item]:
        """Парсит отзывы с Яндекс Карт."""
        items = []
        url = MAPS_URLS["yandex"]
        collected_texts = set()
        new_count = 0
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)
            
            scroll_selector = 'div.scroll__container'
            try:
                await page.wait_for_selector(scroll_selector, timeout=10000)
            except:
                scroll_selector = 'div.scroll'
            
            for i in range(self.SCROLL_COUNT):
                reviews = await page.evaluate("""
                    () => {
                        const reviews = [];
                        const selectors = [
                            '.business-review-view__body-text',
                            '.business-review-view__body span span',
                            '[itemprop="reviewBody"]'
                        ];
                        
                        for (const sel of selectors) {
                            document.querySelectorAll(sel).forEach(el => {
                                const text = el.textContent?.trim();
                                if (text && text.length > 15) {
                                    reviews.push(text);
                                }
                            });
                        }
                        return [...new Set(reviews)];
                    }
                """)
                
                for text in reviews:
                    if text not in collected_texts:
                        collected_texts.add(text)
                        self._log_review("yandex", text)
                
                container = await page.query_selector(scroll_selector)
                if container:
                    box = await container.bounding_box()
                    if box:
                        await page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2)
                        await page.mouse.wheel(0, 500)
                
                await asyncio.sleep(self.SCROLL_DELAY)
            
            # Создание Item и подсчёт новых
            for text in collected_texts:
                review_url = f"{url}#r-{self._text_hash(text)}"
                
                if not self.storage.is_processed(self.SOURCE_NAME, review_url):
                    item_id = Storage.generate_id(self.SOURCE_NAME, review_url)
                    items.append(Item(
                        id=item_id,
                        source=self.SOURCE_NAME + "_yandex",
                        url=review_url,
                        title="Yandex Maps",
                        content=text
                    ))
                    new_count += 1
                    
        except Exception as e:
            self.log.warning(f"yandex err: {e}")
        
        self.log.info(f"yandex: {len(collected_texts)} parsed, +{new_count} new")
        return items

    async def _fetch_2gis(self, page: Page) -> list[Item]:
        """Парсит отзывы с 2ГИС."""
        items = []
        url = MAPS_URLS["2gis"]
        collected_texts = set()
        new_count = 0
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(5)
            
            for i in range(self.SCROLL_COUNT):
                reviews = await page.evaluate("""
                    () => {
                        const reviews = [];
                        const selectors = [
                            '[class*="_49x36f"]',
                            '[class*="review"] a',
                            '[class*="_fjltwx"] a',
                            '[class*="text"]'
                        ];
                        
                        for (const sel of selectors) {
                            document.querySelectorAll(sel).forEach(el => {
                                const text = el.textContent?.trim();
                                if (text && text.length > 20 && text.length < 5000) {
                                    if (!text.includes('Ещё') && !text.includes('отзыв')) {
                                        reviews.push(text);
                                    }
                                }
                            });
                        }
                        return [...new Set(reviews)];
                    }
                """)
                
                for text in reviews:
                    if text not in collected_texts:
                        collected_texts.add(text)
                        self._log_review("2gis", text)
                
                await page.mouse.move(600, 400)
                await page.mouse.wheel(0, 600)
                
                await asyncio.sleep(self.SCROLL_DELAY)
            
            for text in collected_texts:
                review_url = f"{url}#r-{self._text_hash(text)}"
                
                if not self.storage.is_processed(self.SOURCE_NAME, review_url):
                    item_id = Storage.generate_id(self.SOURCE_NAME, review_url)
                    items.append(Item(
                        id=item_id,
                        source=self.SOURCE_NAME + "_2gis",
                        url=review_url,
                        title="2GIS",
                        content=text
                    ))
                    new_count += 1
                    
        except Exception as e:
            self.log.warning(f"2gis err: {e}")
        
        self.log.info(f"2gis: {len(collected_texts)} parsed, +{new_count} new")
        return items

    async def _fetch_google(self, page: Page) -> list[Item]:
        """Парсит отзывы с Google Maps."""
        items = []
        url = MAPS_URLS["google"]
        collected_texts = set()
        new_count = 0
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(4)
            
            try:
                reviews_tab = await page.query_selector(
                    'button[aria-label*="Отзывы"], button[aria-label*="Reviews"], '
                    'button[data-tab-index="1"]'
                )
                if reviews_tab:
                    await reviews_tab.click()
                    await asyncio.sleep(2)
            except:
                pass
            
            try:
                await page.wait_for_selector('span.wiI7pd', timeout=10000)
            except:
                self.log.warning("google: no reviews found")
                return items
            
            scroll_container = await page.query_selector(
                'div.m6QErb.DxyBCb.kA9KIf.dS8AEf, '
                'div[role="main"] div.m6QErb, '
                'div.section-scrollbox'
            )
            
            for i in range(self.SCROLL_COUNT):
                reviews = await page.evaluate("""
                    () => {
                        const reviews = [];
                        document.querySelectorAll('span.wiI7pd').forEach(el => {
                            const text = el.textContent?.trim();
                            if (text && text.length > 10) {
                                reviews.push(text);
                            }
                        });
                        return [...new Set(reviews)];
                    }
                """)
                
                for text in reviews:
                    if text not in collected_texts:
                        collected_texts.add(text)
                        self._log_review("google", text)
                
                if scroll_container:
                    box = await scroll_container.bounding_box()
                    if box:
                        await page.mouse.move(box['x'] + box['width']/2, box['y'] + box['height']/2)
                        await page.mouse.wheel(0, 600)
                else:
                    await page.keyboard.press('PageDown')
                
                await asyncio.sleep(self.SCROLL_DELAY)
            
            for text in collected_texts:
                review_url = f"{url}#r-{self._text_hash(text)}"
                
                if not self.storage.is_processed(self.SOURCE_NAME, review_url):
                    item_id = Storage.generate_id(self.SOURCE_NAME, review_url)
                    items.append(Item(
                        id=item_id,
                        source=self.SOURCE_NAME + "_google",
                        url=review_url,
                        title="Google Maps",
                        content=text
                    ))
                    new_count += 1
                    
        except Exception as e:
            self.log.warning(f"google err: {e}")
        
        self.log.info(f"google: {len(collected_texts)} parsed, +{new_count} new")
        return items
