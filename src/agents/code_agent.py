"""
CodeAgent：相似代码搜索、最佳实践建议。
"""
from src.core.models import SearchResponse, SourceType
from src.services.search_service import SearchService
from src.services.rag_service import RAGService
from src.utils.logging import get_logger

logger = get_logger(__name__)


class CodeAgent:
    def __init__(self, search_service: SearchService | None = None, rag_service: RAGService | None = None):
        self._search = search_service or SearchService()
        self._rag = rag_service or RAGService(self._search)

    def find_similar_code(self, snippet: str, k: int = 5) -> SearchResponse:
        colls = self._search.collection_names_for_sources([SourceType.GIT])
        return self._search.search(collection_names=colls if colls else None, query=snippet, k=k)

    def suggest_best_practice(self, topic: str, k: int = 3) -> str:
        resp = self._rag.rag(query=f"Best practice for: {topic}", k=k, prompt_template_key="default")
        return resp.answer
