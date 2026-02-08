<template>
  <div>
    <h2 class="page-title">概览</h2>
    <el-row :gutter="20">
      <el-col :span="24">
        <el-card shadow="hover">
          <template #header>系统状态</template>
          <el-alert v-if="healthStatus === '异常'" type="warning" show-icon style="margin-bottom:12px" title="后端未连接">
            请先在项目根目录启动 API：<code>uvicorn src.api.main:app --host 0.0.0.0 --port 8000</code>
          </el-alert>
          <el-descriptions :column="1" border v-loading="loading">
            <el-descriptions-item label="健康"> {{ healthStatus }} </el-descriptions-item>
            <el-descriptions-item label="集合数"> {{ stats?.collections?.length ?? '-' }} </el-descriptions-item>
            <el-descriptions-item label="同步状态">
              <div v-for="s in stats?.sync_state" :key="s.source_type">
                {{ s.source_type }}: {{ s.last_sync_at || '未同步' }}
              </div>
              <span v-if="!stats?.sync_state?.length">-</span>
            </el-descriptions-item>
          </el-descriptions>
          <el-button type="primary" @click="fetchStats" style="margin-top:12px">刷新</el-button>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { api } from '@/api/client'

const loading = ref(false)
const healthStatus = ref('-')
const stats = ref(null)

async function fetchStats() {
  loading.value = true
  try {
    await api.health()
    healthStatus.value = '正常'
  } catch {
    healthStatus.value = '异常'
  }
  try {
    const { data } = await api.stats()
    stats.value = data
  } catch {
    stats.value = null
  }
  loading.value = false
}

onMounted(fetchStats)
</script>

<style scoped>
.page-title {
  margin: 0 0 20px 0;
  font-size: 20px;
}
</style>
