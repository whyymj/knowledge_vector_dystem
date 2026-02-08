"""
DocsAgent：文档搜索、相关概念、使用示例查找。
"""
from src.core.models import SearchResponse
from src.services.search_service import SearchService
from src.services.rag_service import RAGService
from src.utils.logging import get_logger

logger = get_logger(__name__)


class DocsAgent:
    def __init__(self, search_service: SearchService | None = None, rag_service: RAGService | None = None):
        self._search = search_service or SearchService()
        self._rag = rag_service or RAGService(self._search)

    def search_docs(self, query: str, k: int = 10) -> SearchResponse:
        return self._search.search(query=query, k=k)

    def get_related_concepts(self, term: str, k: int = 5) -> SearchResponse:
        return self._search.search(query=f"concept definition explanation {term}", k=k)

    def find_examples(self, keyword: str, k: int = 5) -> SearchResponse:
        return self._search.search(query=f"example usage sample code {keyword}", k=k)
