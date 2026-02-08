"""
嵌入处理：封装 Sentence Transformers，支持批量与简单缓存、耗时统计。
"""
import hashlib
import os
import time
from typing import Any

# 国内加速：使用 Hugging Face 镜像，避免 huggingface.co 连接超时
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from sentence_transformers import SentenceTransformer

from src.core.config import get_settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


class EmbeddingProcessor:
    def __init__(self, model_name: str | None = None, use_cache: bool = True):
        settings = get_settings()
        self._model_name = model_name or settings.chroma.embedding_model
        self._model = SentenceTransformer(self._model_name)
        self._cache: dict[str, list[float]] = {} if use_cache else None
        self._encode_times: list[float] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._cache is not None:
            out = []
            to_compute = []
            indices = []
            for i, t in enumerate(texts):
                key = hashlib.sha256(t.encode()).hexdigest()
                if key in self._cache:
                    out.append((i, self._cache[key]))
                else:
                    to_compute.append((i, t, key))
            if to_compute:
                to_embed = [t for _, t, _ in to_compute]
                t0 = time.perf_counter()
                embeddings = self._model.encode(to_embed).tolist()
                elapsed = time.perf_counter() - t0
                self._encode_times.append(elapsed)
                for (idx, _, key), emb in zip(to_compute, embeddings):
                    emb_list = emb if isinstance(emb, list) else emb.tolist()
                    self._cache[key] = emb_list
                    out.append((idx, emb_list))
            out.sort(key=lambda x: x[0])
            return [x[1] for x in out]
        t0 = time.perf_counter()
        result = self._model.encode(texts)
        elapsed = time.perf_counter() - t0
        self._encode_times.append(elapsed)
        if hasattr(result, "tolist"):
            return [r.tolist() for r in result]
        return list(result)

    def embed_query(self, text: str) -> list[float]:
        embs = self.embed_documents([text])
        return embs[0] if embs else []

    def get_stats(self) -> dict[str, Any]:
        if not self._encode_times:
            return {"encode_calls": 0, "avg_seconds": 0.0}
        return {
            "encode_calls": len(self._encode_times),
            "avg_seconds": sum(self._encode_times) / len(self._encode_times),
        }
