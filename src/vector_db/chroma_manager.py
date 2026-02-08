"""
ChromaDB 管理器：封装客户端、集合管理、批量写入与检索。
"""
from __future__ import annotations

import os
from typing import Any

# 国内加速：使用 Hugging Face 镜像，避免 huggingface.co 连接超时
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings as ChromaClientSettings
from sentence_transformers import SentenceTransformer

from src.core.config import get_settings
from src.core.exceptions import VectorStoreError
from src.core.models import SourceType
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SentenceTransformerEmbeddingFunction(EmbeddingFunction):
    """Chroma 使用的 Sentence Transformers 嵌入函数"""

    def __init__(self, model_name: str):
        self._model = SentenceTransformer(model_name)

    def __call__(self, input: Documents) -> Embeddings:
        embeddings = self._model.encode(list(input))
        return [emb.tolist() for emb in embeddings]


class ChromaManager:
    def __init__(self, persist_directory: str | None = None, embedding_model: str | None = None):
        settings = get_settings()
        raw_path = persist_directory or settings.chroma.persist_directory
        # 使用绝对路径，避免因进程 CWD 不同导致上传与统计读写不同目录
        self._persist_directory = os.path.abspath(os.path.expanduser(raw_path))
        self._prefix = settings.chroma.collection_prefix
        self._embedding_model_name = embedding_model or settings.chroma.embedding_model
        self._embedding_function = SentenceTransformerEmbeddingFunction(self._embedding_model_name)
        self._client = chromadb.PersistentClient(
            path=self._persist_directory,
            settings=ChromaClientSettings(anonymized_telemetry=False),
        )
        logger.info(
            "ChromaManager initialized: persist_directory=%s, embedding_model=%s",
            self._persist_directory,
            self._embedding_model_name,
        )

    @property
    def persist_directory(self) -> str:
        """当前使用的 Chroma 持久化目录（绝对路径），便于排查读写是否一致。"""
        return self._persist_directory

    def _collection_name(self, name: str) -> str:
        if name.startswith(self._prefix):
            return name
        return f"{self._prefix}_{name}"

    def get_or_create_collection(self, name: str, metadata: dict[str, Any] | None = None):
        """获取或创建集合。Chroma 要求 collection metadata 非空，空时用占位。"""
        full_name = self._collection_name(name)
        coll_meta = metadata if isinstance(metadata, dict) and metadata else {"_": "1"}
        try:
            return self._client.get_or_create_collection(
                name=full_name,
                embedding_function=self._embedding_function,
                metadata=coll_meta,
            )
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": full_name}) from e

    def delete_collection(self, name: str) -> None:
        full_name = self._collection_name(name)
        try:
            self._client.delete_collection(full_name)
            logger.info("Deleted collection: %s", full_name)
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": full_name}) from e

    def list_collections(self) -> list[str]:
        try:
            names = [c.name for c in self._client.list_collections()]
            return [n for n in names if n.startswith(self._prefix)]
        except Exception as e:
            raise VectorStoreError(str(e)) from e

    def add_documents(
        self,
        collection_name: str,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> None:
        """批量写入文档；若提供 embeddings 则不再用 embedding_function 计算"""
        coll = self.get_or_create_collection(collection_name)
        if not ids or not documents:
            return
        if len(ids) != len(documents):
            raise VectorStoreError("ids and documents length mismatch")
        metadatas = metadatas or [{}] * len(ids)
        if len(metadatas) != len(ids):
            metadatas = [{}] * len(ids)
        safe_metadatas = self._sanitize_metadatas(metadatas)
        try:
            if embeddings is not None:
                coll.add(ids=ids, documents=documents, metadatas=safe_metadatas, embeddings=embeddings)
            else:
                coll.add(ids=ids, documents=documents, metadatas=safe_metadatas)
            full_name = self._collection_name(collection_name)
            logger.debug("Added %d documents to %s", len(ids), full_name)
            # 写入后立即校验条数，便于排查「刷新仍为 0」问题
            try:
                n_now = coll.count()
                if n_now == 0 and len(ids) > 0:
                    logger.warning("Chroma add_documents: %s count is 0 after adding %d items (path=%s)", full_name, len(ids), self._persist_directory)
                else:
                    logger.info("Chroma %s count after add: %d", full_name, n_now)
            except Exception as e2:
                logger.warning("Chroma count check after add: %s", e2)
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e

    def _sanitize_metadatas(self, metadatas: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Chroma 要求每条 metadata 非空，且值仅为 str | int | float | bool（空串替换为 \"_\"）。"""
        safe_metadatas = []
        for m in metadatas:
            if not isinstance(m, dict):
                safe_metadatas.append({"_": "1"})
                continue
            safe = {}
            for k, v in m.items():
                if v is None:
                    continue
                if isinstance(v, (str, int, float, bool)):
                    safe[k] = v if v != "" else "_"
                else:
                    safe[k] = str(v) if str(v) else "_"
            if not safe:
                safe = {"_": "1"}
            safe_metadatas.append(safe)
        return safe_metadatas

    def get_by_ids(
        self,
        collection_name: str,
        ids: list[str],
    ) -> dict[str, Any]:
        """按 id 列表获取文档，返回 ids、documents、metadatas（与 Chroma get 结构一致，已展平为列表）。"""
        if not ids:
            return {"ids": [], "documents": [], "metadatas": []}
        coll = self.get_or_create_collection(collection_name)
        try:
            out = coll.get(ids=ids, include=["documents", "metadatas"])
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e
        # 兼容扁平/嵌套列表（Chroma 可能返回 ids: ["id1"] 或 [["id1"]], documents 同理）
        def _normalize_list(x: Any) -> list:
            if not x:
                return []
            x = list(x) if isinstance(x, (list, tuple)) else [x]
            if not x:
                return []
            if isinstance(x[0], (list, tuple)):
                return list(x[0])  # [["a","b"]] -> ["a","b"]，[["single"]] -> ["single"]
            return x
        rid = _normalize_list(out.get("ids"))
        rdoc = _normalize_list(out.get("documents"))
        rmeta = _normalize_list(out.get("metadatas"))
        return {"ids": rid, "documents": rdoc, "metadatas": rmeta}

    def upsert_documents(
        self,
        collection_name: str,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> None:
        """按 id 覆盖写入：已存在则更新，不存在则新增。"""
        coll = self.get_or_create_collection(collection_name)
        if not ids or not documents:
            return
        if len(ids) != len(documents):
            raise VectorStoreError("ids and documents length mismatch")
        metadatas = metadatas or [{}] * len(ids)
        if len(metadatas) != len(ids):
            metadatas = [{}] * len(ids)
        safe_metadatas = self._sanitize_metadatas(metadatas)
        try:
            if embeddings is not None:
                coll.upsert(ids=ids, documents=documents, metadatas=safe_metadatas, embeddings=embeddings)
            else:
                coll.upsert(ids=ids, documents=documents, metadatas=safe_metadatas)
            full_name = self._collection_name(collection_name)
            logger.info("Upserted %d document(s) to %s", len(ids), full_name)
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e

    def update_document(
        self,
        collection_name: str,
        doc_id: str,
        document: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """更新单条文档：可只更新 document、只更新 metadata 或两者都更新。若 id 不存在则相当于新增。"""
        if document is None and not metadata:
            raise VectorStoreError("至少提供 document 或 metadata 之一")
        coll = self.get_or_create_collection(collection_name)
        existing_doc: str | None = None
        existing_meta: dict[str, Any] | None = None
        try:
            out = coll.get(ids=[doc_id], include=["documents", "metadatas"])
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e
        ids_out = out.get("ids") or []
        if isinstance(ids_out, (list, tuple)) and ids_out and isinstance(ids_out[0], (list, tuple)):
            ids_out = list(ids_out[0]) if ids_out else []
        else:
            ids_out = list(ids_out) if ids_out else []
        if ids_out and ids_out[0] == doc_id:
            docs = out.get("documents") or []
            if isinstance(docs, (list, tuple)) and docs and isinstance(docs[0], (list, tuple)):
                docs = list(docs[0]) if docs else []
            else:
                docs = list(docs) if docs else []
            metas = out.get("metadatas") or []
            if isinstance(metas, (list, tuple)) and metas and isinstance(metas[0], (list, tuple)):
                metas = list(metas[0]) if metas else []
            else:
                metas = list(metas) if metas else []
            if docs:
                existing_doc = docs[0] if isinstance(docs[0], str) else str(docs[0])
            if metas:
                existing_meta = metas[0] if isinstance(metas[0], dict) else {}
        final_doc = document if document is not None else (existing_doc or "")
        final_meta: dict[str, Any] = {}
        if existing_meta:
            final_meta = dict(existing_meta)
        if metadata:
            final_meta.update(metadata)
        self.upsert_documents(collection_name, [doc_id], [final_doc], [final_meta])

    def query(
        self,
        collection_name: str,
        query_texts: list[str],
        n_results: int = 10,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """单集合检索，返回 Chroma 原始格式（ids, documents, metadatas, distances）"""
        coll = self.get_or_create_collection(collection_name)
        try:
            result = coll.query(
                query_texts=query_texts,
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
            return result
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e

    def delete_by_ids(self, collection_name: str, ids: list[str]) -> None:
        coll = self.get_or_create_collection(collection_name)
        try:
            coll.delete(ids=ids)
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e

    def get_collection_stats(self, collection_name: str) -> int:
        """返回集合内文档数量"""
        coll = self.get_or_create_collection(collection_name)
        try:
            return coll.count()
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e

    def get_collection_sample(
        self,
        collection_name: str,
        limit: int = 5,
        include_documents: bool = True,
        document_max_len: int = 200,
    ) -> dict[str, Any]:
        """获取集合内抽样数据，用于查看数据结构（ids、metadatas、metadata 键名、文档长度等）。"""
        coll = self.get_or_create_collection(collection_name)
        try:
            n = coll.count()
        except Exception as e:
            raise VectorStoreError(str(e), {"collection": collection_name}) from e
        if n == 0:
            return {
                "collection_name": self._collection_name(collection_name),
                "count": 0,
                "sample_size": 0,
                "ids": [],
                "metadata_keys": [],
                "metadatas": [],
                "documents_preview": [],
                "document_lengths": [],
            }
        try:
            out = coll.get(limit=limit, offset=0, include=["documents", "metadatas"])
        except TypeError:
            out = coll.get(limit=limit, include=["documents", "metadatas"])
        # 兼容 get() 返回扁平列表或嵌套列表（不同 Chroma 版本）
        def _flatten(x: Any) -> list:
            if not x:
                return []
            if isinstance(x[0], (list, tuple)):
                return list(x[0]) if x else []
            return list(x)
        ids = _flatten(out.get("ids") or [])
        raw_docs = out.get("documents")
        if raw_docs is None:
            documents = [None] * len(ids)
        elif isinstance(raw_docs, (list, tuple)) and raw_docs and isinstance(raw_docs[0], (list, tuple)):
            documents = list(raw_docs[0]) if raw_docs else []
        else:
            documents = list(raw_docs) if raw_docs else []
        if len(documents) < len(ids):
            documents.extend([None] * (len(ids) - len(documents)))
        raw_metas = out.get("metadatas")
        if raw_metas is None:
            metadatas = [{}] * len(ids)
        elif isinstance(raw_metas, (list, tuple)) and raw_metas and isinstance(raw_metas[0], (list, tuple)):
            metadatas = list(raw_metas[0]) if raw_metas else []
        else:
            metadatas = list(raw_metas) if raw_metas else []
        if len(metadatas) < len(ids):
            metadatas.extend([{}] * (len(ids) - len(metadatas)))
        n = len(ids)
        ids = ids[:n]
        documents = documents[:n] if len(documents) > n else documents
        metadatas = metadatas[:n] if len(metadatas) > n else metadatas
        all_meta_keys: set[str] = set()
        for m in metadatas:
            if isinstance(m, dict):
                all_meta_keys.update(m.keys())
        sample_docs = []
        if include_documents and documents:
            for d in documents:
                if d is None:
                    sample_docs.append(None)
                else:
                    sample_docs.append(d[:document_max_len] + ("..." if len(d) > document_max_len else ""))
        return {
            "collection_name": self._collection_name(collection_name),
            "count": coll.count(),
            "sample_size": len(ids),
            "ids": ids,
            "metadata_keys": sorted(all_meta_keys),
            "metadatas": metadatas,
            "documents_preview": sample_docs if include_documents else None,
            "document_lengths": [len(d) if d else 0 for d in documents],
        }

    def collection_name_for_source(self, source_type: SourceType) -> str:
        """根据数据源类型返回默认集合名"""
        return self._collection_name(source_type.value)
