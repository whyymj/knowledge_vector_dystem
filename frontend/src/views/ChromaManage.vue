<template>
  <div>
    <h2 class="page-title">ChromaDB 向量库管理</h2>

    <el-card shadow="hover" class="summary-card">
      <template #header>概览</template>
      <el-row :gutter="20">
        <el-col :span="8">
          <el-statistic title="集合数量" :value="collections.length" />
        </el-col>
        <el-col :span="8">
          <el-statistic title="文档总数" :value="totalDocs" />
        </el-col>
        <el-col :span="8">
          <el-button type="primary" @click="loadStats" :loading="loading">刷新</el-button>
        </el-col>
      </el-row>
      <div v-if="stats?.persist_directory" class="persist-dir">
        <span class="persist-dir-label">数据目录：</span>
        <code>{{ stats.persist_directory }}</code>
      </div>
      <div v-if="!loading && totalDocs === 0 && collections.length > 0" class="total-tip total-tip-warn">
        若上传成功但此处仍为 0：请确认后端从项目根目录启动，且该目录下存在 <code>chroma.sqlite3</code>。
      </div>
    </el-card>

    <el-card shadow="hover" class="collections-card">
      <template #header>集合列表</template>
      <el-table :data="collections" v-loading="loading" stripe style="width:100%">
        <el-table-column prop="name" label="集合名称" min-width="280" show-overflow-tooltip />
        <el-table-column prop="count" label="文档数" width="120" align="right">
          <template #default="{ row }">{{ (row.count != null ? Number(row.count) : 0).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="对应数据源" width="120">
          <template #default="{ row }">{{ sourceLabel(row.name) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="right" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="openSample(row)">查看结构</el-button>
            <el-button type="danger" link size="small" @click="confirmDelete(row)">删除集合</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && collections.length === 0" description="暂无集合，请先进行数据摄入或上传" />
    </el-card>

    <el-card shadow="hover" class="sync-card">
      <template #header>同步状态</template>
      <el-descriptions :column="1" border size="small">
        <el-descriptions-item v-for="s in syncState" :key="s.source_type" :label="sourceLabel(s.source_type)">
          {{ s.last_sync_at ? formatTime(s.last_sync_at) : '未同步' }}
          <span v-if="s.cursor" class="cursor-tip">cursor: {{ s.cursor }}</span>
        </el-descriptions-item>
        <el-descriptions-item v-if="!syncState.length" label="-">暂无同步记录</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-dialog v-model="deleteDialog.visible" title="确认删除" width="400" @close="deleteDialog.collection = null">
      <p>将删除集合 <strong>{{ deleteDialog.collection?.name }}</strong>（共 {{ deleteDialog.collection?.count ?? 0 }} 条文档），且<strong>不可恢复</strong>。确定继续？</p>
      <template #footer>
        <el-button @click="deleteDialog.visible = false">取消</el-button>
        <el-button type="danger" :loading="deleteDialog.loading" @click="doDelete">确定删除</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="sampleDialog.visible"
      title="集合数据结构"
      width="800px"
      class="sample-dialog"
      @close="sampleDialog.data = null"
    >
      <template v-if="sampleDialog.loading">
        <el-icon class="is-loading" style="font-size: 24px"><Loading /></el-icon>
        <span style="margin-left: 8px">加载中...</span>
      </template>
      <template v-else-if="sampleDialog.error">
        <el-alert type="error" :title="sampleDialog.error" show-icon />
      </template>
      <template v-else-if="sampleDialog.data">
        <div class="sample-summary">
          <p><strong>集合：</strong>{{ sampleDialog.data.collection_name }}</p>
          <p><strong>文档总数：</strong>{{ sampleDialog.data.count }} · <strong>抽样条数：</strong>{{ sampleDialog.data.sample_size }}</p>
          <p v-if="sampleDialog.data.metadata_keys?.length"><strong>Metadata 键：</strong>
            <el-tag v-for="k in sampleDialog.data.metadata_keys" :key="k" size="small" style="margin-right: 4px">{{ k }}</el-tag>
          </p>
        </div>
        <el-divider content-position="left">抽样列表</el-divider>
        <el-table :data="sampleTableRows" stripe size="small" max-height="320" border>
          <el-table-column prop="id" label="ID" min-width="180" show-overflow-tooltip />
          <el-table-column label="Metadata" min-width="200">
            <template #default="{ row }">
              <pre class="meta-pre">{{ row.metaStr }}</pre>
            </template>
          </el-table-column>
          <el-table-column prop="docLen" label="文档长度" width="88" align="right" />
          <el-table-column label="内容预览" min-width="220">
            <template #default="{ row }">
              <div class="doc-preview">{{ row.preview || '-' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="140" align="center" fixed="right">
            <template #default="{ row }">
              <el-button type="primary" link size="small" @click="openEdit(row)">编辑</el-button>
              <el-button type="danger" link size="small" @click="confirmDeleteDoc(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="sample-tip">仅展示前 {{ sampleDialog.data.sample_size }} 条；完整接口见 GET /collection/sample</div>
      </template>
      <template #footer>
        <el-button @click="sampleDialog.visible = false">关闭</el-button>
        <el-button v-if="sampleDialog.data" type="primary" link @click="loadSample(sampleDialog.collectionName, sampleDialog.limit)">重新加载</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="editDialog.visible" title="编辑文档" width="640px" class="edit-doc-dialog" @close="editDialog.error = null">
      <template v-if="editDialog.loading">
        <el-icon class="is-loading" style="font-size: 24px"><Loading /></el-icon>
        <span style="margin-left: 8px">加载中...</span>
      </template>
      <template v-else>
        <el-form label-width="90px" label-position="top">
          <el-form-item label="集合">
            <el-input v-model="editDialog.collectionName" disabled size="small" />
          </el-form-item>
          <el-form-item label="文档 ID">
            <el-input v-model="editDialog.id" disabled size="small" />
          </el-form-item>
          <el-form-item label="文档内容（整段替换）">
            <el-input v-model="editDialog.document" type="textarea" :rows="8" placeholder="留空表示不修改原文" />
          </el-form-item>
          <el-form-item label="Metadata（JSON，与原有合并）">
            <el-input v-model="editDialog.metadataStr" type="textarea" :rows="4" placeholder='如 {"title":"新标题"}，留空表示不修改' />
          </el-form-item>
          <el-alert v-if="editDialog.error" type="error" :title="editDialog.error" show-icon style="margin-bottom: 12px" />
        </el-form>
      </template>
      <template #footer>
        <el-button @click="editDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="editDialog.saving" @click="submitEdit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteDocDialog.visible" title="确认删除文档" width="400" @close="deleteDocDialog.id = null">
      <p>确定删除该条文档？<br><code>{{ deleteDocDialog.id }}</code></p>
      <template #footer>
        <el-button @click="deleteDocDialog.visible = false">取消</el-button>
        <el-button type="danger" :loading="deleteDocDialog.loading" @click="doDeleteDoc">确定删除</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'

const loading = ref(false)
const stats = ref(null)

const collections = computed(() => stats.value?.collections ?? [])
const syncState = computed(() => stats.value?.sync_state ?? [])
const totalDocs = computed(() =>
  collections.value.reduce((sum, c) => sum + (Number(c.count) >= 0 ? Number(c.count) : 0), 0)
)

const deleteDialog = ref({
  visible: false,
  collection: null,
  loading: false,
})

const sampleDialog = ref({
  visible: false,
  loading: false,
  error: null,
  data: null,
  collectionName: '',
  limit: 5,
})

const editDialog = ref({
  visible: false,
  loading: false,
  saving: false,
  error: null,
  collectionName: '',
  id: '',
  document: '',
  metadataStr: '',
})

const deleteDocDialog = ref({
  visible: false,
  loading: false,
  collectionName: '',
  id: null,
})

const sampleTableRows = computed(() => {
  const d = sampleDialog.value.data
  if (!d || !d.ids?.length) return []
  const ids = d.ids
  const metas = d.metadatas || []
  const previews = d.documents_preview || []
  const lengths = d.document_lengths || []
  return ids.map((id, i) => ({
    id,
    metaStr: typeof metas[i] === 'object' && metas[i] !== null ? JSON.stringify(metas[i], null, 0).slice(0, 200) : String(metas[i] ?? ''),
    docLen: lengths[i] ?? (previews[i] ? previews[i].length : 0),
    preview: previews[i] ?? '',
  }))
})

const SOURCE_MAP = {
  company_knowledge_git: 'Git',
  company_knowledge_confluence: 'Confluence',
  company_knowledge_jira: 'Jira',
  company_knowledge_meeting: '会议记录',
  company_knowledge_local: '本地/上传',
  git: 'Git',
  confluence: 'Confluence',
  jira: 'Jira',
  meeting: '会议记录',
  local: '本地/上传',
}

function sourceLabel(name) {
  if (typeof name === 'string') {
    const key = name.replace('company_knowledge_', '')
    return SOURCE_MAP[name] ?? SOURCE_MAP[key] ?? name
  }
  return SOURCE_MAP[name] ?? name
}

function formatTime(iso) {
  if (!iso) return '-'
  try {
    const d = new Date(iso)
    return d.toLocaleString('zh-CN')
  } catch {
    return iso
  }
}

async function loadStats() {
  loading.value = true
  try {
    const { data } = await api.stats()
    stats.value = data
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '获取统计失败')
    stats.value = null
  }
  loading.value = false
}

function confirmDelete(row) {
  deleteDialog.value.collection = row
  deleteDialog.value.visible = true
}

async function openSample(row) {
  sampleDialog.value.collectionName = row.name
  sampleDialog.value.visible = true
  sampleDialog.value.data = null
  sampleDialog.value.error = null
  await loadSample(row.name, 5)
}

async function loadSample(collectionName, limit = 5) {
  sampleDialog.value.loading = true
  sampleDialog.value.error = null
  try {
    const { data } = await api.collectionSample({ collection_name: collectionName, limit })
    sampleDialog.value.data = data
    sampleDialog.value.limit = limit
  } catch (e) {
    const d = e?.response?.data?.detail
    sampleDialog.value.error = typeof d === 'string' ? d : (d?.message || e?.response?.data?.detail || e?.message || '获取抽样失败（若为 404 请确认后端已重启并暴露 /collection/sample）')
  }
  sampleDialog.value.loading = false
}

async function doDelete() {
  const coll = deleteDialog.value.collection
  if (!coll?.name) return
  deleteDialog.value.loading = true
  try {
    await api.cleanup({ collection_name: coll.name })
    ElMessage.success('已删除集合：' + coll.name)
    deleteDialog.value.visible = false
    deleteDialog.value.collection = null
    await loadStats()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '删除失败')
  }
  deleteDialog.value.loading = false
}

