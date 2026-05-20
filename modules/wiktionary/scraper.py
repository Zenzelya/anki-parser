import asyncio
import httpx
from bs4 import BeautifulSoup
from config import settings


WIKTIONARY_URL = "https://{language}.wiktionary.org/wiki/{lemma}"

# Headers to appear as a real browser (Wiktionary blocks bare bots)
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "de,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class ScraperError(Exception):
    """Raised when the page cannot be fetched."""
    def __init__(self, message: str, error_type: str, http_status: int | None = None):
        super().__init__(message)
        self.error_type = error_type
        self.http_status = http_status


async def fetch_page(lemma: str, language: str) -> tuple[str, str]:
    """
    Fetch raw HTML of a Wiktionary page.

    Returns (html, url). Raises ScraperError on failure.
    """
    url = WIKTIONARY_URL.format(language=language, lemma=lemma)

    try:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout,
            headers=_HEADERS,
            follow_redirects=True,
        ) as client:
            response = await client.get(url)

            if response.status_code == 404:
                raise ScraperError(
                    f"Page not found: {url}",
                    error_type="NOT_FOUND",
                    http_status=404,
                )

            response.raise_for_status()
            await asyncio.sleep(settings.wiktionary_request_delay)
            return dehydrate(response.text), str(response.url)

    except ScraperError:
        raise
    except httpx.TimeoutException as exc:
        raise ScraperError(
            f"Timeout fetching {url}: {exc}",
            error_type="NETWORK_ERROR",
        ) from exc
    except httpx.HTTPError as exc:
        raise ScraperError(
            f"HTTP error fetching {url}: {exc}",
            error_type="NETWORK_ERROR",
        ) from exc


def dehydrate(html: str) -> str:
    """
    Reduce raw Wiktionary HTML to only what the parser needs.

    Keeps: div.mw-parser-output and all its content.
    Strips: everything outside mw-parser-output (head, nav, sidebar),
            <link> metadata tags, edit-section pencil icons,
            reference footnote blocks, and inline citation superscripts.
    """
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("div.mw-parser-output")
    if not content:
        return html  # page structure unexpected — return as-is

    for tag in content.find_all("link"):
        tag.decompose()

    for cls in ("mw-editsection", "mw-references-wrap", "catlinks",
                "printfooter", "noprint", "sistersitebox"):
        for el in content.find_all(class_=cls):
            el.decompose()

    for sup in content.find_all("sup", class_="reference"):
        sup.decompose()

    return str(content)
