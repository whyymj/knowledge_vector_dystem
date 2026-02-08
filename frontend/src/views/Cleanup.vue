<template>
  <div>
    <h2 class="page-title">清理</h2>
    <el-card shadow="hover">
      <p>按数据源类型或集合名称删除向量集合，<strong>不可恢复</strong>，请谨慎操作。</p>
      <el-form inline>
        <el-form-item label="按数据源">
          <el-select v-model="sourceType" placeholder="选择类型" clearable style="width:160px">
            <el-option label="Git" value="git" />
            <el-option label="Confluence" value="confluence" />
            <el-option label="Jira" value="jira" />
            <el-option label="会议" value="meeting" />
            <el-option label="本地文件" value="local" />
          </el-select>
        </el-form-item>
        <el-form-item label="或按集合名">
          <el-input v-model="collectionName" placeholder="集合名称" clearable style="width:220px" />
        </el-form-item>
        <el-form-item>
          <el-button type="danger" @click="doCleanup" :loading="loading" :disabled="!sourceType && !collectionName">删除</el-button>
        </el-form-item>
      </el-form>
      <el-alert v-if="cleanupResult" :title="`已删除: ${cleanupResult.deleted}`" type="success" show-icon />
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'

const sourceType = ref('')
const collectionName = ref('')
const loading = ref(false)
const cleanupResult = ref(null)

async function doCleanup() {
  if (!sourceType.value && !collectionName.value) {
    ElMessage.warning('请选择数据源类型或填写集合名')
    return
  }
  if (sourceType.value && collectionName.value) {
    ElMessage.warning('只能选择其一：数据源类型 或 集合名')
    return
  }
  loading.value = true
  cleanupResult.value = null
  try {
    const params = sourceType.value ? { source_type: sourceType.value } : { collection_name: collectionName.value }
    const { data } = await api.cleanup(params)
    cleanupResult.value = data
    ElMessage.success('清理完成')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '清理失败')
  }
  loading.value = false
}
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
</style>
