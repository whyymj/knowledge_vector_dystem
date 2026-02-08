"""
FastAPI 应用：CORS、全局异常处理、路由（ingest/search/rag/stats/sync/cleanup）。
"""
# 必须在最早设置：国内使用 Hugging Face 镜像，避免 sentence_transformers 下载超时
import os
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import get_settings
from src.core.exceptions import (
    CompanyKnowledgeError,
    ConfigError,
    ExtractorError,
    ProcessingError,
    SyncError,
    VectorStoreError,
)
from src.core.models import (
    DocumentChunk,
    IngestRequest,
    IngestResponse,
    RAGRequest,
    RAGResponse,
    SearchRequest,
    SearchResponse,
    SourceType,
    StatsResponse,
    SyncState,
    CollectionStats,
    UpdateDocumentRequest,
)
from src.vector_db.chroma_manager import ChromaManager
from src.services.search_service import SearchService
from src.services.sync_service import SyncService
from src.services.rag_service import RAGService
from src.utils.logging import get_logger

logger = get_logger(__name__)

# 全局依赖实例（在 lifespan 中初始化）
_chroma: ChromaManager | None = None
_search_service: SearchService | None = None
_sync_service: SyncService | None = None
_rag_service: RAGService | None = None


def get_chroma() -> ChromaManager:
    if _chroma is None:
        raise RuntimeError("ChromaManager not initialized")
    return _chroma


def get_search_service() -> SearchService:
    if _search_service is None:
        raise RuntimeError("SearchService not initialized")
    return _search_service


def get_sync_service() -> SyncService:
    if _sync_service is None:
        raise RuntimeError("SyncService not initialized")
    return _sync_service


def get_rag_service() -> RAGService:
    if _rag_service is None:
        raise RuntimeError("RAGService not initialized")
    return _rag_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _chroma, _search_service, _sync_service, _rag_service
    settings = get_settings()
    _chroma = ChromaManager()
    _search_service = SearchService(_chroma)
    _sync_service = SyncService(_chroma)
    _rag_service = RAGService(_search_service)
    logger.info("API dependencies initialized")
    yield
    _chroma = _search_service = _sync_service = _rag_service = None


