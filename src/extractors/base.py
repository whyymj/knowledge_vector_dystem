"""
提取器基类：extract() -> List[DocumentChunk]，带 source_type 与错误处理。
"""
from abc import ABC, abstractmethod
from typing import Any  # noqa: F401 - used in subclasses

from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.utils.logging import get_logger

logger = get_logger(__name__)


class BaseExtractor(ABC):
    def __init__(self, source_type: SourceType, **kwargs: Any):
        self.source_type = source_type
        self._options = kwargs

    @abstractmethod
    def extract(self, **kwargs: Any) -> list[DocumentChunk]:
        """从数据源提取文档块，返回统一 DocumentChunk 列表"""
        pass

    def _chunk(self, chunk_id: str, source_id: str, content: str, metadata: dict | None = None) -> DocumentChunk:
        return DocumentChunk(
            id=chunk_id,
            source_type=self.source_type,
            source_id=source_id,
            content=content,
            metadata=metadata or {},
        )
