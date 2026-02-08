"""
搜索服务：多集合 query、合并去重、分页，返回统一 SearchResponse。
"""
from typing import Any

from src.core.config import get_settings
from src.core.models import SearchResultItem, SearchResponse, SourceType
from src.vector_db.chroma_manager import ChromaManager
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SearchService:
    def __init__(self, chroma: ChromaManager | None = None):
        self._chroma = chroma or ChromaManager()
        self._settings = get_settings()

    def collection_names_for_sources(self, source_types: list[SourceType]) -> list[str]:
        """返回指定数据源对应的、已存在的集合名列表。"""
        names = [self._chroma.collection_name_for_source(st) for st in source_types]
        existing = self._chroma.list_collections()
        return [n for n in names if n in existing]

    def search(
        self,
        collection_names: list[str] | None = None,
        query: str = "",
        k: int = 10,
        filters: dict[str, Any] | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> SearchResponse:
        if not query.strip():
            return SearchResponse(results=[], total=0)
        if not collection_names:
            collection_names = [self._chroma.collection_name_for_source(st) for st in SourceType]
            existing = self._chroma.list_collections()
            collection_names = [c for c in collection_names if c in existing]
        if not collection_names:
            return SearchResponse(results=[], total=0)
        all_results: list[tuple[float, SearchResultItem]] = []
        seen_ids: set[str] = set()
        for coll in collection_names:
            try:
                raw = self._chroma.query(coll, [query], n_results=k * 2, where=filters)
            except Exception as e:
                logger.warning("Query collection %s failed: %s", coll, e)
                continue
            ids = raw.get("ids", [[]])[0]
            docs = raw.get("documents", [[]])[0]
            metas = raw.get("metadatas", [[]])[0]
            dists = raw.get("distances", [[]])[0]
            for i, doc_id in enumerate(ids):
                if doc_id in seen_ids:
                    continue
                seen_ids.add(doc_id)
                meta = metas[i] if i < len(metas) else {}
                dist = dists[i] if i < len(dists) else 0.0
                score = 1.0 / (1.0 + dist) if dist else 1.0
                st = meta.get("source_type", "git")
                try:
                    source_type = SourceType(st)
                except ValueError:
                    source_type = SourceType.GIT
                item = SearchResultItem(
                    id=doc_id,
                    content=docs[i] if i < len(docs) else "",
                    source_type=source_type,
                    source_id=meta.get("source_id", ""),
                    metadata=meta,
                    score=score,
                )
                all_results.append((score, item))
        all_results.sort(key=lambda x: -x[0])
        total = len(all_results)
        page = [item for _, item in all_results[offset : offset + limit]]
        return SearchResponse(results=page, total=total)
