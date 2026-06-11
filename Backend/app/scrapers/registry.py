"""
County scraper registry — maps county name → scraper class.
Add new counties here as they are built each week.
"""
from __future__ import annotations

from app.scrapers.base import BaseScraper

# ── Week 2 — Batch 1 ──────────────────────────────────────────────────────────
from app.scrapers.counties.atascosa import AtascosaScraper
from app.scrapers.counties.bexar    import BexarScraper
from app.scrapers.counties.brewster import BrewsterScraper
from app.scrapers.counties.collin   import CollinScraper
from app.scrapers.counties.comal    import ComalScraper
from app.scrapers.counties.dallas   import DallasScraper

# ── Week 3 — Batch 2 (to be added) ───────────────────────────────────────────
# from app.scrapers.counties.ellis      import EllisScraper
# from app.scrapers.counties.guadalupe  import GuadalupeScraper
# from app.scrapers.counties.harris     import HarrisScraper
# from app.scrapers.counties.kendall    import KendallScraper
# from app.scrapers.counties.medina     import MedinaScraper
# from app.scrapers.counties.nueces     import NuecesScraper

# ── Week 4 — Batch 3 (to be added) ───────────────────────────────────────────
# from app.scrapers.counties.san_patricio  import SanPatricioScraper
# from app.scrapers.counties.tarrant       import TarrantScraper
# from app.scrapers.counties.travis        import TravisScraper
# from app.scrapers.counties.webb          import WebbScraper
# from app.scrapers.counties.williamson    import WilliamsonScraper

REGISTRY: dict[str, type[BaseScraper]] = {
    # Week 2
    "atascosa": AtascosaScraper,
    "bexar":    BexarScraper,
    "brewster": BrewsterScraper,
    "collin":   CollinScraper,
    "comal":    ComalScraper,
    "dallas":   DallasScraper,
    # Week 3 (uncomment as built)
    # "ellis":      EllisScraper,
    # "guadalupe":  GuadalupeScraper,
    # "harris":     HarrisScraper,
    # "kendall":    KendallScraper,
    # "medina":     MedinaScraper,
    # "nueces":     NuecesScraper,
    # Week 4 (uncomment as built)
    # "san patricio": SanPatricioScraper,
    # "tarrant":      TarrantScraper,
    # "travis":       TravisScraper,
    # "webb":         WebbScraper,
    # "williamson":   WilliamsonScraper,
}


def get_scraper(county: str) -> BaseScraper:
    """
    Return an instance of the correct scraper for the given county name.
    Raises ValueError if county is not yet supported.
    """
    key = county.strip().lower()
    scraper_class = REGISTRY.get(key)
    if not scraper_class:
        supported = ", ".join(sorted(REGISTRY.keys()))
        raise ValueError(
            f"No scraper available for county '{county}'. "
            f"Supported: {supported}"
        )
    return scraper_class()


def supported_counties() -> list[str]:
    return sorted(REGISTRY.keys())
