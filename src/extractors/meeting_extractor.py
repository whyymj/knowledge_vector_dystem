"""
会议记录提取器：纯文本或简单 JSON（发言人+时间+内容），解析决策/待办/技术讨论。
"""
import json
import re
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.extractors.base import BaseExtractor
from src.utils.logging import get_logger

logger = get_logger(__name__)


class MeetingExtractor(BaseExtractor):
    def __init__(self, meeting_path: str | None = None):
        super().__init__(SourceType.MEETING)
        settings = get_settings()
        self.meeting_path = Path(meeting_path or settings.data_source.meeting_records_path)

    def extract(self, meeting_path: str | None = None, **kwargs: Any) -> list[DocumentChunk]:
        path = Path(meeting_path or self.meeting_path)
        chunks: list[DocumentChunk] = []
        if path.is_file():
            chunks.extend(self._extract_file(path))
        elif path.is_dir():
            for f in path.rglob("*.txt"):
                chunks.extend(self._extract_file(f))
            for f in path.rglob("*.json"):
                chunks.extend(self._extract_json_file(f))
        else:
            raise ExtractorError(f"Meeting path not found: {path}")
        return chunks

    def _extract_file(self, path: Path) -> list[DocumentChunk]:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            raise ExtractorError(str(e), {"path": str(path)}) from e
        segments = self._parse_plain_text(text)
        return [
            self._chunk(f"meeting_{path.stem}_{i}", path.name, seg["content"], seg.get("metadata", {}))
            for i, seg in enumerate(segments)
        ]

    def _extract_json_file(self, path: Path) -> list[DocumentChunk]:
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception as e:
            logger.warning("Skip JSON %s: %s", path, e)
            return []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict) and "entries" in data:
            items = data["entries"]
        else:
            items = [data]
        chunks = []
        for i, item in enumerate(items):
            if isinstance(item, str):
                content = item
                metadata = {}
            elif isinstance(item, dict):
                content = item.get("content", item.get("text", json.dumps(item)))
                metadata = {k: v for k, v in item.items() if k not in ("content", "text") and isinstance(v, (str, int, float, bool))}
            else:
                continue
            if not content or not str(content).strip():
                continue
            chunks.append(self._chunk(f"meeting_{path.stem}_{i}", path.name, str(content)[:50000], metadata))
        return chunks

    def _parse_plain_text(self, text: str) -> list[dict]:
        """从纯文本中提取决策、待办、技术讨论等段落"""
        segments = []
        lines = text.split("\n")
        current = []
        current_type = "discussion"
        keywords_decision = re.compile(r"(决定|决策|结论|达成|一致)", re.I)
        keywords_todo = re.compile(r"(待办|TODO|action|跟进|@)", re.I)
        for line in lines:
            line_stripped = line.strip()
            if not line_stripped:
                if current:
                    segments.append({"content": "\n".join(current), "metadata": {"section": current_type}})
                    current = []
                continue
            if keywords_decision.search(line_stripped):
                if current:
                    segments.append({"content": "\n".join(current), "metadata": {"section": current_type}})
                    current = []
                current_type = "decision"
            elif keywords_todo.search(line_stripped):
                if current:
                    segments.append({"content": "\n".join(current), "metadata": {"section": current_type}})
                    current = []
                current_type = "todo"
            current.append(line_stripped)
        if current:
            segments.append({"content": "\n".join(current), "metadata": {"section": current_type}})
        if not segments and text.strip():
            segments.append({"content": text.strip()[:50000], "metadata": {"section": "discussion"}})
        return segments
