"""
自定义异常，便于 API 统一映射为 HTTP 状态码。
"""


class CompanyKnowledgeError(Exception):
    """基类"""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConfigError(CompanyKnowledgeError):
    """配置错误"""


class VectorStoreError(CompanyKnowledgeError):
    """向量存储错误（ChromaDB 等）"""


class ExtractorError(CompanyKnowledgeError):
    """数据提取器错误"""


class ProcessingError(CompanyKnowledgeError):
    """数据处理错误（分块、嵌入、过滤）"""


class SyncError(CompanyKnowledgeError):
    """同步服务错误"""
