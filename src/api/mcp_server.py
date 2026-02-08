"""
Python MCP Server：暴露 knowledge_search、rag_ask、code_suggest、troubleshoot 等工具，供 Cursor 通过 MCP 调用。
"""
from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from src.core.models import SourceType

mcp = FastMCP(
    "Company Knowledge Vector",
    json_response=True,
)


def _get_services() -> tuple[Any, Any, Any, Any, Any]:
    """懒加载 SearchService、RAGService、CodeAgent、DocsAgent、TroubleshootingAgent。"""
    from src.services.search_service import SearchService
    from src.services.rag_service import RAGService
    from src.agents.code_agent import CodeAgent
    from src.agents.docs_agent import DocsAgent
    from src.agents.troubleshooting_agent import TroubleshootingAgent

    search = SearchService()
    rag = RAGService(search)
    code_agent = CodeAgent(search, rag)
    docs_agent = DocsAgent(search, rag)
    troubleshooting_agent = TroubleshootingAgent(search, rag)
    return search, rag, code_agent, docs_agent, troubleshooting_agent


@mcp.tool()
def knowledge_search(
    query: str,
    source_types: list[str] | None = None,
    k: int = 10,
) -> str:
    """在知识库中做语义搜索。source_types 可选: git, confluence, jira, meeting；空则搜全部。"""
    search, _, _, _, _ = _get_services()
    types = None
    if source_types:
        types = []
        for t in source_types:
            try:
                types.append(SourceType(t))
            except ValueError:
                pass
    if types is not None and not types:
        types = None
    if types:
        colls = search.collection_names_for_sources(types)
        resp = search.search(collection_names=colls if colls else None, query=query, k=k, limit=k)
    else:
        resp = search.search(query=query, k=k, limit=k)
    items = [{"id": r.id, "content": r.content[:500], "source_type": r.source_type.value, "score": r.score} for r in resp.results]
    return str({"total": resp.total, "results": items})


@mcp.tool()
def rag_ask(query: str, k: int = 5) -> str:
    """基于知识库的 RAG 问答：检索相关片段后由 LLM 生成回答。"""
    _, rag, _, _, _ = _get_services()
    resp = rag.rag(query=query, k=k)
    return resp.answer or "(无回答)"


@mcp.tool()
def code_suggest(snippet: str, k: int = 5) -> str:
    """根据代码片段查找相似代码与实现。"""
    _, _, code_agent, _, _ = _get_services()
    resp = code_agent.find_similar_code(snippet, k=k)
    items = [{"content": r.content[:400], "source_id": r.source_id} for r in resp.results]
    return str({"total": resp.total, "results": items})


@mcp.tool()
def troubleshoot(error_log: str, k: int = 5) -> str:
    """根据错误日志匹配历史问题并给出解决建议（RAG）。"""
    _, _, _, _, troubleshooting_agent = _get_services()
    resp = troubleshooting_agent.suggest_solutions(error_log, k=k)
    return resp.answer or "(无法生成建议)"


@mcp.tool()
def search_docs(query: str, k: int = 10) -> str:
    """在文档知识库中搜索。"""
    _, _, _, docs_agent, _ = _get_services()
    resp = docs_agent.search_docs(query, k=k)
    items = [{"content": r.content[:400], "source_type": r.source_type.value} for r in resp.results]
    return str({"total": resp.total, "results": items})


@mcp.tool()
def suggest_best_practice(topic: str, k: int = 3) -> str:
    """针对主题给出最佳实践建议（RAG）。"""
    _, _, code_agent, _, _ = _get_services()
    return code_agent.suggest_best_practice(topic, k=k)


@mcp.resource("knowledge://stats")
def get_stats() -> str:
    """系统统计：集合列表及文档数。"""
    from src.vector_db.chroma_manager import ChromaManager
    from pathlib import Path
    from src.core.config import get_settings

    chroma = ChromaManager()
    settings = get_settings()
    state_path = Path(settings.chroma.persist_directory) / "sync_state.json"
    collections = chroma.list_collections()
    stats = []
    for c in collections:
        try:
            n = chroma.get_collection_stats(c)
            stats.append({"name": c, "count": n})
        except Exception:
            stats.append({"name": c, "count": -1})
    sync_state = []
    if state_path.exists():
        import json
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            sync_state = data
        except Exception:
            pass
    return str({"collections": stats, "sync_state": sync_state})


if __name__ == "__main__":
    mcp.run(transport="stdio")
