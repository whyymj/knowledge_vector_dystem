<template>
  <div>
    <h2 class="page-title">RAG 问答</h2>
    <el-card shadow="hover">
      <el-input
        v-model="question"
        type="textarea"
        :rows="3"
        placeholder="输入问题，将基于知识库检索并生成回答"
      />
      <div style="margin-top:12px">
        <el-button type="primary" @click="ask" :loading="loading">提问</el-button>
        <span class="tip">取前 </span>
        <el-input-number v-model="k" :min="1" :max="20" size="small" />
        <span class="tip"> 条检索结果</span>
      </div>
      <el-divider />
      <div v-if="answer" class="answer-box">
        <div class="label">回答</div>
        <div class="answer">{{ answer }}</div>
      </div>
      <div v-if="sources?.length" class="sources">
        <div class="label">引用来源</div>
        <el-table :data="sources" size="small">
          <el-table-column prop="source_type" label="来源" width="90" />
          <el-table-column prop="source_id" label="源ID" width="100" show-overflow-tooltip />
          <el-table-column prop="content" label="内容" min-width="200" show-overflow-tooltip />
        </el-table>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '@/api/client'
import { ElMessage } from 'element-plus'

const question = ref('')
const k = ref(5)
const loading = ref(false)
const answer = ref('')
const sources = ref([])

async function ask() {
  if (!question.value.trim()) {
    ElMessage.warning('请输入问题')
    return
  }
  loading.value = true
  answer.value = ''
  sources.value = []
  try {
    const { data } = await api.ragGet({ query: question.value, k: k.value })
    answer.value = data.answer || ''
    sources.value = data.sources || []
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail?.message || e.message || '请求失败')
  }
  loading.value = false
}
</script>

<style scoped>
.page-title { margin: 0 0 20px 0; font-size: 20px; }
.answer-box { margin-top: 16px; }
.label { font-weight: 600; margin-bottom: 8px; color: #303133; }
.answer { white-space: pre-wrap; line-height: 1.6; padding: 12px; background: #f5f7fa; border-radius: 4px; }
.sources { margin-top: 20px; }
.tip { margin-left: 8px; color: #909399; font-size: 13px; }
</style>
