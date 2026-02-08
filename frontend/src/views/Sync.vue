<template>
  <div>
    <h2 class="page-title">同步</h2>
    <el-card shadow="hover">
      <p>触发指定数据源或全部数据源的同步（与「数据摄入」类似，可由定时任务调用）。</p>
      <el-form inline>
        <el-form-item label="数据源">
          <el-select v-model="sourceType" placeholder="选择">
            <el-option label="全部" value="all" />
            <el-option label="Git" value="git" />
            <el-option label="Confluence" value="confluence" />
            <el-option label="Jira" value="jira" />
            <el-option label="会议" value="meeting" />
            <el-option label="本地文件" value="local" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="doSync" :loading="loading">触发同步</el-button>
        </el-form-item>
      </el-form>
      <el-alert v-if="syncResult" :title="`已同步 ${syncResult.synced ?? syncResult.chunks_ingested ?? 0} 条`" type="success" show-icon />
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'

const sourceType = ref('all')
const loading = ref(false)
const syncResult = ref(null)

async function doSync() {
  loading.value = true
  syncResult.value = null
  try {
    const { data } = await api.sync({ source_type: sourceType.value })
    syncResult.value = data
    ElMessage.success('同步完成')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '同步失败')
  }
  loading.value = false
}
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
</style>
