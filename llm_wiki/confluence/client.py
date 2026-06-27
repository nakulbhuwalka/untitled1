import logging
import time
from typing import Iterator
from urllib.parse import urljoin

import requests

from .models import ConfluencePage, ConfluenceSpace

logger = logging.getLogger(__name__)


class ConfluenceClient:
    """REST API v2 client for Confluence Cloud / Data Center."""

    def __init__(self, url: str, username: str, api_token: str, timeout: int = 30):
        self.base_url = url.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (username, api_token)
        self.session.headers.update({"Accept": "application/json"})
        self.timeout = timeout

    # ------------------------------------------------------------------
    # Spaces
    # ------------------------------------------------------------------

    def get_spaces(self, space_keys: list[str] | None = None) -> list[ConfluenceSpace]:
        """Return all accessible spaces, or just the requested ones."""
        spaces: list[ConfluenceSpace] = []
        params: dict = {"limit": 250, "type": "global"}
        url = f"{self.base_url}/wiki/rest/api/space"

        while url:
            resp = self._get(url, params=params)
            for s in resp.get("results", []):
                if space_keys and s["key"] not in space_keys:
                    continue
                spaces.append(
                    ConfluenceSpace(
                        key=s["key"],
                        name=s["name"],
                        url=f"{self.base_url}/wiki/spaces/{s['key']}",
                        description=s.get("description", {}).get("plain", {}).get("value", ""),
                    )
                )
            url = self._next_url(resp)
            params = {}  # next URL already contains params

        logger.info("Found %d spaces", len(spaces))
        return spaces

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    def get_pages_in_space(
        self,
        space_key: str,
        labels: list[str] | None = None,
        title_keywords: list[str] | None = None,
        max_pages: int = 0,
    ) -> Iterator[ConfluencePage]:
        """Yield pages from *space_key*, optionally filtered by labels / title keywords."""
        url = f"{self.base_url}/wiki/rest/api/content"
        params = {
            "spaceKey": space_key,
            "type": "page",
            "status": "current",
            "expand": "body.storage,metadata.labels,ancestors,version,space",
            "limit": 50,
        }

        count = 0
        while url:
            resp = self._get(url, params=params)
            for raw in resp.get("results", []):
                page = self._parse_page(raw)

                if labels and not any(lbl in page.labels for lbl in labels):
                    continue
                if title_keywords and not self._title_matches(page.title, title_keywords):
                    continue

                yield page
                count += 1
                if max_pages and count >= max_pages:
                    return

            url = self._next_url(resp)
            params = {}

    def search_pages(
        self,
        cql: str,
        max_results: int = 500,
    ) -> list[ConfluencePage]:
        """Execute a CQL query and return matching pages."""
        pages: list[ConfluencePage] = []
        url = f"{self.base_url}/wiki/rest/api/content/search"
        params = {
            "cql": cql,
            "expand": "body.storage,metadata.labels,ancestors,version,space",
            "limit": 50,
        }

        while url and len(pages) < max_results:
            resp = self._get(url, params=params)
            for raw in resp.get("results", []):
                pages.append(self._parse_page(raw))
                if len(pages) >= max_results:
                    break
            url = self._next_url(resp)
            params = {}

        return pages

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _get(self, url: str, params: dict | None = None, retries: int = 3) -> dict:
        for attempt in range(1, retries + 1):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                resp.raise_for_status()
                return resp.json()
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response else None
                if status == 429:
                    wait = int(exc.response.headers.get("Retry-After", 5))
                    logger.warning("Rate-limited; sleeping %ds", wait)
                    time.sleep(wait)
                elif status in (500, 502, 503, 504) and attempt < retries:
                    time.sleep(2**attempt)
                else:
                    raise
            except requests.RequestException:
                if attempt < retries:
                    time.sleep(2**attempt)
                else:
                    raise
        return {}

    @staticmethod
    def _next_url(resp: dict) -> str | None:
        links = resp.get("_links", {})
        if "next" in links:
            base = links.get("base", "")
            return base + links["next"] if not links["next"].startswith("http") else links["next"]
        return None

    def _parse_page(self, raw: dict) -> ConfluencePage:
        space = raw.get("space", {})
        version = raw.get("version", {})
        body_html = raw.get("body", {}).get("storage", {}).get("value", "")
        ancestors = [a.get("title", "") for a in raw.get("ancestors", [])]
        labels = [
            lbl.get("name", "")
            for lbl in raw.get("metadata", {}).get("labels", {}).get("results", [])
        ]
        author = (
            version.get("by", {}).get("displayName", "")
            or version.get("by", {}).get("publicName", "")
        )
        page_url = urljoin(
            self.base_url,
            raw.get("_links", {}).get("webui", f"/wiki/pages/{raw['id']}"),
        )
        return ConfluencePage(
            id=raw["id"],
            title=raw["title"],
            space_key=space.get("key", ""),
            space_name=space.get("name", ""),
            body_html=body_html,
            url=page_url,
            author=author,
            created_date=raw.get("history", {}).get("createdDate", ""),
            updated_date=version.get("when", ""),
            labels=labels,
            parent_title=ancestors[-1] if ancestors else None,
            ancestors=ancestors,
        )

    @staticmethod
    def _title_matches(title: str, keywords: list[str]) -> bool:
        lower = title.lower()
        return any(kw.lower() in lower for kw in keywords)
