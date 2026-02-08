<template>
  <div>
    <h2 class="page-title">数据摄入</h2>

    <!-- 上传文件：拖拽 + 选择 -->
    <el-card shadow="hover" class="card-upload">
      <template #header>上传文件到知识库</template>
      <div
        class="drop-zone"
        :class="{ 'drop-zone-active': isDragging }"
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="onDrop"
      >
        <el-icon class="drop-icon"><UploadFilled /></el-icon>
        <p>将文件拖到此处，或 <em>点击下方按钮选择文件</em></p>
        <p class="drop-tip">支持 .txt、.md、.py、.json、.yaml、.csv 等文本文件，单文件不超过 5MB</p>
        <input
          ref="fileInputRef"
          type="file"
          multiple
          :accept="acceptExtensions"
          class="file-input"
          @change="onFileSelect"
        />
        <el-button type="primary" @click="fileInputRef?.click()">选择文件</el-button>
      </div>
      <div v-if="selectedFiles.length" class="file-list">
        <div class="file-list-header">已选 {{ selectedFiles.length }} 个文件</div>
        <div v-for="(f, i) in selectedFiles" :key="i" class="file-item">
          <el-icon><Document /></el-icon>
          <span class="file-name" :title="f.name">{{ f.name }}</span>
          <span class="file-size">{{ formatSize(f.size) }}</span>
          <el-button type="danger" link size="small" @click="removeFile(i)">移除</el-button>
        </div>
        <div class="metadata-section">
          <div class="metadata-section-title">常用 metadata（可选，便于检索与过滤）</div>
          <el-row :gutter="12">
            <el-col :span="12">
              <el-form-item label="项目" class="metadata-item">
                <el-input v-model="uploadMeta.project" placeholder="如：产品文档、技术规范" clearable />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="渠道" class="metadata-item">
                <el-input v-model="uploadMeta.channel" placeholder="如：web、api、导入" clearable />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="分类" class="metadata-item">
                <el-input v-model="uploadMeta.category" placeholder="如：FAQ、开发文档" clearable />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="标签" class="metadata-item">
                <el-input v-model="uploadMeta.tags" placeholder="逗号分隔，如：v1.0,重要" clearable />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="作者" class="metadata-item">
                <el-input v-model="uploadMeta.author" placeholder="上传者或文档作者" clearable />
              </el-form-item>
            </el-col>
          </el-row>
        </div>
        <el-form-item label="其他 metadata (JSON)" class="metadata-field">
          <el-input v-model="uploadMetadataJson" type="textarea" :rows="2" placeholder='可选，额外键值 JSON，如 {"env":"prod"}，与上方常用项合并' />
        </el-form-item>
        <el-button type="primary" :loading="uploading" @click="doUpload" style="margin-top:8px">
          开始摄入
        </el-button>
      </div>
      <el-alert
        v-if="uploadResult"
        :title="uploadResult.chunks_ingested ? `已摄入 ${uploadResult.chunks_ingested} 条，集合: ${uploadResult.collection_name}` : (uploadResult.message || `已摄入 0 条，集合: ${uploadResult.collection_name}`)"
        :type="uploadResult.chunks_ingested ? 'success' : 'warning'"
        show-icon
        style="margin-top:12px"
      />
    </el-card>

    <!-- 按数据源摄入（目录 / Git 等） -->
    <el-card shadow="hover" class="card-source">
      <template #header>按数据源摄入</template>
      <el-form label-width="100px" style="max-width:560px">
        <el-form-item label="数据源">
          <el-select v-model="sourceType" placeholder="选择数据源">
            <el-option label="Git" value="git" />
            <el-option label="Confluence" value="confluence" />
            <el-option label="Jira" value="jira" />
            <el-option label="会议记录" value="meeting" />
            <el-option label="本地目录" value="local" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="sourceType === 'local'" label="目录路径">
          <el-input v-model="localPath" placeholder="留空则使用配置的 data_source.local_files_path" clearable />
          <div class="form-tip">默认：./data/local_docs</div>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="doIngest" :loading="loading">开始摄入</el-button>
        </el-form-item>
      </el-form>
      <el-alert v-if="result" :title="`已摄入 ${result.chunks_ingested} 条，集合: ${result.collection_name}`" type="success" show-icon />
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'
import { UploadFilled, Document } from '@element-plus/icons-vue'

const acceptExtensions = '.txt,.md,.py,.json,.yaml,.yml,.rst,.csv'

const sourceType = ref('git')
const localPath = ref('')
const loading = ref(false)
const result = ref(null)

