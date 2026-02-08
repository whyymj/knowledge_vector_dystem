/**
 * 后端 API 客户端（代理前缀 /api 由 Vite 转发到 127.0.0.1:8000）
 */
import axios from 'axios'

const client = axios.create({
  baseURL: '/api',
  timeout: 60000,
  headers: { 'Content-Type': 'application/json' },
})

export const api = {
  health() {
    return client.get('/health')
  },
  ingest(body) {
    return client.post('/ingest', body)
  },
  /** 上传文件摄入：FormData 字段 files + 可选 metadata。不设 Content-Type 以由浏览器自动带 boundary。 */
  ingestUpload(files, metadataJson = '') {
    const form = new FormData()
    const list = Array.isArray(files) ? files : [files]
    for (const f of list) {
      const file = f?.raw ?? f
      if (!(file instanceof File)) continue
      form.append('files', file, file.name || 'upload.txt')
    }
    if (metadataJson && typeof metadataJson === 'string' && metadataJson.trim()) form.append('metadata', metadataJson.trim())
    return axios.post('/api/ingest/upload', form, {
      baseURL: '',
      timeout: 120000,
      headers: { 'Content-Type': undefined },
    })
  },
  search(params) {
    return client.get('/search', { params })
  },
  ragGet(params) {
    return client.get('/rag', { params })
  },
  ragPost(body) {
    return client.post('/rag', body)
  },
  stats() {
    return client.get('/stats')
  },
  sync(params) {
    return client.post('/sync', null, { params })
  },
  cleanup(params) {
    return client.delete('/cleanup', { params })
  },
  /** 查看集合数据结构抽样：ids、metadata 键名、metadatas、文档预览（使用 collection-sample 避免 404） */
  collectionSample(params) {
    return client.get('/collection-sample', { params })
  },
  /** 按 id 获取单条文档（编辑回填），与 collection-sample 同风格路径 /collection-document；同时传 doc_id 避免部分环境对 id 参数处理异常 */
  getDocument(params) {
    const { id, doc_id, ...rest } = params || {}
    const docId = id ?? doc_id
    return client.get('/collection-document', { params: { ...rest, id: docId, doc_id: docId } })
  },
  /** 按 id 更新单条文档：body 含 collection_name, id, 可选 document, metadata */
  updateDocument(body) {
    return client.put('/collection/document', body)
  },
  /** 按 id 删除一条或多条文档：params 含 collection_name，以及 id 或 ids（逗号分隔） */
  deleteDocument(params) {
    return client.delete('/collection/document', { params })
  },
}

export default client
