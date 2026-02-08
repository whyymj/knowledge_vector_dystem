# 上传文件到 ChromaDB 流程说明

本文档描述从**前端上传文件**到**写入 ChromaDB 向量库**的完整流程、涉及的数据结构及配置项。

---

## 1. 总体流程概览

```
前端 FormData (files + 可选 metadata)
    → POST /ingest/upload
    → API 校验扩展名/大小、解码文本、组装 DocumentChunk 列表
    → SyncService.ingest_documents(chunks)
    → QualityFilter 过滤
    → TextChunker 分块（一个文件可能变成多个 chunk）
    → EmbeddingProcessor 向量化
    → ChromaManager.add_documents(collection, ids, documents, metadatas, embeddings)
    → Chroma 持久化（集合名：company_knowledge_local）
```

### 多次上传不同的文档最终存在哪里？

| 维度 | 说明 |
|------|------|
| **集合** | 所有通过「上传文件」摄入的文档都写入**同一个** Chroma 集合：**`company_knowledge_local`**（前缀 `chroma.collection_prefix` + `_local`）。多次上传、不同文件都会**追加**到该集合中。 |
| **物理存储** | 由配置项 **`chroma.persist_directory`** 指定（默认 `./data/chroma`，运行时会转为绝对路径）。该目录下会有 `chroma.sqlite3` 以及各集合对应的子目录（含向量索引等）。 |
| **区分文档** | 每条写入记录有唯一 `id`（如 `upload_常用地址.txt_chunk_0`）、`metadata` 中的 `path`/`file` 等，检索或管理时可通过 metadata 过滤不同文件或来源。 |

因此：**多次上传的不同文档都落在同一集合 `company_knowledge_local`，同一目录 `persist_directory`**；不会按文件或按次新建集合。

---

## 2. 流程各阶段说明

### 2.1 请求入口（API 层）

- **接口**：`POST /ingest/upload`
- **位置**：`src/api/main.py` → `ingest_upload()`
- **请求体**：`multipart/form-data`
  - **files**（必填）：多个文件，每个 form 字段名为 `files`，多次 `append('files', file)`。
  - **metadata**（可选）：JSON 字符串，如 `{"channel":"web","project":"docs"}`，与配置中的 `upload.default_metadata` 合并。

**读取的配置**（`config/settings.yaml` 或环境变量）：

| 配置项 | 说明 | 默认 |
|--------|------|------|
| `upload.allowed_extensions` | 允许的扩展名 | `.txt`, `.md`, `.py`, `.json`, `.yaml`, `.yml`, `.rst`, `.csv` |
| `upload.max_bytes_per_file` | 单文件最大字节数 | 5242880 (5MB) |
| `upload.max_content_length` | 单文件内容截断长度（字符） | 50000 |
| `upload.default_metadata` | 每条文档附加的默认 metadata | `{}` 或如 `{ "source": "upload" }` |

**处理逻辑**：

1. 校验至少有一个文件。
2. 对每个文件：检查扩展名 ∈ `allowed_extensions`，读取字节，检查 ≤ `max_bytes_per_file`，UTF-8 解码，内容截断到前 `max_content_length` 字符。
3. 组装 **metadata**：`base_meta`（path, file, upload） + `default_metadata`（配置） + `request_meta`（请求 JSON），同 key 后者覆盖前者。
4. 为每个通过校验的文件生成一个 **DocumentChunk**（此时仍为「一个文件 = 一个 chunk」），调用 `SyncService.ingest_documents(chunks)`。

---

### 2.2 文档块数据结构（DocumentChunk）

- **定义位置**：`src/core/models.py`
- **用途**：在 API、SyncService、Chroma 写入之间传递「一条可向量化的文档」。

| 字段 | 类型 | 说明 |
|------|------|------|
| **id** | str | 唯一 ID。上传场景格式：`upload_{filename}`，后续分块后为 `upload_{filename}_chunk_{i}`。 |
| **source_type** | SourceType | 数据源类型，上传固定为 `SourceType.LOCAL`（`"local"`）。 |
| **source_id** | str | 源内标识，上传时为文件名。 |
| **content** | str | 文本内容（会参与分块与向量化）。 |
| **metadata** | dict | 元数据，最终写入 Chroma 时仅保留值为 str/int/float/bool 的键值。 |
| **language** | str \| None | 语言代码，上传路径通常为 None。 |

