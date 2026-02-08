"""
数据模型：DocumentChunk、API 请求/响应等，供 API 与 MCP 共用。
"""
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    GIT = "git"
    CONFLUENCE = "confluence"
    JIRA = "jira"
    MEETING = "meeting"
    LOCAL = "local"  # 本地目录文件


class DocumentChunk(BaseModel):
    id: str = Field(..., description="唯一 ID，用于去重与更新")
    source_type: SourceType = Field(..., description="数据源类型")
    source_id: str = Field(default="", description="源内 ID，如 commit hash、page id、issue key")
    content: str = Field(..., description="文本内容")
    metadata: dict[str, Any] = Field(default_factory=dict, description="元数据")
    language: str | None = Field(default=None, description="语言代码")


# ----- Ingest -----
class IngestOptions(BaseModel):
    since_commit: str | None = None
    since_updated: str | None = None
    repo_path: str | None = None
    space_keys: list[str] | None = None
    jql: str | None = None
    meeting_path: str | None = None
    local_path: str | None = None  # 本地文件目录，空则用配置的 DS_LOCAL_FILES_PATH


class IngestRequest(BaseModel):
    source_type: SourceType = Field(..., description="要摄入的数据源")
    options: IngestOptions | None = Field(default_factory=IngestOptions)


class IngestResponse(BaseModel):
    success: bool = True
    chunks_ingested: int = 0
    collection_name: str = ""
    message: str = ""


# ----- Search -----
class SearchRequest(BaseModel):
    query: str = Field(..., description="搜索查询")
    source_types: list[SourceType] | None = Field(default=None, description="限定数据源，空则全部")
    k: int = Field(default=10, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    where: dict[str, Any] | None = Field(default=None, description="Chroma metadata 过滤")


class SearchResultItem(BaseModel):
    id: str
    content: str
    source_type: SourceType
    source_id: str
    metadata: dict[str, Any]
    score: float | None = None


class SearchResponse(BaseModel):
    results: list[SearchResultItem] = Field(default_factory=list)
    total: int = 0


# ----- RAG -----
class RAGRequest(BaseModel):
    query: str = Field(..., description="用户问题")
    collection_names: list[str] | None = Field(default=None, description="限定集合，空则默认集合")
    k: int = Field(default=5, ge=1, le=20)
    prompt_template_key: str = Field(default="default", description="Prompt 模板 key")


class RAGResponse(BaseModel):
    answer: str = Field(default="", description="生成的回答")
    sources: list[SearchResultItem] = Field(default_factory=list, description="引用来源")


# ----- Stats -----
class CollectionStats(BaseModel):
    name: str
    count: int


class SyncState(BaseModel):
    source_type: SourceType
    last_sync_at: str | None = None
    cursor: str | None = None


class StatsResponse(BaseModel):
    collections: list[CollectionStats] = Field(default_factory=list)
    sync_state: list[SyncState] = Field(default_factory=list)
    persist_directory: str | None = Field(default=None, description="Chroma 数据目录（绝对路径），便于排查读写是否一致")


# ----- 集合内文档修改 -----
class UpdateDocumentRequest(BaseModel):
    collection_name: str = Field(..., description="集合名，如 company_knowledge_local")
    id: str = Field(..., description="文档 id")
    document: str | None = Field(default=None, description="新文本内容，不传则保留原内容")
    metadata: dict[str, Any] | None = Field(default=None, description="新 metadata，与原有合并；不传则保留原 metadata")
