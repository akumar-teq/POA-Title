"""
Dallas County scraper — https://dallas.tx.publicsearch.us
Tyler Technologies PublicSearch portal.
"""
from __future__ import annotations

from playwright.async_api import Page
from loguru import logger

from app.scrapers.base import BaseScraper, ScraperResult, ScrapedDocument
from app.scrapers.storage import upload_document


class DallasScraper(BaseScraper):

    county_name = "Dallas"
    base_url    = "https://dallas.tx.publicsearch.us"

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

        # ── Enter grantor name ────────────────────────────────────────────
        try:
            await page.fill('input[placeholder*="Name"], input[id*="name"], #grantor-name', owner_name)
        except Exception:
            name_inputs = page.locator('input[type="text"]')
            await name_inputs.first.fill(owner_name)

        await self._human_delay()

        # ── Set date range (last 30 years) ────────────────────────────────
        try:
            await page.fill('input[placeholder*="Start Date"], #startDate', "01/01/1990")
            await page.fill('input[placeholder*="End Date"], #endDate', "12/31/2099")
        except Exception:
            pass

        # ── Submit ────────────────────────────────────────────────────────
        try:
            await page.click('button[type="submit"], button:has-text("Search")', timeout=5000)
        except Exception:
            await page.keyboard.press("Enter")

        await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
        await self._human_delay()

        # ── Check no results ──────────────────────────────────────────────
        page_text = await page.inner_text("body")
        if any(x in page_text.lower() for x in ["no results", "no records", "0 results"]):
            return ScraperResult(
                county=self.county_name,
                reference_id=reference_id,
                success=True,
                no_records_found=True,
            )

        # ── Download results ──────────────────────────────────────────────
        rows = page.locator("table tbody tr, .search-result-item")
        count = await rows.count()
        logger.info(f"[Dallas] Found {count} records | ref={reference_id}")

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
                        await page.click("text=View Document, text=Download PDF", timeout=5000)
                    except Exception:
                        pass

                download = await dl_info.value
                await download.save_as(local_path)
                s3_key = upload_document(local_path, self.county_name, reference_id, doc_type)

                documents.append(ScrapedDocument(
                    county=self.county_name,
                    doc_type=doc_type,
                    local_path=local_path,
                    s3_path=s3_key,
                ))
                await page.go_back()
                await self._human_delay()

            except Exception as e:
                logger.warning(f"[Dallas] Row {i} failed: {e}")
                continue

        return ScraperResult(
            county=self.county_name,
            reference_id=reference_id,
            success=True,
            documents=documents,
        )
