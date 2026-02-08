"""
Git 提取器：提交历史、文件变更、代码文件内容。
"""
from pathlib import Path
from typing import Any

import git
from git.exc import GitCommandError

from src.core.config import get_settings
from src.core.models import DocumentChunk, SourceType
from src.core.exceptions import ExtractorError
from src.extractors.base import BaseExtractor
from src.utils.logging import get_logger

logger = get_logger(__name__)


# 未配置仓库路径时，默认使用本项目根目录（当前代码所在仓库）
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class GitExtractor(BaseExtractor):
    def __init__(self, repo_path: str | None = None, file_extensions: list[str] | None = None):
        super().__init__(SourceType.GIT)
        settings = get_settings()
        raw = repo_path or settings.data_source.git_repo_path
        if not raw or raw.strip() == ".":
            self.repo_path = _PROJECT_ROOT
        else:
            self.repo_path = Path(raw)
        self.file_extensions = file_extensions or settings.data_source.git_file_extensions

    def extract(self, since_commit: str | None = None, max_commits: int = 500, **kwargs: Any) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        path = self.repo_path.resolve()
        if not path.exists():
            raise ExtractorError(
                f"Git 仓库路径不存在: {path}",
                {"hint": "请在 config/settings.yaml 或环境变量 DS_GIT_REPO_PATH 中指定有效的仓库路径"},
            )
        if not (path / ".git").exists():
            raise ExtractorError(
                f"路径不是 Git 仓库（缺少 .git）: {path}",
                {
                    "hint": "请设置 DS_GIT_REPO_PATH 指向已 clone 的仓库路径，或在目标目录执行 git init",
                },
            )
        try:
            repo = git.Repo(self.repo_path)
        except Exception as e:
            raise ExtractorError(
                f"无法打开 Git 仓库: {path}",
                {"error": str(e), "hint": "请检查路径是否有读权限、是否为有效仓库"},
            ) from e

        root = Path(repo.working_tree_dir) if repo.working_tree_dir else self.repo_path

        # 提交历史
        try:
            for commit in repo.iter_commits(max_count=max_commits):
                if since_commit and commit.hexsha == since_commit:
                    break
                msg = commit.message.strip() or "(no message)"
                diff_summary = ""
                try:
                    parent = commit.parents[0] if commit.parents else None
                    for d in commit.diff(parent, create_patch=True):
                        if hasattr(d, "diff") and d.diff:
                            diff_summary += (d.diff[:500] if isinstance(d.diff, str) else "") + "\n"
                except Exception:
                    pass
                content = f"Commit: {commit.hexsha[:8]}\nAuthor: {commit.author}\nDate: {commit.committed_datetime}\n\n{msg}\n\n{diff_summary}"[:15000]
                chunk_id = f"git_commit_{commit.hexsha}"
                chunks.append(self._chunk(chunk_id, commit.hexsha, content, {"author": str(commit.author), "date": str(commit.committed_datetime)}))
                if since_commit and commit.hexsha.startswith(since_commit):
                    break
        except GitCommandError as e:
            raise ExtractorError(str(e), {"repo": str(self.repo_path)}) from e

        # 工作区代码文件
        try:
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                if path.suffix not in self.file_extensions:
                    continue
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                try:
                    rel = path.relative_to(root)
                except ValueError:
                    rel = path.name
                chunk_id = f"git_file_{str(rel).replace('/', '_').replace(' ', '_')}"
                chunks.append(self._chunk(chunk_id, str(rel), text[:50000], {"path": str(rel)}))
        except Exception as e:
            logger.warning("Git file walk failed: %s", e)

        return chunks
