"""
RAG 服务：检索 top-k → 组装上下文 → 模板填充 → LLM 生成 → 返回 answer + sources。
"""
from pathlib import Path

from src.core.config import get_settings
from src.core.models import RAGResponse, SearchResultItem, SourceType
from src.services.search_service import SearchService
from src.utils.logging import get_logger

logger = get_logger(__name__)


class RAGService:
    def __init__(self, search_service: SearchService | None = None):
        self._search = search_service or SearchService()
        self._settings = get_settings()
        self._prompt_dir = Path(__file__).resolve().parent.parent.parent / "config" / "prompts"

    def rag(
        self,
        query: str,
        collection_names: list[str] | None = None,
        k: int = 5,
        prompt_template_key: str = "default",
    ) -> RAGResponse:
        if not query.strip():
            return RAGResponse(answer="", sources=[])
        resp = self._search.search(collection_names=collection_names, query=query, k=k, limit=k)
        sources = resp.results
        context = "\n\n---\n\n".join(f"[{i+1}] {s.content}" for i, s in enumerate(sources))
        template = self._load_template(prompt_template_key)
        prompt = template.replace("{context}", context).replace("{query}", query)
        answer = self._call_llm(prompt)
        return RAGResponse(answer=answer, sources=sources)

    def _load_template(self, key: str) -> str:
        path = self._prompt_dir / f"{key}.txt"
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        return "Based on the following context, answer the question. If the context does not contain relevant information, say so.\n\nContext:\n{context}\n\nQuestion: {query}\n\nAnswer:"

    def _call_llm(self, prompt: str) -> str:
        if not self._settings.llm.api_key:
            return "(LLM not configured; set OPENAI_API_KEY or LLM_API_KEY.)"
        llm = self._settings.llm
        try:
            from openai import OpenAI
            client = OpenAI(
                api_key=llm.api_key,
                base_url=llm.base_url,
                timeout=llm.request_timeout,
            )
            r = client.chat.completions.create(
                model=llm.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
            )
            return (r.choices[0].message.content or "").strip()
        except Exception as e:
            logger.exception("LLM call failed: %s", e)
            return f"(Generation failed: {e})"
