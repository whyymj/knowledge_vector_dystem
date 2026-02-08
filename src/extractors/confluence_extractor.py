"""
Confluence 提取器：REST API 拉取页面，解析标题/段落/代码块，支持增量（since）。
"""
import re
from typing import Any

import httpx

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.extractors.base import BaseExtractor
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ConfluenceExtractor(BaseExtractor):
    def __init__(self, base_url: str | None = None, token: str | None = None, space_keys: list[str] | None = None):
        super().__init__(SourceType.CONFLUENCE)
        settings = get_settings()
        self.base_url = (base_url or settings.data_source.confluence_base_url).rstrip("/")
        self.token = token or settings.data_source.confluence_token
        self.space_keys = space_keys or settings.data_source.confluence_space_keys

    def extract(self, since_updated: str | None = None, space_keys: list[str] | None = None, **kwargs: Any) -> list[DocumentChunk]:
        if not self.base_url or not self.token:
            raise ExtractorError("Confluence base_url and token required")
        spaces = space_keys or self.space_keys or []
        chunks: list[DocumentChunk] = []
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        with httpx.Client(base_url=self.base_url, headers=headers, timeout=30.0) as client:
            if spaces:
                for sk in spaces:
                    chunks.extend(self._fetch_space(client, sk, since_updated))
            else:
                try:
                    r = client.get("/rest/api/space")
                    r.raise_for_status()
                    spaces = [s["key"] for s in r.json().get("results", [])]
                except Exception as e:
                    raise ExtractorError(str(e), {"base_url": self.base_url}) from e
                for sk in spaces:
                    chunks.extend(self._fetch_space(client, sk, since_updated))
        return chunks

    def _fetch_space(self, client: httpx.Client, space_key: str, since_updated: str | None) -> list[DocumentChunk]:
        chunks = []
        start = 0
        limit = 50
        while True:
            try:
                r = client.get(
                    "/rest/api/content",
                    params={"spaceKey": space_key, "start": start, "limit": limit, "expand": "body.storage,version,metadata.labels"},
                )
                r.raise_for_status()
                data = r.json()
                results = data.get("results", [])
                if not results:
                    break
                for page in results:
                    if since_updated and page.get("version", {}).get("when", "") < since_updated:
                        continue
                    chunks.extend(self._page_to_chunks(page))
                if len(results) < limit:
                    break
                start += limit
            except httpx.HTTPStatusError as e:
                raise ExtractorError(str(e), {"space": space_key}) from e
        return chunks

    def _page_to_chunks(self, page: dict) -> list[DocumentChunk]:
        page_id = page.get("id", "")
        title = page.get("title", "")
        version = page.get("version", {})
        when = version.get("when", "")
        by = version.get("by", {}).get("displayName", "")
        body = page.get("body", {}).get("storage", {}).get("value", "")
        text = self._html_to_text(body)
        labels = [l.get("name", "") for l in page.get("metadata", {}).get("labels", {}).get("results", [])]
        metadata = {"title": title, "author": by, "updated": when, "labels": ",".join(labels)}
        if not text.strip():
            return []
        return [self._chunk(f"confluence_{page_id}", page_id, text[:50000], metadata)]

    def _html_to_text(self, html: str) -> str:
        if not html:
            return ""
        html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.I)
        html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.I)
        html = re.sub(r"<[^>]+>", " ", html)
        html = re.sub(r"&nbsp;", " ", html)
        html = re.sub(r"&lt;", "<", html)
        html = re.sub(r"&gt;", ">", html)
        html = re.sub(r"&amp;", "&", html)
        return re.sub(r"\s+", " ", html).strip()
