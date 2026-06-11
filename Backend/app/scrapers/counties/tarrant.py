"""
Tarrant County scraper — https://tarrant.tx.publicsearch.us
Tyler Technologies PublicSearch portal. (Fort Worth metro)
"""
from __future__ import annotations

from playwright.async_api import Page
from loguru import logger

from app.scrapers.base import BaseScraper, ScraperResult, ScrapedDocument
from app.scrapers.storage import upload_document


class TarrantScraper(BaseScraper):

    county_name = "Tarrant"
    base_url    = "https://tarrant.tx.publicsearch.us"

    async def search_and_download(
        self,
        page: Page,
        owner_name: str,
        property_address: str,
        reference_id: str,
    ) -> ScraperResult:

        documents: list[ScrapedDocument] = []

        await page.goto(self.base_url, timeout=self.timeout_ms)
        await self._human_delay()

        try:
            await page.click("text=Official Public Records", timeout=5000)
            await self._human_delay()
        except Exception:
            pass

        try:
            await page.fill('input[placeholder*="Name"], #grantor, input[name*="grantor"]', owner_name)
        except Exception:
            await page.locator('input[type="text"]').first.fill(owner_name)

        await self._human_delay()

        for label in ["Deed of Trust", "Warranty Deed"]:
            try:
                cb = page.locator(f'label:has-text("{label}") input')
                if await cb.count() > 0:
                    await cb.first.check()
            except Exception:
                pass

        try:
            await page.click('button[type="submit"], button:has-text("Search")', timeout=5000)
        except Exception:
            await page.keyboard.press("Enter")

        await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
        await self._human_delay()

        page_text = await page.inner_text("body")
        if any(x in page_text.lower() for x in ["no results", "no records", "0 results"]):
            return ScraperResult(
                county=self.county_name, reference_id=reference_id,
                success=True, no_records_found=True,
            )

        rows = page.locator("table tbody tr, .result-row")
        count = await rows.count()
        logger.info(f"[Tarrant] Found {count} records | ref={reference_id}")

        for i in range(min(count, 10)):
            try:
                row = rows.nth(i)
                row_text = await row.inner_text()
                doc_type = "DOT" if "deed of trust" in row_text.lower() else "DEED"
                local_path = self._doc_path(reference_id, doc_type, i)

                async with page.expect_download() as dl_info:
                    await row.click()
                    await self._human_delay(300, 800)
                    try:
                        await page.click("text=Download, text=PDF", timeout=5000)
                    except Exception:
                        pass

                download = await dl_info.value
                await download.save_as(local_path)
                s3_key = upload_document(local_path, self.county_name, reference_id, doc_type)
                documents.append(ScrapedDocument(
                    county=self.county_name, doc_type=doc_type,
                    local_path=local_path, s3_path=s3_key,
                ))
                await page.go_back()
                await self._human_delay()

            except Exception as e:
                logger.warning(f"[Tarrant] Row {i} failed: {e}")
                continue

        return ScraperResult(
            county=self.county_name, reference_id=reference_id,
            success=True, documents=documents,
        )
