"""
配置管理：优先从 config/settings.yaml 加载正式配置，.env 与环境变量可覆盖。
"""
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_SETTINGS_YAML = _PROJECT_ROOT / "config" / "settings.yaml"


def _load_yaml_config() -> dict[str, Any]:
    """从 config/settings.yaml 加载正式配置，缺失或解析失败时返回空 dict。"""
    if not _SETTINGS_YAML.exists():
        return {}
    try:
        data = yaml.safe_load(_SETTINGS_YAML.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


class ChromaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CHROMA_", env_nested_delimiter="__")
    persist_directory: str = Field(default="./data/chroma", description="ChromaDB 持久化目录")
    collection_prefix: str = Field(default="company_knowledge", description="集合名称前缀")
    embedding_model: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        description="Sentence Transformers 嵌入模型",
    )


class DataSourceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DS_", env_nested_delimiter="__")
    git_repo_path: str | None = Field(default=None, description="Git 仓库路径，空则使用当前目录")
    git_file_extensions: list[str] = Field(
        default=[".py", ".md", ".ts", ".tsx", ".js", ".jsx", ".java", ".go", ".rs"],
        description="Git 提取时包含的文件扩展名",
    )
    confluence_base_url: str = Field(default="", description="Confluence 实例 base URL")
    confluence_token: str = Field(default="", description="Confluence API token")
    confluence_space_keys: list[str] = Field(default_factory=list, description="要同步的 Confluence 空间 key")
    jira_base_url: str = Field(default="", description="Jira 实例 base URL")
    jira_token: str = Field(default="", description="Jira API token")
    jira_jql: str = Field(default="order by updated DESC", description="Jira 查询 JQL")
    meeting_records_path: str = Field(default="./data/meetings", description="会议记录文件或目录路径")
    local_files_path: str = Field(default="./data/local_docs", description="本地文件摄入的目录路径")
    local_file_extensions: list[str] = Field(
        default=[".txt", ".md", ".py", ".json", ".yaml", ".yml", ".rst", ".csv"],
        description="本地文件摄入包含的扩展名",
    )


class UploadSettings(BaseSettings):
    """上传文件摄入相关配置。"""
    model_config = SettingsConfigDict(env_prefix="UPLOAD_", env_nested_delimiter="__")
    allowed_extensions: list[str] = Field(
        default=[".txt", ".md", ".py", ".json", ".yaml", ".yml", ".rst", ".csv"],
        description="允许上传的扩展名（仅这些会写入向量库）",
    )
    max_bytes_per_file: int = Field(
        default=5 * 1024 * 1024,
        ge=1024,
        le=50 * 1024 * 1024,
        description="单文件最大字节数，默认 5MB",
    )
    max_content_length: int = Field(
        default=50000,
        ge=1000,
        le=500000,
        description="单文件内容截断长度（字符），超出部分丢弃",
    )
    default_metadata: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
        description="为每条上传文档附加的默认 metadata（键值须为 str/int/float/bool，便于 Chroma 存储与过滤）",
    )


class APISettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_", env_nested_delimiter="__")
    host: str = Field(default="0.0.0.0", description="API 监听地址")
    port: int = Field(default=8000, description="API 端口")
    cors_origins: list[str] = Field(default=["*"], description="CORS 允许的源")


class LLMSettings(BaseSettings):
    """大模型配置：API Key、Base URL、模型名及生成参数。优先读 LLM_*，其次 OPENAI_API_KEY。"""
    model_config = SettingsConfigDict(
        env_prefix="LLM_",
        env_nested_delimiter="__",
        extra="ignore",
        populate_by_name=True,
    )
    # 认证与端点
    api_key: str = Field(default="", description="API Key（OpenAI 或兼容接口）")
    base_url: str | None = Field(default=None, description="API Base URL，兼容 OpenAI 格式，空则用官方默认")
    openai_api_key: str | None = Field(default=None, description="兼容：OPENAI_API_KEY 环境变量，未设 LLM_API_KEY 时使用")
    # 模型（provider 仅用于标识，请求仍走 OpenAI 兼容接口）
    provider: str | None = Field(default=None, description="厂商标识，如 deepseek、openai，仅用于日志/展示")
    model: str = Field(default="deepseek-chat", description="调用的模型名，如 deepseek-chat、gpt-4o-mini 等")
    # 生成参数
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="采样温度，越高越随机")
    max_tokens: int = Field(default=2048, ge=1, le=128000, description="单次回复最大 token 数")
    request_timeout: float = Field(default=60.0, gt=0, description="单次请求超时秒数")

    @model_validator(mode="after")
    def use_openai_key_if_set(self) -> "LLMSettings":
        key = self.api_key or self.openai_api_key or os.environ.get("OPENAI_API_KEY") or ""
        if key != self.api_key:
            return self.model_copy(update={"api_key": key})
        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )
    environment: Literal["dev", "prod"] = Field(default="dev", description="运行环境")
    chroma: ChromaSettings = Field(default_factory=ChromaSettings)
    data_source: DataSourceSettings = Field(default_factory=DataSourceSettings)
    upload: UploadSettings = Field(default_factory=UploadSettings)
    api: APISettings = Field(default_factory=APISettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)


@lru_cache
def get_settings() -> Settings:
    """正式配置：先以 settings.yaml 为底，再被 .env / 环境变量覆盖。"""
    return Settings(**_load_yaml_config())
