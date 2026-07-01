"""
Dallas County scraper — https://dallas.tx.publicsearch.us
Tyler Technologies PublicSearch portal (same platform as Bexar).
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
from app.scrapers.counties.tyler_utils import save_images_as_pdf

Image.init()

_IMAGE_URL_RE = re.compile(r"/files/documents/\d+/images/\d+_(\d+)\.(png|jpg|jpeg)")


class DallasScraper(BaseScraper):

    county_name = "Dallas"
    base_url    = "https://dallas.tx.publicsearch.us"

    @staticmethod
    def _street_address(property_address: str) -> str:
        return property_address.split(",")[0].strip().upper()

    @staticmethod
    def _property_keyword(property_address: str) -> str:
        street = DallasScraper._street_address(property_address)
        return re.sub(r"^\d+\s+", "", street).strip()

    async def _capture_document_pdf(self, page: Page, local_path: str) -> bool:
        page_urls: dict[int, str] = self._pending_image_urls
        self._pending_image_urls = {}

        nav = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::nav[1]")
        try:
            await page.locator('[aria-label="Zoom In"]').wait_for(state="visible", timeout=10_000)
        except Exception:
            return False

        nav_text = await nav.inner_text()
        match = re.search(r"of\s+(\d+)", nav_text)
        total_pages = min(int(match.group(1)) if match else 1, 60)

        for p in range(2, total_pages + 1):
            if p in page_urls:
                continue
            try:
                await page.click('[aria-label="Go To Next Page"]', timeout=5000)
                await page.wait_for_timeout(900)
            except Exception:
                break

        page_urls = {**page_urls, **self._pending_image_urls}

        if len(page_urls) >= max(1, total_pages // 2):
            return await self._download_page_images(page, page_urls, total_pages, local_path)

        logger.warning(f"[Dallas] Only {len(page_urls)}/{total_pages} image URLs — falling back to screenshots")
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
                    logger.warning(f"[Dallas] Failed to fetch page {p} image: {e}")

        if not images:
            return False
        save_images_as_pdf(images, local_path, source_dpi=200)
        return True

    async def _screenshot_fallback(self, page: Page, total_pages: int, local_path: str) -> bool:
        section = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::section[1]")
        nav     = page.locator('[aria-label="Zoom In"]').locator("xpath=ancestor::nav[1]")
        spinner = page.locator('[aria-label="Loading content"]')

        async def _wait_for_render() -> None:
            try:
                await spinner.wait_for(state="visible", timeout=1_500)
                await spinner.wait_for(state="hidden", timeout=10_000)
            except Exception:
                pass
            await asyncio.sleep(0.3)

        # Reset to page 1 — image-URL capture may have navigated forward first.
        try:
            await page.click('[aria-label="Go To First Page"]', timeout=3_000)
            await page.wait_for_timeout(400)
        except Exception:
            pass

        # Measure toolbar height once to crop it from every screenshot.
        # Bounding boxes are CSS pixels; screenshots are at device_scale_factor=3.
        SCALE = 3
        toolbar_crop_px = 0
        try:
            section_bb = await section.bounding_box()
            nav_bb     = await nav.bounding_box()
            if section_bb and nav_bb:
                toolbar_crop_px = int(
                    ((nav_bb["y"] - section_bb["y"]) + nav_bb["height"]) * SCALE
                )
        except Exception:
            pass

        page_images: list[Image.Image] = []
        for p in range(1, total_pages + 1):
            if p > 1:
                try:
                    await page.click('[aria-label="Go To Next Page"]', timeout=5000)
                except Exception:
                    break
            await _wait_for_render()
            shot_path = self.download_dir / f"_dallas_page_{p}.png"
            await section.screenshot(path=str(shot_path))
            img = Image.open(shot_path).convert("RGB")
            if toolbar_crop_px > 0 and toolbar_crop_px < img.height // 2:
                img = img.crop((0, toolbar_crop_px, img.width, img.height))
            page_images.append(img)

        if not page_images:
            return False
        save_images_as_pdf(page_images, local_path, source_dpi=200)
        return True

    async def search_and_download(
        self,
        page: Page,
        owner_name: str,
        property_address: str,
        reference_id: str,
    ) -> ScraperResult:

        documents: list[ScrapedDocument] = []
        street_address   = self._street_address(property_address)
        property_keyword = self._property_keyword(property_address)

        self._pending_image_urls: dict[int, str] = {}

        def _on_response(response: Response) -> None:
            m = _IMAGE_URL_RE.search(response.url)
            if m:
                self._pending_image_urls[int(m.group(1))] = response.url

        page.on("response", _on_response)

        await page.goto(self.base_url, timeout=self.timeout_ms)
        await self._human_delay()

        await page.fill('input[placeholder*="Search for grantor"]', owner_name)
        await self._human_delay()
        await page.keyboard.press("Enter")
        await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)

        rows = page.locator("table tbody tr, .result-row, [data-testid='result-row']")
        try:
            await rows.first.wait_for(state="attached", timeout=15_000)
        except Exception:
            pass

        page_text = await page.inner_text("body")
        if any(x in page_text.lower() for x in ["no results", "no records found", "0 results"]):
            logger.info(f"[Dallas] No records found | ref={reference_id}")
            return ScraperResult(
                county=self.county_name,
                reference_id=reference_id,
                success=True,
                no_records_found=True,
            )

        count = await rows.count()
        logger.info(f"[Dallas] Found {count} raw rows | ref={reference_id}")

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
            logger.info(f"[Dallas] Lot/Block for subject property: {subject_lot_blocks} | ref={reference_id}")
        else:
            matched_indices = sorted({r["index"] for r in address_matched})
            logger.warning(f"[Dallas] Could not determine Lot/Block — falling back to address-only | ref={reference_id}")

        # If address/keyword matching produced nothing AND the result set is
        # small (≤ 10 rows), every row is already scoped to the searched
        # owner name — use them all rather than returning 0 documents.
        # County indexing often abbreviates "COURT" → "CT", "DRIVE" → "DR"
        # etc., causing a legitimate keyword match to fail.
        if not matched_indices and count <= 10:
            matched_indices = list(range(count))
            logger.warning(
                f"[Dallas] No address match for '{property_keyword}' in {count} rows "
                f"— using all rows (small result set, all are for searched owner) | ref={reference_id}"
            )

        logger.info(
            f"[Dallas] {len(matched_indices)}/{count} rows matched property "
            f"'{property_keyword}' | ref={reference_id}"
        )

        # Portal lists documents newest-first; reverse so output PDF matches
        # the conventional title-chain order: oldest deed first.
        download_indices = list(reversed(matched_indices[:10]))

        for i in download_indices:
            try:
                row = rows.nth(i)
                row_text = await row.inner_text()
                doc_type = "DOT" if "deed of trust" in row_text.lower() else "DEED"
                local_path = self._doc_path(reference_id, doc_type, i)

                self._pending_image_urls = {}

                await row.click()
                await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                await self._human_delay(500, 1000)

                captured = await self._capture_document_pdf(page, local_path)
                if not captured:
                    logger.warning(f"[Dallas] Row {i} capture failed | ref={reference_id}")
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
                logger.info(f"[Dallas] Downloaded {doc_type} #{i+1} | ref={reference_id}")

                await page.go_back()
                await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                try:
                    await rows.first.wait_for(state="attached", timeout=15_000)
                except Exception:
                    pass
                await self._human_delay()

            except Exception as e:
                logger.warning(f"[Dallas] Row {i} download failed: {e}")
                continue

        return ScraperResult(
            county=self.county_name,
            reference_id=reference_id,
            success=True,
            documents=documents,
        )
