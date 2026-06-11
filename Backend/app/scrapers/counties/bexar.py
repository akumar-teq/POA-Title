"""
Bexar County scraper — https://bexar.tx.publicsearch.us
Uses Tyler Technologies PublicSearch portal (same base as several TX counties).
"""
from __future__ import annotations

from playwright.async_api import Page
from loguru import logger

from app.scrapers.base import BaseScraper, ScraperResult, ScrapedDocument
from app.scrapers.storage import upload_document


class BexarScraper(BaseScraper):

    county_name = "Bexar"
    base_url    = "https://bexar.tx.publicsearch.us"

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

        # ── Select "Official Public Records" search type ──────────────────
        try:
            await page.click("text=Official Public Records", timeout=5000)
            await self._human_delay()
        except Exception:
            pass

        # ── Enter grantor name ────────────────────────────────────────────
        try:
            await page.fill('input[placeholder*="Name"], input[name*="name"], #grantor', owner_name)
        except Exception:
            await page.fill('input[type="text"]:first-of-type', owner_name)

        await self._human_delay()

        # ── Filter: Deed of Trust + Warranty Deed only ────────────────────
        for doc_type_label in ["Deed of Trust", "Warranty Deed"]:
            try:
                checkbox = page.locator(f'label:has-text("{doc_type_label}") input')
                if await checkbox.count() > 0:
                    await checkbox.first.check()
            except Exception:
                pass

        # ── Submit search ─────────────────────────────────────────────────
        await page.keyboard.press("Enter")
        await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
        await self._human_delay()

        # ── Check for no results ──────────────────────────────────────────
        page_text = await page.inner_text("body")
        if any(x in page_text.lower() for x in ["no results", "no records found", "0 results"]):
            logger.info(f"[Bexar] No records found | ref={reference_id}")
            return ScraperResult(
                county=self.county_name,
                reference_id=reference_id,
                success=True,
                no_records_found=True,
            )

        # ── Download each result ──────────────────────────────────────────
        rows = page.locator("table tbody tr, .result-row, [data-testid='result-row']")
        count = await rows.count()
        logger.info(f"[Bexar] Found {count} records | ref={reference_id}")

        for i in range(min(count, 10)):
            try:
                row = rows.nth(i)
                row_text = await row.inner_text()

                doc_type = "DOT" if "deed of trust" in row_text.lower() else "DEED"
                local_path = self._doc_path(reference_id, doc_type, i)

                # Click to open document detail
                async with page.expect_download() as dl_info:
                    await row.click()
                    await self._human_delay(300, 800)
                    # Look for PDF download button
                    try:
                        await page.click("text=Download, text=PDF, [aria-label*='download']", timeout=5000)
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
                logger.info(f"[Bexar] Downloaded {doc_type} #{i+1} | ref={reference_id}")
                await page.go_back()
                await self._human_delay()

            except Exception as e:
                logger.warning(f"[Bexar] Row {i} download failed: {e}")
                continue

        return ScraperResult(
            county=self.county_name,
            reference_id=reference_id,
            success=True,
            documents=documents,
        )
