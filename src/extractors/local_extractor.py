"""
本地文件提取器：遍历指定目录，按扩展名读取文本文件并生成 DocumentChunk。
"""
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.extractors.base import BaseExtractor
from src.utils.logging import get_logger

logger = get_logger(__name__)


class LocalExtractor(BaseExtractor):
    """从本地目录读取文件并提取为文档块。"""

    def __init__(self, base_path: str | None = None, file_extensions: list[str] | None = None):
        super().__init__(SourceType.LOCAL)
        settings = get_settings()
        self._base_path = Path(base_path or settings.data_source.local_files_path)
        self._extensions = file_extensions or settings.data_source.local_file_extensions

    def extract(self, local_path: str | None = None, **kwargs: Any) -> list[DocumentChunk]:
        root = Path(local_path or self._base_path).resolve()
        if not root.exists():
            raise ExtractorError(
                f"本地目录不存在: {root}",
                {"hint": "请在 config/settings.yaml 设置 data_source.local_files_path，或请求时传入 options.local_path"},
            )
        if not root.is_dir():
            raise ExtractorError(f"路径不是目录: {root}", {})

        chunks: list[DocumentChunk] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in [e.lower() for e in self._extensions]:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore").strip()
            except Exception as e:
                logger.debug("Skip file %s: %s", path, e)
                continue
            if not text:
                continue
            try:
                rel = path.relative_to(root)
            except ValueError:
                rel = path.name
            chunk_id = f"local_{str(rel).replace('/', '_').replace(' ', '_')}"
            chunks.append(
                self._chunk(chunk_id, str(rel), text[:50000], {"path": str(rel), "file": path.name})
            )
        logger.info("Local extractor: %d chunks from %s", len(chunks), root)
        return chunks