const isDragging = ref(false)
const fileInputRef = ref(null)
const selectedFiles = ref([])
const uploading = ref(false)
const uploadResult = ref(null)
const uploadMetadataJson = ref('')
const uploadMeta = ref({
  project: '',
  channel: '',
  category: '',
  tags: '',
  author: '',
})

const ingestOptions = computed(() => {
  const opt = {}
  if (sourceType.value === 'local' && localPath.value.trim()) opt.local_path = localPath.value.trim()
  return opt
})

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

function onDrop(e) {
  isDragging.value = false
  const list = Array.from(e.dataTransfer?.files || []).filter(f => f.size > 0 && f.size <= 5 * 1024 * 1024)
  addFiles(list)
}

function onFileSelect(e) {
  const list = Array.from(e.target?.files || [])
  addFiles(list)
  e.target.value = ''
}

function addFiles(list) {
  const names = new Set(selectedFiles.value.map(f => f.name))
  for (const f of list) {
    if (!names.has(f.name)) {
      selectedFiles.value.push(f)
      names.add(f.name)
    }
  }
}

function removeFile(index) {
  selectedFiles.value.splice(index, 1)
}

function buildUploadMetadataJson() {
  const fromForm = {}
  if (uploadMeta.value.project?.trim()) fromForm.project = uploadMeta.value.project.trim()
  if (uploadMeta.value.channel?.trim()) fromForm.channel = uploadMeta.value.channel.trim()
  if (uploadMeta.value.category?.trim()) fromForm.category = uploadMeta.value.category.trim()
  if (uploadMeta.value.tags?.trim()) fromForm.tags = uploadMeta.value.tags.trim()
  if (uploadMeta.value.author?.trim()) fromForm.author = uploadMeta.value.author.trim()
  let extra = {}
  if (uploadMetadataJson.value?.trim()) {
    try {
      extra = JSON.parse(uploadMetadataJson.value.trim())
      if (typeof extra !== 'object' || extra === null) extra = {}
    } catch {
      extra = {}
    }
  }
  const merged = { ...extra, ...fromForm }
  return Object.keys(merged).length ? JSON.stringify(merged) : ''
}

async function doUpload() {
  if (!selectedFiles.value.length) {
    ElMessage.warning('请先选择或拖入文件')
    return
  }
  uploading.value = true
  uploadResult.value = null
  try {
    const metadataStr = buildUploadMetadataJson()
    const { data } = await api.ingestUpload(selectedFiles.value, metadataStr)
    uploadResult.value = data
    ElMessage.success(data.chunks_ingested ? '上传并摄入完成。Chroma 管理页可点击「刷新」查看文档数' : (data.message || '上传完成'))
    selectedFiles.value = []
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e?.response?.data?.detail || e.message || '上传失败')
  }
  uploading.value = false
}

async function doIngest() {
  loading.value = true
  result.value = null
  try {
    const { data } = await api.ingest({
      source_type: sourceType.value,
      options: Object.keys(ingestOptions.value).length ? ingestOptions.value : undefined,
    })
    result.value = data
    ElMessage.success('摄入完成')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '摄入失败')
  }
  loading.value = false
}
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
.card-upload { margin-bottom: 20px; }
.card-source { margin-bottom: 20px; }
.drop-zone {
  border: 2px dashed #dcdfe6;
  border-radius: 8px;
  padding: 32px;
  text-align: center;
  background: #fafafa;
  transition: border-color 0.2s, background 0.2s;
}
.drop-zone-active { border-color: #409eff; background: #ecf5ff; }
.drop-icon { font-size: 48px; color: #c0c4cc; margin-bottom: 12px; }
.drop-zone p { margin: 8px 0; color: #606266; }
.drop-zone em { color: #409eff; }
.drop-tip { font-size: 12px; color: #909399; }
.file-input { display: none; }
.file-list { margin-top: 16px; padding-top: 16px; border-top: 1px solid #ebeef5; }
.file-list-header { font-size: 13px; color: #606266; margin-bottom: 8px; }
.file-item { display: flex; align-items: center; gap: 8px; padding: 6px 0; font-size: 13px; }
.file-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-size { color: #909399; }
.form-tip { font-size: 12px; color: #909399; margin-top: 4px; }
.metadata-section { margin-top: 16px; padding: 12px; background: #fafafa; border-radius: 6px; }
.metadata-section-title { font-size: 13px; color: #606266; margin-bottom: 10px; }
.metadata-item { margin-bottom: 4px; }
.metadata-item :deep(.el-form-item__label) { width: 56px !important; }
.metadata-field { margin-top: 12px; }
.metadata-field :deep(.el-form-item__label) { line-height: 1.4; }
</style>