上传场景下 **metadata** 的组成（合并顺序）：

1. **基础**：`path`（文件名）、`file`（文件名）、`upload`（True）。
2. **配置**：`upload.default_metadata` 中的键值。
3. **请求**：Form 字段 `metadata` 解析出的 JSON 对象（管理台上传时可填「常用 metadata」+ 其他 JSON，会合并为同一对象）。

**常用 metadata 字段（界面有单独填写项）**：

| 字段 | 说明 | 示例 |
|------|------|------|
| **project** | 项目/文档归属项目 | 产品文档、技术规范 |
| **channel** | 来源渠道 | web、api、导入 |
| **category** | 分类 | FAQ、开发文档、会议纪要 |
| **tags** | 标签（逗号分隔存为字符串） | v1.0,重要、待校对 |
| **author** | 作者/上传者 | 张三、system |

检索时可按 `where: { "project": "产品文档" }` 等条件过滤（需搜索 API 支持 metadata 过滤时使用）。

---

### 2.3 同步服务：过滤 → 分块 → 向量化 → 写入

- **位置**：`src/services/sync_service.py` → `ingest_documents(chunks)`

#### Step 1：质量过滤（QualityFilter）

- **位置**：`src/processors/quality_filter.py`
- **行为**：按文本长度（默认 min_length=15、max_length=50000）、去重指纹、空内容等过滤；通过的内容进入下一步。
- **结果**：得到 `to_ingest: list[DocumentChunk]`（可能比传入的 chunks 少）。

#### Step 2：文本分块（TextChunker）

- **位置**：`src/processors/text_chunker.py`
- **配置**：`ChunkConfig(chunk_size=512, overlap=50)`，mode 为 `"auto"`（根据内容判断 text/code）。
- **行为**：对每个 DocumentChunk 的 `content` 调用 `chunk_text(..., "auto")`，得到多个文本片段；每个片段生成一个**新的** DocumentChunk：
  - `id` = 原 `id` + `_chunk_{i}`
  - `content` = 该片段文本
  - `metadata` = 原 metadata + `chunk_index: i`
- **结果**：`chunked_all: list[DocumentChunk]`，条数 ≥ 原始 `to_ingest`（一个文件可能对应多条）。

#### Step 3：向量化（EmbeddingProcessor）

- **位置**：`src/processors/embedding_processor.py`
- **行为**：对 `chunked_all` 中每条 chunk 的 `content` 调用嵌入模型（配置见 `config.chroma.embedding_model`，默认 `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`），得到 `embeddings: list[list[float]]`，与 `chunked_all` 一一对应。

#### Step 4：写入 Chroma（ChromaManager.add_documents）

- **位置**：`src/vector_db/chroma_manager.py`
- **集合名**：`collection_name_for_source(SourceType.LOCAL)` → **`company_knowledge_local`**（前缀由 `config.chroma.collection_prefix` 决定）。
- **入参**：
  - `ids`：`chunked_all` 中每条 chunk 的 `id`
  - `documents`：每条 chunk 的 `content`
  - `metadatas`：每条 chunk 的 metadata，并统一加上 `source_type`、`source_id`（Chroma 要求每条 metadata 非空，且值仅为 str/int/float/bool）

---

## 3. Chroma 写入时的数据结构

- **方法**：`ChromaManager.add_documents(collection_name, ids, documents, metadatas, embeddings)`
- **Chroma 接口**：`collection.add(ids=..., documents=..., metadatas=..., embeddings=...)`

| 参数 | 类型 | 说明 |
|------|------|------|
| **ids** | list[str] | 每条文档唯一 ID，如 `upload_readme.md_chunk_0`。 |
| **documents** | list[str] | 与 ids 一一对应的文本内容。 |
| **metadatas** | list[dict] | 与 ids 一一对应；键为字符串，值仅可为 **str / int / float / bool**；空 dict 会被替换为 `{"_": "1"}` 以满足 Chroma 非空要求。 |
| **embeddings** | list[list[float]] | 与 ids 一一对应的向量，由 EmbeddingProcessor 生成。 |

**metadata 清洗**（在 `add_documents` 内）：

- 非 str/int/float/bool 的值会转为 `str(v)`。
- `None` 值被丢弃。
- 若清洗后某条 metadata 为空，则设为 `{"_": "1"}`。

---

## 4. 数据流小结（从上传到 Chroma 的一条记录）

