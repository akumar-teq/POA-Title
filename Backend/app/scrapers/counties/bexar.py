"""
Bexar County scraper — https://bexar.tx.publicsearch.us
Uses Tyler Technologies PublicSearch portal (same base as several TX counties).
"""
from __future__ import annotations

import asyncio
import re

from PIL import Image
from playwright.async_api import Page
from loguru import logger

from app.scrapers.base import BaseScraper, ScraperResult, ScrapedDocument
from app.scrapers.storage import upload_document

# Pillow doesn't auto-register the JPEG codec unless a JPEG is opened/read
# directly — its PDF writer needs it internally even for PNG-sourced images.
Image.init()


class BexarScraper(BaseScraper):

    county_name = "Bexar"
    base_url    = "https://bexar.tx.publicsearch.us"

    @staticmethod
    def _street_address(property_address: str) -> str:
        """Street number + name only, e.g. '11411 Anaqua Springs' from the full address."""
        return property_address.split(",")[0].strip().upper()

    async def _capture_document_pdf(self, page: Page, local_path: str) -> bool:
        """
        This portal has no native file download for free (public) access — the
        document is rendered page-by-page in an embedded viewer (no canvas/img/
        iframe with a stable selector, likely a closed-shadow-DOM component).
        Screenshot each rendered page and assemble them into a single PDF.
        """
        viewer  = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::section[1]")
        nav     = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::nav[1]")
        spinner = page.locator('[aria-label="Loading content"]')

        try:
            await viewer.wait_for(state="visible", timeout=10_000)
        except Exception:
            return False

        async def _wait_for_render() -> None:
            # The viewer shows a "Loading content" spinner while a page renders —
            # a fixed sleep races with this, capturing the spinner instead of the
            # actual page content.
            try:
                await spinner.wait_for(state="visible", timeout=1_500)
                await spinner.wait_for(state="hidden", timeout=10_000)
            except Exception:
                pass
            await asyncio.sleep(0.3)

        await _wait_for_render()

        nav_text = await nav.inner_text()
        match = re.search(r"of\s+(\d+)", nav_text)
        total_pages = int(match.group(1)) if match else 1
        total_pages = min(total_pages, 20)  # sane upper bound

        page_images: list[Image.Image] = []
        for p in range(1, total_pages + 1):
            if p > 1:
                try:
                    await page.click('[aria-label="Go To Next Page"]', timeout=5000)
                except Exception:
                    break
                await _wait_for_render()
            shot_path = self.download_dir / f"_bexar_page_{p}.png"
            await viewer.screenshot(path=str(shot_path))
            page_images.append(Image.open(shot_path).convert("RGB"))

        if not page_images:
            return False

        page_images[0].save(local_path, save_all=True, append_images=page_images[1:])
        return True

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

                # Open document detail, then capture pages via the viewer
                await row.click()
                await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                await self._human_delay(500, 1000)

                captured = await self._capture_document_pdf(page, local_path)
                if not captured:
                    logger.warning(f"[Bexar] Row {i} capture failed — no pages rendered | ref={reference_id}")
                    await page.go_back()
                    await self._human_delay()
                    continue

                s3_key = upload_document(local_path, self.county_name, reference_id, doc_type)

                documents.append(ScrapedDocument(
                    county=self.county_name,
                    doc_type=doc_type,
                    local_path=local_path,
                    s3_path=s3_key,
                ))
                logger.info(f"[Bexar] Downloaded {doc_type} #{i+1} | ref={reference_id}")
                await page.go_back()
                await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                try:
                    await rows.first.wait_for(state="attached", timeout=15_000)
                except Exception:
                    pass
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
