"""
同步服务：按数据源调用提取器 → 分块 → 过滤 → 向量化 → 写入 Chroma；增量游标记录。
"""
import json
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType, SyncState
from src.core.exceptions import SyncError
from src.extractors.git_extractor import GitExtractor
from src.extractors.confluence_extractor import ConfluenceExtractor
from src.extractors.jira_extractor import JiraExtractor
from src.extractors.meeting_extractor import MeetingExtractor
from src.extractors.local_extractor import LocalExtractor
from src.vector_db.chroma_manager import ChromaManager
from src.processors.text_chunker import TextChunker, ChunkConfig
from src.processors.embedding_processor import EmbeddingProcessor
from src.processors.quality_filter import QualityFilter
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SyncService:
    def __init__(
        self,
        chroma: ChromaManager | None = None,
        state_path: str | None = None,
    ):
        self._chroma = chroma or ChromaManager()
        self._settings = get_settings()
        self._state_path = Path(state_path or self._settings.chroma.persist_directory) / "sync_state.json"
        self._chunker = TextChunker(ChunkConfig(chunk_size=512, overlap=50))
        self._embedder = EmbeddingProcessor()
        self._filter = QualityFilter(min_length=15, max_length=50000)
        # 上传文件：放宽长度限制且不做指纹去重，避免同文件重复上传或二次上传被过滤成 0 条
        self._upload_filter = QualityFilter(min_length=1, max_length=50000, dedup_fingerprint=False)
        self._extractors = {
            SourceType.GIT: GitExtractor(),
            SourceType.CONFLUENCE: ConfluenceExtractor(),
            SourceType.JIRA: JiraExtractor(),
            SourceType.MEETING: MeetingExtractor(),
            SourceType.LOCAL: LocalExtractor(),
        }

    def sync_source(self, source_type: SourceType, options: dict[str, Any] | None = None) -> int:
        options = options or {}
        extractor = self._extractors.get(source_type)
        if not extractor:
            raise SyncError(f"Unknown source type: {source_type}")
        chunks = extractor.extract(**options)
        if not chunks:
            logger.info("No chunks extracted for %s", source_type)
            return 0
        texts = [c.content for c in chunks]
        filtered = self._filter.filter(texts)
        if not filtered:
            return 0
        chunk_map = {c.content: c for c in chunks}
        to_ingest = [chunk_map[t] for t in filtered if t in chunk_map]
        if not to_ingest:
            to_ingest = chunks[:1000]
        chunked_all: list[DocumentChunk] = []
        for c in to_ingest:
            parts = self._chunker.chunk_text(c.content, "auto")
            for i, p in enumerate(parts):
                nc = DocumentChunk(
                    id=f"{c.id}_chunk_{i}",
                    source_type=c.source_type,
                    source_id=c.source_id,
                    content=p,
                    metadata={**c.metadata, "chunk_index": i},
                    language=c.language,
                )
                chunked_all.append(nc)
        ids = [c.id for c in chunked_all]
        documents = [c.content for c in chunked_all]
        metadatas = []
        for c in chunked_all:
            m = {"source_type": c.source_type.value, "source_id": c.source_id, **c.metadata}
            metadatas.append(m)
        coll_name = self._chroma.collection_name_for_source(source_type)
        embeddings = self._embedder.embed_documents(documents)
        self._chroma.add_documents(coll_name, ids, documents, metadatas, embeddings)
        self._save_state(source_type, cursor=options.get("since_commit") or options.get("since_updated"))
        return len(ids)

    def ingest_documents(self, chunks: list[DocumentChunk]) -> int:
        """直接摄入一批文档块（如上传的文件），走分块→向量化→写入 LOCAL 集合。上传不做质量过滤，有内容即写入。"""
        if not chunks:
            return 0
        # 上传路径：仅丢弃完全空白的文档，不做长度/去重等过滤，避免误判导致 0 条
        to_ingest = [c for c in chunks if c.content and c.content.strip()]
        if not to_ingest:
            first_content = chunks[0].content if chunks else ""
            logger.warning(
                "Upload: all %s chunk(s) have empty content after strip. First chunk content_len=%s, repr_head=%s",
                len(chunks),
                len(first_content),
                repr(first_content[:200]) if first_content else "(empty)",
            )
            return 0
        chunked_all: list[DocumentChunk] = []
        for c in to_ingest:
            parts = self._chunker.chunk_text(c.content, "auto")
            for i, p in enumerate(parts):
                nc = DocumentChunk(
                    id=f"{c.id}_chunk_{i}",
                    source_type=c.source_type,
                    source_id=c.source_id,
                    content=p,
                    metadata={**c.metadata, "chunk_index": i},
                    language=c.language,
                )
                chunked_all.append(nc)
        ids = [c.id for c in chunked_all]
        documents = [c.content for c in chunked_all]
        metadatas = []
        for c in chunked_all:
            m = {"source_type": c.source_type.value, "source_id": c.source_id, **c.metadata}
            metadatas.append(m)
        coll_name = self._chroma.collection_name_for_source(SourceType.LOCAL)
        embeddings = self._embedder.embed_documents(documents)
        self._chroma.add_documents(coll_name, ids, documents, metadatas, embeddings)
        return len(ids)

    def _save_state(self, source_type: SourceType, cursor: str | None = None) -> None:
        from datetime import datetime
        state = self._load_state()
        now = datetime.utcnow().isoformat() + "Z"
        new_state = []
        for st in state:
            if st.source_type == source_type:
                new_state.append(SyncState(source_type=source_type, last_sync_at=now, cursor=cursor))
            else:
                new_state.append(st)
        if not any(st.source_type == source_type for st in state):
            new_state.append(SyncState(source_type=source_type, last_sync_at=now, cursor=cursor))
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [{"source_type": s.source_type.value, "last_sync_at": s.last_sync_at, "cursor": s.cursor} for s in new_state]
        self._state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_state(self) -> list[SyncState]:
        if not self._state_path.exists():
            return []
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            out = []
            for s in data:
                if isinstance(s.get("source_type"), str):
                    s["source_type"] = SourceType(s["source_type"])
                out.append(SyncState(**s))
            return out
        except Exception:
            return []

    def get_sync_state(self) -> list[SyncState]:
        return self._load_state()
