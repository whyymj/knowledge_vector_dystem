"""
质量过滤：过短/过长、重复、无意义、语言检测、敏感信息占位。
"""
import re
from typing import Callable

from src.core.exceptions import ProcessingError
from src.utils.logging import get_logger

logger = get_logger(__name__)

try:
    from langdetect import detect, LangDetectException
except ImportError:
    detect = None
    LangDetectException = Exception


class QualityFilter:
    def __init__(
        self,
        min_length: int = 10,
        max_length: int = 50_000,
        allowed_languages: list[str] | None = None,
        dedup_fingerprint: bool = True,
        sensitive_keywords: list[str] | None = None,
    ):
        self.min_length = min_length
        self.max_length = max_length
        self.allowed_languages = allowed_languages or []
        self.dedup_fingerprint = dedup_fingerprint
        self.sensitive_keywords = sensitive_keywords or []
        self._seen: set[str] = set()

    def _fingerprint(self, text: str) -> str:
        normalized = re.sub(r"\s+", " ", text.strip().lower())
        return normalized[:500]

    def _is_low_quality(self, text: str) -> bool:
        if len(text.strip()) < self.min_length:
            return True
        if len(text) > self.max_length:
            return True
        stripped = text.strip()
        if not stripped or stripped in (".", "-", "*", "..."):
            return True
        if re.match(r"^[\s\W]+$", stripped):
            return True
        return False

    def _contains_sensitive(self, text: str) -> bool:
        lower = text.lower()
        return any(kw.lower() in lower for kw in self.sensitive_keywords)

    def _detect_language(self, text: str) -> str | None:
        if detect is None or not text.strip():
            return None
        try:
            return detect(text[:2000])
        except LangDetectException:
            return None

    def filter(self, texts: list[str]) -> list[str]:
        """返回通过过滤的文本列表（保持顺序，去重仅去连续/重复内容）"""
        result = []
        for t in texts:
            if self._is_low_quality(t):
                continue
            if self.sensitive_keywords and self._contains_sensitive(t):
                continue
            if self.allowed_languages:
                lang = self._detect_language(t)
                if lang and lang not in self.allowed_languages:
                    continue
            if self.dedup_fingerprint:
                fp = self._fingerprint(t)
                if fp in self._seen:
                    continue
                self._seen.add(fp)
            result.append(t)
        return result

    def filter_single(self, text: str) -> bool:
        """单条是否通过"""
        return text in self.filter([text])

    def reset_dedup_cache(self) -> None:
        self._seen.clear()
