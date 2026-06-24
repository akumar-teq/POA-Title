"""
Abstract base scraper — all county scrapers extend this class.
Uses Playwright headless Chromium with anti-detection headers.
"""
from __future__ import annotations

import asyncio
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError as PWTimeout
from loguru import logger


@dataclass
class ScrapedDocument:
    county: str
    doc_type: str                  # "DEED" or "DOT" (deed of trust)
    grantor: str = ""
    grantee: str = ""
    recording_date: str = ""
    instrument_number: str = ""
    local_path: str = ""           # temp local path before S3 upload
    s3_path: str = ""              # set after upload


@dataclass
class ScraperResult:
    county: str
    reference_id: str
    success: bool
    documents: list[ScrapedDocument] = field(default_factory=list)
    error: str = ""
    no_records_found: bool = False


# ── Anti-detection browser args ───────────────────────────────────────────────

BROWSER_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
]

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
]


class BaseScraper(ABC):
    """
    Abstract base for all Texas county scrapers.
    Subclasses implement: search_and_download()
    """

    county_name: str = ""
    base_url: str = ""
    timeout_ms: int = 30_000

    def __init__(self, download_dir: str = "/tmp/poa_downloads"):
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)

    # ── Public entry point ────────────────────────────────────────────────────

    async def scrape(
        self,
        owner_name: str,
        property_address: str,
        reference_id: str,
        max_retries: int = 3,
    ) -> ScraperResult:
        """Run the scrape with retries. Returns ScraperResult."""
        last_error = ""
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(
                    f"[{self.county_name}] Scraping | ref={reference_id} "
                    f"| owner={owner_name} | attempt={attempt}"
                )
                result = await self._run_with_browser(owner_name, property_address, reference_id)
                if result.success or result.no_records_found:
                    return result
                last_error = result.error
            except Exception as e:
                last_error = str(e)
                logger.warning(f"[{self.county_name}] Attempt {attempt} failed: {e}")
                if attempt < max_retries:
                    await asyncio.sleep(2 ** attempt)

        return ScraperResult(
            county=self.county_name,
            reference_id=reference_id,
            success=False,
            error=last_error,
        )

    # ── Browser management ────────────────────────────────────────────────────

    async def _run_with_browser(
        self,
        owner_name: str,
        property_address: str,
        reference_id: str,
    ) -> ScraperResult:
        async with async_playwright() as pw:
            browser: Browser = await pw.chromium.launch(
                headless=True,
                args=BROWSER_ARGS,
            )
            context: BrowserContext = await browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                viewport={"width": 1366, "height": 768},
                accept_downloads=True,
                # 3x pixel density — county portals that require screenshot-based
                # document capture (no native download) need this for OCR to
                # produce usable text; default 1x density is too blurry.
                device_scale_factor=3,
            )
            # Remove automation flag
            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            page: Page = await context.new_page()
            try:
                result = await self.search_and_download(
                    page, owner_name, property_address, reference_id
                )
                return result
            except PWTimeout as e:
                await self._screenshot(page, reference_id, "timeout")
                raise RuntimeError(f"Page timeout: {e}") from e
            except Exception as e:
                await self._screenshot(page, reference_id, "error")
                raise
            finally:
                await browser.close()

    async def _screenshot(self, page: Page, reference_id: str, label: str) -> None:
        """Save a screenshot for debugging when something goes wrong."""
        try:
            path = self.download_dir / f"{self.county_name}_{reference_id}_{label}.png"
            await page.screenshot(path=str(path))
            logger.debug(f"[{self.county_name}] Screenshot saved: {path}")
        except Exception:
            pass

    # ── Helpers for subclasses ────────────────────────────────────────────────

    def _doc_path(self, reference_id: str, doc_type: str, index: int = 0) -> str:
        """Build a local file path for a downloaded PDF."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self.county_name}_{reference_id}_{doc_type}_{index}_{ts}.pdf"
        return str(self.download_dir / filename)

    async def _human_delay(self, min_ms: int = 500, max_ms: int = 1500) -> None:
        """Random delay to avoid bot detection."""
        await asyncio.sleep(random.randint(min_ms, max_ms) / 1000)

    # ── Abstract — subclasses implement ──────────────────────────────────────

    @abstractmethod
    async def search_and_download(
        self,
        page: Page,
        owner_name: str,
        property_address: str,
        reference_id: str,
    ) -> ScraperResult:
        """
        Navigate the county portal, search for the property, and download
        all matching Deed and Deed of Trust PDFs.
        """
        ...
