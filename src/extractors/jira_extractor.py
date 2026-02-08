"""
Jira 提取器：REST API 拉取 issues（JQL），标题/描述/评论/解决方案，元数据状态/优先级等。
"""
from typing import Any

import httpx

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.extractors.base import BaseExtractor
from src.utils.logging import get_logger

logger = get_logger(__name__)


class JiraExtractor(BaseExtractor):
    def __init__(self, base_url: str | None = None, token: str | None = None, jql: str | None = None):
        super().__init__(SourceType.JIRA)
        settings = get_settings()
        self.base_url = (base_url or settings.data_source.jira_base_url).rstrip("/")
        self.token = token or settings.data_source.jira_token
        self.jql = jql or settings.data_source.jira_jql

    def extract(self, jql: str | None = None, max_results: int = 200, **kwargs: Any) -> list[DocumentChunk]:
        if not self.base_url or not self.token:
            raise ExtractorError("Jira base_url and token required")
        jql = jql or self.jql
        chunks: list[DocumentChunk] = []
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        with httpx.Client(base_url=self.base_url, headers=headers, timeout=30.0) as client:
            start_at = 0
            while True:
                try:
                    r = client.get(
                        "/rest/api/3/search",
                        params={"jql": jql, "startAt": start_at, "maxResults": min(50, max_results - start_at), "fields": "summary,description,comment,resolution,status,priority,assignee,updated"},
                    )
                    r.raise_for_status()
                    data = r.json()
                    issues = data.get("issues", [])
                    if not issues:
                        break
                    for issue in issues:
                        chunks.append(self._issue_to_chunk(issue))
                    if start_at + len(issues) >= data.get("total", 0):
                        break
                    start_at += len(issues)
                    if start_at >= max_results:
                        break
                except httpx.HTTPStatusError as e:
                    raise ExtractorError(str(e), {"base_url": self.base_url}) from e
        return chunks

    def _issue_to_chunk(self, issue: dict) -> DocumentChunk:
        key = issue.get("key", "")
        fields = issue.get("fields", {})
        summary = fields.get("summary", "") or ""
        desc = fields.get("description", "")
        if isinstance(desc, dict):
            desc = desc.get("content", [])
            if isinstance(desc, list):
                desc = " ".join(self._content_to_text(c) for c in desc)
            else:
                desc = str(desc)
        resolution = (fields.get("resolution") or {}).get("name", "") or ""
        comments = fields.get("comment", {}).get("comments", [])
        comment_texts = []
        for c in comments:
            body = c.get("body", "")
            if isinstance(body, dict):
                body = self._content_to_text(body.get("content", []))
            comment_texts.append(body)
        content = f"Summary: {summary}\n\nDescription: {desc}\n\nResolution: {resolution}\n\nComments:\n" + "\n".join(comment_texts[:20])
        metadata = {
            "key": key,
            "status": (fields.get("status") or {}).get("name", ""),
            "priority": (fields.get("priority") or {}).get("name", ""),
            "assignee": (fields.get("assignee") or {}).get("displayName", ""),
            "updated": fields.get("updated", ""),
        }
        return self._chunk(f"jira_{key}", key, content[:50000], metadata)

    def _content_to_text(self, content: list | dict) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for node in content:
                if isinstance(node, dict):
                    if node.get("type") == "text":
                        parts.append(node.get("text", ""))
                    parts.append(self._content_to_text(node.get("content", [])))
                else:
                    parts.append(str(node))
            return " ".join(parts)
        return str(content)
