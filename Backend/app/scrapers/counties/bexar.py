"""
Bexar County scraper — https://bexar.tx.publicsearch.us
Uses Tyler Technologies PublicSearch portal (same base as several TX counties).
"""
from __future__ import annotations

import asyncio
import io
import re

import httpx
from PIL import Image
from playwright.async_api import Page, Response
from loguru import logger

from app.scrapers.base import BaseScraper, ScraperResult, ScrapedDocument
from app.scrapers.storage import upload_document

# Pillow doesn't auto-register the JPEG codec unless a JPEG is opened/read
# directly — its PDF writer needs it internally even for PNG-sourced images.
Image.init()

_IMAGE_URL_RE = re.compile(r"/files/documents/\d+/images/\d+_(\d+)\.(png|jpg|jpeg)")


class BexarScraper(BaseScraper):

    county_name = "Bexar"
    base_url    = "https://bexar.tx.publicsearch.us"

    @staticmethod
    def _street_address(property_address: str) -> str:
        """Street number + name only, e.g. '11411 Anaqua Springs' from the full address."""
        return property_address.split(",")[0].strip().upper()

    @staticmethod
    def _property_keyword(property_address: str) -> str:
        """
        Street name only, no house number, e.g. 'ANAQUA SPRINGS' from
        '11411 Anaqua Springs'. Used to match the subject property: this
        portal's address column is frequently blank ("N/A") even for the
        correct row, but the subdivision/legal-description field reliably
        contains the street name (subdivisions are commonly named after
        their street), so this is a more dependable match than the literal
        address column.
        """
        street = BexarScraper._street_address(property_address)
        return re.sub(r"^\d+\s+", "", street).strip()

    async def _capture_document_pdf(self, page: Page, local_path: str) -> bool:
        """
        The viewer loads each page as a signed, time-limited image URL
        (/files/documents/{doc}/images/{id}_{page}.png?exp=...&sig=...) —
        the actual source scan, far sharper than screenshotting the rendered
        viewer. Page 1's request fires as soon as the document opens, so the
        listener must already be attached by the time this is called (the
        caller registers it before clicking the row). Falls back to viewer
        screenshots if no image URLs were observed (e.g. markup changes).
        """
        page_urls: dict[int, str] = self._pending_image_urls
        self._pending_image_urls = {}

        nav = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::nav[1]")
        try:
            await page.locator('[aria-label="Zoom In"]').wait_for(state="visible", timeout=10_000)
        except Exception:
            return False

        nav_text = await nav.inner_text()
        match = re.search(r"of\s+(\d+)", nav_text)
        total_pages = min(int(match.group(1)) if match else 1, 20)

        for p in range(2, total_pages + 1):
            if p in page_urls:
                continue
            try:
                await page.click('[aria-label="Go To Next Page"]', timeout=5000)
                await page.wait_for_timeout(900)  # let the image request fire
            except Exception:
                break

        page_urls = {**page_urls, **self._pending_image_urls}

        if len(page_urls) >= max(1, total_pages // 2):
            return await self._download_page_images(page, page_urls, total_pages, local_path)

        logger.warning(f"[Bexar] Only {len(page_urls)}/{total_pages} image URLs observed — falling back to screenshots")
        return await self._screenshot_fallback(page, total_pages, local_path)

    async def _download_page_images(
        self, page: Page, page_urls: dict[int, str], total_pages: int, local_path: str,
    ) -> bool:
        cookies = await page.context.cookies()
        cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
        ua = await page.evaluate("navigator.userAgent")

        images: list[Image.Image] = []
        async with httpx.AsyncClient(timeout=20) as client:
            for p in range(1, total_pages + 1):
                url = page_urls.get(p)
                if not url:
                    continue
                try:
                    resp = await client.get(url, headers={"Cookie": cookie_header, "User-Agent": ua})
                    if resp.status_code == 200:
                        images.append(Image.open(io.BytesIO(resp.content)).convert("RGB"))
                except Exception as e:
                    logger.warning(f"[Bexar] Failed to fetch page {p} image: {e}")

        if not images:
            return False
        # Without explicit resolution, Pillow's PDF writer defaults to 72 DPI
        # (1px = 1pt) — these source scans are ~200 DPI, so the page would be
        # read back as ~26x44 inches. Downstream OCR re-renders PDF pages at
        # 300 DPI from their point-space size, so that mismatch turned a
        # normal page into a 100+ megapixel image (DecompressionBombWarning,
        # 60+ seconds per page). Set the real resolution so the page size in
        # points matches the actual physical page.
        images[0].save(local_path, save_all=True, append_images=images[1:], resolution=200.0)
        return True

    async def _screenshot_fallback(self, page: Page, total_pages: int, local_path: str) -> bool:
        """Used only if the image-URL capture above found nothing usable."""
        viewer  = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::section[1]")
        spinner = page.locator('[aria-label="Loading content"]')

        async def _wait_for_render() -> None:
            try:
                await spinner.wait_for(state="visible", timeout=1_500)
                await spinner.wait_for(state="hidden", timeout=10_000)
            except Exception:
                pass
            await asyncio.sleep(0.3)

        page_images: list[Image.Image] = []
        for p in range(1, total_pages + 1):
            if p > 1:
                try:
                    await page.click('[aria-label="Go To Next Page"]', timeout=5000)
                except Exception:
                    break
            # Wait before every screenshot, including page 1 — without this,
            # a page-1 screenshot taken right after opening the document can
            # catch the "Loading content" spinner instead of the rendered
            # page (confirmed live: two single-page documents were captured
            # as pure spinner images, 0 usable OCR text).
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
        street_address  = self._street_address(property_address)
        property_keyword = self._property_keyword(property_address)

        # Track signed page-image URLs as the viewer requests them — must be
        # attached before any document is opened, since page 1's image loads
        # immediately on navigation.
        self._pending_image_urls: dict[int, str] = {}

        def _on_response(response: Response) -> None:
            m = _IMAGE_URL_RE.search(response.url)
            if m:
                self._pending_image_urls[int(m.group(1))] = response.url

        page.on("response", _on_response)

        await page.goto(self.base_url, timeout=self.timeout_ms)
        await self._human_delay()

        # ── Enter grantor/grantee name in the unified quick-search box ────
        # Name search (not address) finds the current owner's full relevant
        # chain of title, including the deed that conveyed the property to
        # them — address search misses it entirely when the portal doesn't
        # index that document's address field. Results are filtered below
        # to the subject property only, since a name search returns every
        # property the owner has ever transacted on.
        await page.fill('input[placeholder*="Search for grantor"]', owner_name)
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

        # ── Filter to the subject property only ───────────────────────────
        # A name search returns every property the owner has ever
        # transacted on. The address column is unreliable on its own — it's
        # frequently blank, and even when populated, county data entry has
        # typos/abbreviations (observed: "CREST" entered as "CRST", or as
        # "DAYLIGHTS CREST" with an extra letter) that break literal text
        # matching. Lot + Block is far more stable: in testing it stayed
        # consistent across every row for a property even where the address
        # text varied or was missing entirely.
        #
        # Strategy: first pass finds rows with a clear address/keyword match
        # and uses them to learn the subject property's Lot + Block. Second
        # pass then matches every row against that Lot + Block, recovering
        # rows the address text alone would have missed.
        all_rows: list[dict] = []
        for i in range(count):
            row_text = await rows.nth(i).inner_text()
            cells = row_text.split("\t")
            all_rows.append({
                "index": i,
                "text_upper": row_text.upper(),
                "lot":   cells[10].strip() if len(cells) > 10 else "",
                "block": cells[11].strip() if len(cells) > 11 else "",
            })

        address_matched = [
            r for r in all_rows
            if property_keyword in r["text_upper"] or street_address in r["text_upper"]
        ]

        subject_lot_blocks: set[tuple[str, str]] = {
            (r["lot"], r["block"]) for r in address_matched
            if r["lot"] and r["block"] and r["lot"] != "N/A" and r["block"] != "N/A"
        }

        if subject_lot_blocks:
            lot_block_matched = [
                r for r in all_rows
                if (r["lot"], r["block"]) in subject_lot_blocks
            ]
            matched_indices = sorted({r["index"] for r in address_matched + lot_block_matched})
            logger.info(
                f"[Bexar] Lot/Block for subject property: {subject_lot_blocks} | ref={reference_id}"
            )
        else:
            # No row had a usable address/keyword match to bootstrap Lot+Block
            # from — fall back to address-only matching.
            matched_indices = sorted({r["index"] for r in address_matched})
            logger.warning(
                f"[Bexar] Could not determine Lot/Block — falling back to "
                f"address-only matching | ref={reference_id}"
            )

        logger.info(
            f"[Bexar] {len(matched_indices)}/{count} rows matched property "
            f"'{property_keyword}' (address or Lot/Block) | ref={reference_id}"
        )

        for i in matched_indices[:10]:
            try:
                row = rows.nth(i)
                row_text = await row.inner_text()

                doc_type = "DOT" if "deed of trust" in row_text.lower() else "DEED"
                local_path = self._doc_path(reference_id, doc_type, i)

                # Reset before opening a new document so no URLs leak in
                # from the previous one
                self._pending_image_urls = {}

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
