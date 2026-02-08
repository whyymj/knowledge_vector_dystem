"""
TroubleshootingAgent：错误日志匹配、解决方案推荐、预防建议。
"""
from src.core.models import RAGResponse, SearchResponse
from src.services.search_service import SearchService
from src.services.rag_service import RAGService
from src.utils.logging import get_logger

logger = get_logger(__name__)


class TroubleshootingAgent:
    def __init__(self, search_service: SearchService | None = None, rag_service: RAGService | None = None):
        self._search = search_service or SearchService()
        self._rag = rag_service or RAGService(self._search)

    def match_error(self, log_snippet: str, k: int = 5) -> SearchResponse:
        return self._search.search(query=log_snippet[:2000], k=k)

    def suggest_solutions(self, error_context: str, k: int = 5) -> RAGResponse:
        return self._rag.rag(
            query=f"Similar error or issue and how to fix:\n{error_context[:1500]}",
            k=k,
        )