1. **前端**：用户选择文件（及可选 metadata JSON）→ FormData → `POST /ingest/upload`。
2. **API**：每个文件 → 一个 **DocumentChunk**（id=`upload_xxx`，content=文件内容截断，metadata=基础+配置+请求）。
3. **SyncService**：DocumentChunk 列表 → 质量过滤 → 按内容分块 → 每个片段一个 DocumentChunk（id 带 `_chunk_i`，metadata 带 `chunk_index`）→ 向量化 → 得到 ids、documents、metadatas、embeddings。
4. **ChromaManager**：metadatas 按 Chroma 规则清洗（类型 + 非空）→ `collection.add(ids, documents, metadatas, embeddings)` 写入集合 **company_knowledge_local**。

检索时：查询文本经同一嵌入模型向量化，在 `company_knowledge_local` 中做相似度检索，返回的每条结果都带有对应的 **documents** 与 **metadatas**（含 path、file、upload、chunk_index、以及配置/请求里附加的字段）。

---

## 5. 如何查看集合中数据结构

**接口**：`GET /collection/sample?collection_name=company_knowledge_local&limit=5`

**说明**：返回指定集合的抽样数据，用于查看每条记录的 **ids**、**metadatas**、**metadata 键名**、**文档内容预览**与**文档长度**。

**示例**（在项目根目录、后端已启动时）：

```bash
curl "http://127.0.0.1:8000/collection/sample?collection_name=company_knowledge_local&limit=3"
```

**返回字段**：

| 字段 | 说明 |
|------|------|
| `collection_name` | 集合全名。 |
| `count` | 集合内文档总数。 |
| `sample_size` | 本次抽样的条数。 |
| `ids` | 抽样文档的 id 列表。 |
| `metadata_keys` | 抽样中出现的所有 metadata 键名（如 path、file、upload、source_type、source_id、chunk_index 等）。 |
| `metadatas` | 抽样文档的 metadata 列表（与 ids 一一对应）。 |
| `documents_preview` | 每条文档内容的前 200 字符预览。 |
| `document_lengths` | 每条文档的完整长度（字符数）。 |

前端若需展示，可调用 `GET /api/collection/sample?collection_name=xxx&limit=5`（经 Vite 代理到后端）。

---

## 6. 相关配置汇总

| 配置路径 | 作用 |
|----------|------|
| `upload.allowed_extensions` | 允许上传并参与后续处理的扩展名。 |
| `upload.max_bytes_per_file` | 单文件大小上限（字节）。 |
| `upload.max_content_length` | 单文件内容截断长度（字符）。 |
| `upload.default_metadata` | 写入 Chroma 时每条文档都会带上的默认 metadata。 |
| `chroma.collection_prefix` | 集合名前缀，与 source 组合得 `company_knowledge_local`。 |
| `chroma.embedding_model` | 用于生成向量的模型。 |
| SyncService 内 QualityFilter | 默认 min_length=15、max_length=50000。 |
| SyncService 内 TextChunker | 默认 chunk_size=512、overlap=50、mode=auto。 |

---

## 7. 流程图（Mermaid）

```mermaid
sequenceDiagram
    participant FE as 前端
    participant API as main.py
    participant Sync as SyncService
    participant QF as QualityFilter
    participant TC as TextChunker
    participant EP as EmbeddingProcessor
    participant Chroma as ChromaManager

    FE->>API: POST /ingest/upload (FormData: files, metadata?)
    API->>API: 校验扩展名/大小，解码文本
    API->>API: 组装 DocumentChunk 列表 (1 文件 1 chunk)
    API->>Sync: ingest_documents(chunks)
    Sync->>QF: filter(texts)
    QF-->>Sync: 通过的内容
    Sync->>TC: chunk_text(content) 每条
    TC-->>Sync: 多个子 chunk (id_chunk_0, id_chunk_1, ...)
    Sync->>EP: embed_documents(documents)
    EP-->>Sync: embeddings
    Sync->>Chroma: add_documents(company_knowledge_local, ids, documents, metadatas, embeddings)
    Chroma->>Chroma: 清洗 metadatas (类型+非空)
    Chroma->>Chroma: collection.add(...)
    Chroma-->>Sync: 完成
    Sync-->>API: 写入条数 n
    API-->>FE: IngestResponse(success, chunks_ingested=n, collection_name)
```

---

文档与代码同步更新；若逻辑或配置有变更，请以仓库内实现为准。