function getCollectionName() {
  return sampleDialog.value.collectionName || ''
}

async function openEdit(row) {
  const collectionName = getCollectionName()
  if (!collectionName || !row?.id) return
  editDialog.value.collectionName = collectionName
  editDialog.value.id = row.id
  editDialog.value.document = ''
  editDialog.value.metadataStr = ''
  editDialog.value.error = null
  editDialog.value.visible = true
  editDialog.value.loading = true
  try {
    const { data } = await api.getDocument({ collection_name: collectionName, id: row.id })
    editDialog.value.document = data.document ?? ''
    editDialog.value.metadataStr = (data.metadata && Object.keys(data.metadata).length)
      ? JSON.stringify(data.metadata, null, 2)
      : ''
  } catch (e) {
    const detail = e?.response?.data?.detail
    const msg = typeof detail === 'string' ? detail : (Array.isArray(detail) ? detail[0]?.msg || detail : null) || e.message || '加载文档失败'
    editDialog.value.error = (msg === 'Not Found' || e?.response?.status === 404)
      ? '文档不存在或接口未就绪，请确认后端已暴露 GET /collection/document 并重试'
      : msg
  }
  editDialog.value.loading = false
}

async function submitEdit() {
  const collectionName = editDialog.value.collectionName
  const id = editDialog.value.id
  if (!collectionName || !id) return
  let metadata = null
  const str = (editDialog.value.metadataStr || '').trim()
  if (str) {
    try {
      metadata = JSON.parse(str)
    } catch {
      editDialog.value.error = 'Metadata 不是合法 JSON'
      return
    }
  }
  const document = (editDialog.value.document || '').trim() || null
  if (!document && !metadata) {
    editDialog.value.error = '请至少填写文档内容或 Metadata 之一'
    return
  }
  editDialog.value.error = null
  editDialog.value.saving = true
  try {
    await api.updateDocument({
      collection_name: collectionName,
      id,
      document: document || undefined,
      metadata: metadata || undefined,
    })
    ElMessage.success('已更新')
    editDialog.value.visible = false
    await loadSample(collectionName, sampleDialog.value.limit)
  } catch (e) {
    editDialog.value.error = e?.response?.data?.detail || e.message || '更新失败'
  }
  editDialog.value.saving = false
}

