"""
测试用例：验证「常用地址.txt」能否被成功摄入（解码 → 分块 → 向量化 → 写入 Chroma）。

运行方式（在项目根目录）:
  # 完整验证（步骤 3 会加载嵌入模型并写入 Chroma，首次需网络）
  python tests/test_upload_sample_file.py

  # 仅验证文件解码与 chunk 构建（无需网络、无需模型）
  python tests/test_upload_sample_file.py --quick

  # 使用 pytest（需先 pip install pytest）
  pytest tests/test_upload_sample_file.py -v
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_FILE = PROJECT_ROOT / "常用地址.txt"


def _decode_upload_bytes(raw: bytes) -> str:
    """与 API 一致的上传文件解码逻辑（UTF-8 / GB18030，去 BOM）。"""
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


def _build_chunks_from_file(file_path: Path, max_content: int = 50000) -> list:
    """模拟 API 逻辑：读文件、解码、构建 DocumentChunk 列表。"""
    from src.core.models import DocumentChunk, SourceType

    raw = file_path.read_bytes()
    text = _decode_upload_bytes(raw)
    if not text:
        return []
    content = text[:max_content]
    chunk_id = f"upload_{file_path.name.replace('/', '_').replace(' ', '_')}"
    meta = {"path": str(file_path.name), "file": file_path.name, "upload": True}
    return [
        DocumentChunk(
            id=chunk_id,
            source_type=SourceType.LOCAL,
            source_id=file_path.name,
            content=content,
            metadata=meta,
        )
    ]


def run_tests(quick: bool = False) -> bool:
    """执行所有检查，返回是否全部通过。quick=True 时只做步骤 1～2（不加载 Chroma/嵌入模型）。"""
    # 1. 文件存在且可解码
    print("1. 检查测试文件存在且可读...", end=" ")
    if not SAMPLE_FILE.exists():
        print(f"FAIL（文件不存在: {SAMPLE_FILE}）")
        return False
    raw = SAMPLE_FILE.read_bytes()
    if len(raw) == 0:
        print("FAIL（文件为空）")
        return False
    text = _decode_upload_bytes(raw)
    if not text.strip():
        print("FAIL（解码后内容为空）")
        return False
    print(f"OK（{len(raw)} 字节，解码后 {len(text)} 字符）")

    # 2. 能构建 chunk
    print("2. 从文件构建 DocumentChunk...", end=" ")
    chunks = _build_chunks_from_file(SAMPLE_FILE)
    if len(chunks) < 1:
        print("FAIL（未生成 chunk）")
        return False
    if not (chunks[0].content and chunks[0].content.strip()):
        print("FAIL（chunk 内容为空）")
        return False
    print(f"OK（{len(chunks)} 个 chunk，首段 {len(chunks[0].content)} 字符）")

    if quick:
        print("3. [--quick] 跳过 Chroma 摄入（无需网络/模型）。")
        return True

    # 3. 使用临时 Chroma 摄入并验证条数 > 0（需加载嵌入模型，首次可能需网络）
    print("3. 摄入到临时 Chroma 并验证条数...", end=" ")
    with tempfile.TemporaryDirectory(prefix="chroma_test_") as tmpdir:
        from src.vector_db.chroma_manager import ChromaManager
        from src.services.sync_service import SyncService
        from src.core.models import SourceType

        chroma = ChromaManager(persist_directory=tmpdir)
        sync = SyncService(chroma=chroma, state_path=str(Path(tmpdir) / "sync_state.json"))
        n = sync.ingest_documents(chunks)
        if n <= 0:
            print(f"FAIL（摄入条数 = {n}）")
            return False
        coll_name = chroma.collection_name_for_source(SourceType.LOCAL)
        count = chroma.get_collection_stats(coll_name)
        if count != n:
            print(f"FAIL（集合 count={count} != 返回 n={n}）")
            return False
    print(f"OK（摄入 {n} 条，集合 count={count}）")

    return True


def main():
    sys.path.insert(0, str(PROJECT_ROOT))
    quick = "--quick" in sys.argv
    if quick:
        print("验证「常用地址.txt」上传流程（仅解码与 chunk，不跑 Chroma）")
    else:
        print("验证「常用地址.txt」上传摄入流程（含 Chroma，首次可能需网络）")
    print("-" * 50)
    if run_tests(quick=quick):
        print("-" * 50)
        print("全部通过。")
        sys.exit(0)
    else:
        print("-" * 50)
        print("存在失败项。")
        sys.exit(1)


def test_sample_file_ingest():
    """pytest 入口：验证常用地址.txt 能成功摄入。"""
    assert run_tests(quick=False)


if __name__ == "__main__":
    main()
