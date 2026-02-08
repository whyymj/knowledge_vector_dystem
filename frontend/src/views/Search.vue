<template>
  <div>
    <h2 class="page-title">知识搜索</h2>
    <el-card shadow="hover">
      <el-form inline>
        <el-form-item label="查询">
          <el-input v-model="query" placeholder="输入关键词或句子" clearable style="width:320px" @keyup.enter="doSearch" />
        </el-form-item>
        <el-form-item label="数据源">
          <el-select v-model="sourceTypes" multiple collapse-tags placeholder="全部" style="width:200px">
            <el-option label="Git" value="git" />
            <el-option label="Confluence" value="confluence" />
            <el-option label="Jira" value="jira" />
            <el-option label="会议" value="meeting" />
            <el-option label="本地文件" value="local" />
          </el-select>
        </el-form-item>
        <el-form-item label="条数">
          <el-input-number v-model="k" :min="1" :max="100" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="doSearch" :loading="loading">搜索</el-button>
        </el-form-item>
      </el-form>
      <el-table :data="results" v-loading="loading" stripe>
        <el-table-column prop="source_type" label="来源" width="100" />
        <el-table-column prop="source_id" label="源ID" width="120" show-overflow-tooltip />
        <el-table-column prop="content" label="内容" min-width="300" show-overflow-tooltip />
        <el-table-column prop="score" label="相关度" width="90">
          <template #default="{ row }">{{ row.score != null ? row.score.toFixed(4) : '-' }}</template>
        </el-table-column>
      </el-table>
      <div class="total">共 {{ total }} 条</div>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'

const query = ref('')
const sourceTypes = ref([])
const k = ref(10)
const loading = ref(false)
const results = ref([])
const total = ref(0)

async function doSearch() {
  if (!query.value.trim()) {
    ElMessage.warning('请输入查询')
    return
  }
  loading.value = true
  try {
    const params = { query: query.value, k: k.value }
    if (sourceTypes.value.length) params.source_types = sourceTypes.value.join(',')
    const { data } = await api.search(params)
    results.value = data.results || []
    total.value = data.total ?? 0
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '搜索失败')
    results.value = []
    total.value = 0
  }
  loading.value = false
}
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
.total { margin-top: 12px; color: #909399; font-size: 13px; }
</style>
