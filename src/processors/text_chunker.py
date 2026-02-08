"""
文本分块：按段落/标题、代码按函数/类，支持重叠与可配置大小。
"""
import re
from dataclasses import dataclass
from typing import Literal

from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ChunkConfig:
    chunk_size: int = 512
    overlap: int = 50
    separator: str = "\n\n"
    mode: Literal["text", "code", "auto"] = "auto"


class TextChunker:
    def __init__(self, config: ChunkConfig | None = None):
        self.config = config or ChunkConfig()

    def chunk_text(self, text: str, mode: Literal["text", "code", "auto"] | None = None) -> list[str]:
        """分块入口；mode 为 auto 时根据内容启发式选择 text/code"""
        mode = mode or self.config.mode
        if mode == "auto":
            mode = "code" if self._looks_like_code(text) else "text"
        if mode == "code":
            return self._chunk_code(text)
        return self._chunk_by_separator(text)

    def _looks_like_code(self, text: str) -> bool:
        if not text.strip():
            return False
        code_indicators = ["def ", "class ", "import ", "function ", "=>", "{}", "();", "async "]
        return any(ind in text[:2000] for ind in code_indicators)

    def _chunk_by_separator(self, text: str) -> list[str]:
        """按段落/分隔符分割，带重叠"""
        if not text.strip():
            return []
        parts = text.split(self.config.separator)
        chunks = []
        current = []
        current_len = 0
        for p in parts:
            p_stripped = p.strip()
            if not p_stripped:
                continue
            seg_len = len(p_stripped) + len(self.config.separator)
            if current_len + seg_len > self.config.chunk_size and current:
                chunk = self.config.separator.join(current).strip()
                if chunk:
                    chunks.append(chunk)
                overlap_text = self.config.separator.join(current[-2:]) if len(current) >= 2 else current[-1]
                overlap_len = min(self.config.overlap, len(overlap_text))
                if overlap_len > 0 and len(current) > 1:
                    overlap_part = overlap_text[-overlap_len:]
                    current = [overlap_part] if overlap_part.strip() else []
                    current_len = len(overlap_part)
                else:
                    current = []
                    current_len = 0
            current.append(p_stripped)
            current_len += seg_len
        if current:
            chunk = self.config.separator.join(current).strip()
            if chunk:
                chunks.append(chunk)
        return chunks

    def _chunk_code(self, text: str) -> list[str]:
        """按函数/类或行块分割代码"""
        if not text.strip():
            return []
        # 尝试按 def/class 边界分割（Python 风格，其他语言也常见）
        pattern = r"^(\s*(?:def|class|async\s+def)\s+\w+.*?)(?=^(?:\s*(?:def|class|async\s+def)\s+)|\Z)"
        matches = list(re.finditer(pattern, text, re.MULTILINE | re.DOTALL))
        if matches:
            chunks = [m.group(1).strip() for m in matches if m.group(1).strip()]
            if chunks:
                return chunks
        # 否则按固定大小行块
        lines = text.split("\n")
        chunks = []
        current = []
        current_len = 0
        for line in lines:
            line_len = len(line) + 1
            if current_len + line_len > self.config.chunk_size and current:
                chunks.append("\n".join(current))
                overlap_lines = current[-max(1, self.config.overlap // 40) :]
                current = overlap_lines
                current_len = sum(len(l) + 1 for l in current)
            current.append(line)
            current_len += line_len
        if current:
            chunks.append("\n".join(current))
        return chunks
