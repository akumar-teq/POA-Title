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

    @staticmethod
    def _street_address(property_address: str) -> str:
        """Street number + name only, e.g. '11411 Anaqua Springs' from the full address."""
        return property_address.split(",")[0].strip().upper()

    async def search_and_download(
        self,
        page: Page,
        owner_name: str,
        property_address: str,
        reference_id: str,
    ) -> ScraperResult:

        documents: list[ScrapedDocument] = []
        street_address = self._street_address(property_address)

        await page.goto(self.base_url, timeout=self.timeout_ms)
        await self._human_delay()

        # ── Enter property address in the unified quick-search box ───────
        # NOTE: this portal does loose/partial matching on the search term —
        # a house-number-only or short search can pull in unrelated nearby
        # properties (e.g. same house number on a different street in the
        # same subdivision). Rows are filtered below against the exact
        # street address before being accepted.
        await page.fill('input[placeholder*="Search for grantor"]', street_address)
        await self._human_delay()

        # ── Submit search ─────────────────────────────────────────────────
        await page.keyboard.press("Enter")
        await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)

        # ── Wait for the results table to actually render (client-side JS  ─
        # renders rows *after* network settles, so networkidle alone races) ─
        rows = page.locator("table tbody tr, .result-row, [data-testid='result-row']")
        try:
            await rows.first.wait_for(state="attached", timeout=15_000)
        except Exception:
            pass  # may genuinely have no results — fall through to the check below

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

        count = await rows.count()
        logger.info(f"[Bexar] Found {count} raw rows | ref={reference_id}")

        # ── Filter out unrelated properties ───────────────────────────────
        # This portal does loose/partial matching on the search term, so a
        # search can pull in a different street that happens to share the
        # same house number within the same subdivision. Only keep rows
        # whose address column matches the subject street address exactly.
        matched_indices: list[int] = []
        for i in range(count):
            row_text = await rows.nth(i).inner_text()
            if street_address in row_text.upper():
                matched_indices.append(i)

        logger.info(
            f"[Bexar] {len(matched_indices)}/{count} rows matched address "
            f"'{street_address}' | ref={reference_id}"
        )

        for i in matched_indices[:10]:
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