function confirmDeleteDoc(row) {
  if (!row?.id) return
  deleteDocDialog.value.collectionName = getCollectionName()
  deleteDocDialog.value.id = row.id
  deleteDocDialog.value.visible = true
}

async function doDeleteDoc() {
  const collectionName = deleteDocDialog.value.collectionName
  const id = deleteDocDialog.value.id
  if (!collectionName || !id) return
  deleteDocDialog.value.loading = true
  try {
    await api.deleteDocument({ collection_name: collectionName, id })
    ElMessage.success('已删除该条文档')
    deleteDocDialog.value.visible = false
    deleteDocDialog.value.id = null
    await loadSample(collectionName, sampleDialog.value.limit)
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message || '删除失败')
  }
  deleteDocDialog.value.loading = false
}

onMounted(loadStats)
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
.summary-card { margin-bottom: 20px; }
.collections-card { margin-bottom: 20px; }
.sync-card { margin-bottom: 20px; }
.cursor-tip { color: #909399; font-size: 12px; margin-left: 8px; }
.total-tip { font-size: 12px; color: #909399; margin-top: 4px; }
.total-tip-warn { color: #e6a23c; margin-top: 8px; }
.persist-dir { font-size: 12px; color: #606266; margin-top: 12px; word-break: break-all; }
.persist-dir-label { color: #909399; }
.persist-dir code { font-size: 11px; background: #f5f7fa; padding: 2px 6px; border-radius: 4px; }

.sample-dialog .sample-summary { font-size: 13px; color: #606266; }
.sample-dialog .sample-summary p { margin: 6px 0; }
.sample-dialog .meta-pre { margin: 0; font-size: 11px; white-space: pre-wrap; word-break: break-all; max-height: 80px; overflow: auto; }
.sample-dialog .doc-preview { font-size: 12px; color: #606266; max-height: 60px; overflow: auto; white-space: pre-wrap; word-break: break-all; }
.sample-dialog .sample-tip { font-size: 12px; color: #909399; margin-top: 8px; }
.edit-doc-dialog .el-input.is-disabled .el-input__inner { color: #606266; }
</style>