app = FastAPI(title="Company Knowledge Vector API", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(VectorStoreError)
async def vector_store_error_handler(request, exc: VectorStoreError):
    raise HTTPException(status_code=503, detail={"message": exc.message, "details": exc.details})


@app.exception_handler(ExtractorError)
async def extractor_error_handler(request, exc: ExtractorError):
    raise HTTPException(status_code=502, detail={"message": exc.message, "details": exc.details})


@app.exception_handler(ConfigError)
async def config_error_handler(request, exc: ConfigError):
    raise HTTPException(status_code=500, detail={"message": exc.message, "details": exc.details})


@app.exception_handler(ProcessingError)
async def processing_error_handler(request, exc: ProcessingError):
    raise HTTPException(status_code=500, detail={"message": exc.message, "details": exc.details})


@app.exception_handler(SyncError)
async def sync_error_handler(request, exc: SyncError):
    raise HTTPException(status_code=502, detail={"message": exc.message, "details": exc.details})


@app.exception_handler(CompanyKnowledgeError)
async def company_knowledge_error_handler(request, exc: CompanyKnowledgeError):
    raise HTTPException(status_code=500, detail={"message": exc.message, "details": exc.details})


# ----- Routes -----


@app.get("/health")
async def health():
    """健康检查，供 Docker / 负载均衡 / 监控使用。"""
    return {"status": "ok", "service": "company-knowledge-vector-api"}


@app.post("/ingest", response_model=IngestResponse)
async def ingest(
    body: IngestRequest,
    sync: SyncService = Depends(get_sync_service),
):
    """摄入指定数据源到向量库。"""
    options = body.options.model_dump(exclude_none=True) if body.options else {}
    try:
        n = sync.sync_source(body.source_type, options)
        coll_name = sync._chroma.collection_name_for_source(body.source_type)
        return IngestResponse(success=True, chunks_ingested=n, collection_name=coll_name, message="ok")
    except SyncError:
        raise
    except Exception as e:
        logger.exception("Ingest failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


def _safe_metadata_value(v: str | int | float | bool) -> str | int | float | bool:
    """Chroma 仅支持 str/int/float/bool。"""
    if isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def _decode_upload_bytes(raw: bytes) -> str:
    """上传文件解码：优先 UTF-8，失败时尝试 GB18030（兼容 GBK/中文 .txt）；去除 BOM。"""
    if not raw:
        return ""
    def _strip_bom(s: str) -> str:
        s = s.strip()
        if s.startswith("\ufeff"):
            s = s[1:].strip()
        return s
    try:
        text = raw.decode("utf-8", errors="strict")
        return _strip_bom(text)
    except UnicodeDecodeError:
        pass
    try:
        text = raw.decode("gb18030", errors="ignore")
        t = _strip_bom(text)
        if t:
            return t
    except Exception:
        pass
    return _strip_bom(raw.decode("utf-8", errors="ignore"))


@app.post("/ingest/upload", response_model=IngestResponse)
async def ingest_upload(
    files: list[UploadFile] = File(default=[], description="上传的文件列表，form 字段名须为 files"),
    metadata: str | None = Form(default=None, description="可选，JSON 对象字符串，如 {\"channel\":\"web\",\"project\":\"docs\"}，与配置 default_metadata 合并"),
    sync: SyncService = Depends(get_sync_service),
    settings=Depends(get_settings),
):
    """通过上传文件摄入到本地文件集合。每条文档 metadata = path/file/upload + 配置 default_metadata + 请求 metadata。"""
    if not files:
        raise HTTPException(
            status_code=400,
            detail="请至少上传一个文件（前端需使用 FormData，字段名 files，多文件多次 append('files', file)）",
        )
    upload_cfg = settings.upload
    allowed = set(e.lower() for e in upload_cfg.allowed_extensions)
    max_bytes = upload_cfg.max_bytes_per_file
    max_content = upload_cfg.max_content_length
    base_meta: dict[str, str | int | float | bool] = {
        "path": "",
        "file": "",
        "upload": True,
    }
    default_meta = {k: _safe_metadata_value(v) for k, v in (upload_cfg.default_metadata or {}).items()}
    request_meta: dict[str, str | int | float | bool] = {}
    if metadata and metadata.strip():
        try:
            import json as _json
            raw = _json.loads(metadata)
            if isinstance(raw, dict):
                request_meta = {k: _safe_metadata_value(v) for k, v in raw.items()}
        except Exception:
            pass
    chunks: list[DocumentChunk] = []
    logger.info("Upload: received %s file(s)", len(files))
    for i, f in enumerate(files):
        name = getattr(f, "filename", None) or ""
        if not name.strip():
            name = f"upload_{i}.txt"
            logger.info("Upload: file[%s] has no filename, use fallback %s", i, name)
        suf = (name[name.rfind(".") :].lower() if "." in name else "") or ""
        if suf not in allowed:
            logger.info("Upload: skip file[%s] %s (ext %s not in allowed)", i, name, suf or "(none)")
            continue
        try:
            raw = await f.read()
            logger.info("Upload: file[%s] %s raw_len=%s", i, name, len(raw))
            if len(raw) > max_bytes:
                logger.warning("File too large, skip: %s", name)
                continue
            text = _decode_upload_bytes(raw)
        except Exception as e:
            logger.warning("Read file failed %s: %s", name, e)
            continue
        if not text or not text.strip():
            logger.warning("Upload: file[%s] %s decode empty (raw_len=%s)", i, name, len(raw))
            continue
        chunk_id = f"upload_{name.replace('/', '_').replace(' ', '_')}"
        doc_meta = {**base_meta, "path": name, "file": name, **default_meta, **request_meta}
        chunks.append(
            DocumentChunk(
                id=chunk_id,
                source_type=SourceType.LOCAL,
                source_id=name,
                content=text[:max_content],
                metadata=doc_meta,
            )
        )
    if not chunks:
        logger.warning("Upload: no chunks built from %s file(s)", len(files))
        raise HTTPException(status_code=400, detail="没有可处理的文本文件，请上传 .txt/.md/.py/.json 等")
    total_len = sum(len(c.content) for c in chunks)
    logger.info("Upload: built %s chunk(s), total content len=%s, calling ingest_documents", len(chunks), total_len)
    try:
        n = sync.ingest_documents(chunks)
        logger.info("Upload: ingest_documents returned n=%s", n)
        if n == 0 and chunks:
            c0 = chunks[0]
            logger.warning(
                "Upload: n=0 but had %s chunk(s). First chunk id=%s content_len=%s strip_len=%s",
                len(chunks), c0.id, len(c0.content or ""), len((c0.content or "").strip()),
            )
        coll_name = sync._chroma.collection_name_for_source(SourceType.LOCAL)
        msg = "ok" if n else "未摄入任何条，请检查文件内容非空且为 UTF-8/GBK 文本；若确认无误请查看后端日志"
        return IngestResponse(success=True, chunks_ingested=n, collection_name=coll_name, message=msg)
    except Exception as e:
        logger.exception("Upload ingest failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/search", response_model=SearchResponse)
async def search(
    query: str = Query(..., description="搜索查询"),
    source_types: str | None = Query(None, description="逗号分隔: git,confluence,jira,meeting"),
    k: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    svc: SearchService = Depends(get_search_service),
):
    """语义搜索知识库。"""
    types = None
    if source_types:
        types = []
        for t in source_types.split(","):
            t = t.strip().lower()
            if t:
                try:
                    types.append(SourceType(t))
                except ValueError:
                    pass
    coll_names = None
    if types:
        coll_names = svc.collection_names_for_sources(types)
        if not coll_names:
            return SearchResponse(results=[], total=0)
    resp = svc.search(collection_names=coll_names, query=query, k=k, offset=offset, limit=limit)
    return resp


@app.get("/rag", response_model=RAGResponse)
async def rag_get(
    query: str = Query(..., description="用户问题"),
    k: int = Query(5, ge=1, le=20),
    prompt_template_key: str = Query("default"),
    svc: RAGService = Depends(get_rag_service),
):
    """RAG 问答（GET）。"""
    if not query.strip():
        return RAGResponse(answer="", sources=[])
    return svc.rag(query=query, collection_names=None, k=k, prompt_template_key=prompt_template_key)


@app.post("/rag", response_model=RAGResponse)
async def rag_post(
    body: RAGRequest,
    svc: RAGService = Depends(get_rag_service),
):
    """RAG 问答（POST，body 指定 query/k/collection_names/prompt_template_key）。"""
    if not body.query.strip():
        return RAGResponse(answer="", sources=[])
    return svc.rag(
        query=body.query,
        collection_names=body.collection_names,
        k=body.k,
        prompt_template_key=body.prompt_template_key,
    )


@app.get("/stats", response_model=StatsResponse)
async def stats(
    chroma: ChromaManager = Depends(get_chroma),
    sync: SyncService = Depends(get_sync_service),
):
    """集合文档数与同步状态。始终包含各数据源对应集合（含本地/上传），便于上传后直接看到文档数。"""
    from pathlib import Path
    import json

    listed = chroma.list_collections()
    # 合并「已有集合」与「各数据源默认集合名」，避免上传后因 list 时序问题看不到 company_knowledge_local
    all_names = sorted(set(listed) | {chroma.collection_name_for_source(st) for st in SourceType})
    coll_stats = [CollectionStats(name=c, count=chroma.get_collection_stats(c)) for c in all_names]
    state_path = Path(settings.chroma.persist_directory).resolve() / "sync_state.json"
    persist_dir = chroma.persist_directory
    sync_state: list[SyncState] = []
    if state_path.exists():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            for s in data:
                sync_state.append(
                    SyncState(
                        source_type=SourceType(s["source_type"]),
                        last_sync_at=s.get("last_sync_at"),
                        cursor=s.get("cursor"),
                    )
                )
        except Exception:
            pass
    return StatsResponse(collections=coll_stats, sync_state=sync_state, persist_directory=persist_dir)


def _collection_sample_impl(
    collection_name: str,
    limit: int,
    chroma: ChromaManager,
):
    try:
        return chroma.get_collection_sample(
            collection_name,
            limit=limit,
            include_documents=True,
            document_max_len=200,
        )
    except Exception as e:
        logger.warning("Collection sample failed: %s", e)
        err_msg = str(e)
        if "not found" in err_msg.lower() or "does not exist" in err_msg.lower():
            raise HTTPException(status_code=404, detail=err_msg)
        raise HTTPException(status_code=500, detail=err_msg)


@app.get("/collection/sample")
@app.get("/api/collection/sample")
@app.get("/collection-sample")
@app.get("/api/collection-sample")
async def collection_sample(
    collection_name: str = Query(..., description="集合名，如 company_knowledge_local"),
    limit: int = Query(5, ge=1, le=50, description="抽样条数"),
    chroma: ChromaManager = Depends(get_chroma),
):
    """查看集合中的数据结构：抽样返回 ids、metadatas、metadata 键名、文档预览与长度。多路径兼容代理与直连。"""
    return _collection_sample_impl(collection_name, limit, chroma)


@app.post("/sync")
async def sync_trigger(
    source_type: str = Query(..., description="git|confluence|jira|meeting|local|all"),
    options: str | None = Query(None, description="JSON 字符串，如 {\"since_commit\": \"abc\"}"),
    svc: SyncService = Depends(get_sync_service),
):
    """触发同步。source_type=all 时依次同步所有已配置源。"""
    import json as _json
    opts: dict[str, Any] = {}
    if options:
        try:
            opts = _json.loads(options)
        except _json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid options JSON")
    if source_type == "all":
        total = 0
        for st in SourceType:
            try:
                total += svc.sync_source(st, opts)
            except Exception as e:
                logger.warning("Sync %s failed: %s", st, e)
        return {"synced": total, "message": "ok"}
    try:
        st = SourceType(source_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown source_type: {source_type}")
    n = svc.sync_source(st, opts)
    return {"chunks_ingested": n, "source_type": source_type}


@app.get("/collection/document", response_model=dict)
@app.get("/api/collection/document", response_model=dict)
@app.get("/collection-document", response_model=dict)
@app.get("/api/collection-document", response_model=dict)
async def get_document(
    collection_name: str = Query(..., description="集合名"),
    id: str | None = Query(None, description="文档 id（与 doc_id 二选一）"),
    doc_id: str | None = Query(None, description="文档 id，与 id 等价"),
    chroma: ChromaManager = Depends(get_chroma),
):
    """按 id 获取单条文档的完整内容与 metadata，用于编辑回填。"""
    doc_id_param = id or doc_id
    if not doc_id_param:
        raise HTTPException(status_code=400, detail="请提供查询参数 id 或 doc_id")
    try:
        out = chroma.get_by_ids(collection_name=collection_name, ids=[doc_id_param])
    except VectorStoreError as e:
        raise HTTPException(status_code=400, detail=e.message)
    ids_out = out.get("ids") or []
    docs = out.get("documents") or []
    metas = out.get("metadatas") or []
    if not ids_out or (ids_out[0] if ids_out else None) != doc_id_param:
        logger.warning(
            "get_document 404: collection_name=%s, requested_id=%s, ids_returned=%s",
            collection_name,
            doc_id_param,
            ids_out[:5] if ids_out else [],
        )
        raise HTTPException(
            status_code=404,
            detail=f"文档不存在（集合: {collection_name}, id: {doc_id_param}）",
        )
    document = (docs[0] if docs else "") or ""
    metadata = (metas[0] if metas and isinstance(metas[0], dict) else {}) or {}
    return {"id": doc_id_param, "collection_name": collection_name, "document": document, "metadata": metadata}


@app.put("/collection/document", response_model=dict)
async def update_document(
    body: UpdateDocumentRequest,
    chroma: ChromaManager = Depends(get_chroma),
):
    """按 id 更新集合内单条文档：可只更新 document、只更新 metadata 或两者都更新。若 id 不存在则相当于新增一条。"""
    if body.document is None and not body.metadata:
        raise HTTPException(status_code=400, detail="至少提供 document 或 metadata 之一")
    try:
        chroma.update_document(
            collection_name=body.collection_name,
            doc_id=body.id,
            document=body.document,
            metadata=body.metadata,
        )
        return {"updated": body.id, "collection_name": body.collection_name}
    except VectorStoreError as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        logger.exception("Update document failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/collection/document", response_model=dict)
async def delete_document(
    collection_name: str = Query(..., description="集合名"),
    id: str | None = Query(None, description="要删除的文档 id（与 ids 二选一）"),
    ids: str | None = Query(None, description="逗号分隔的多个 id，与 id 二选一"),
    chroma: ChromaManager = Depends(get_chroma),
):
    """按 id 删除集合内一条或多条文档。"""
    if not id and not ids:
        raise HTTPException(status_code=400, detail="请提供 id 或 ids")
    if id and ids:
        raise HTTPException(status_code=400, detail="请只提供 id 或 ids 其一")
    to_delete = [id.strip()] if id else [x.strip() for x in ids.split(",") if x.strip()]
    if not to_delete:
        raise HTTPException(status_code=400, detail="没有有效的 id")
    try:
        chroma.delete_by_ids(collection_name=collection_name, ids=to_delete)
        return {"deleted": to_delete, "collection_name": collection_name}
    except Exception as e:
        logger.exception("Delete document failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/cleanup")
async def cleanup(
    collection_name: str | None = Query(None),
    source_type: str | None = Query(None),
    chroma: ChromaManager = Depends(get_chroma),
):
    """按集合名或数据源类型删除集合。"""
    if not collection_name and not source_type:
        raise HTTPException(status_code=400, detail="Provide collection_name or source_type")
    if collection_name and source_type:
        raise HTTPException(status_code=400, detail="Provide only one of collection_name or source_type")
    if collection_name:
        name = chroma._collection_name(collection_name)
    else:
        st = SourceType(source_type)
        name = chroma.collection_name_for_source(st)
    try:
        chroma.delete_collection(name)
        return {"deleted": name}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))
