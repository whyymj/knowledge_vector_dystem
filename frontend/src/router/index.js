import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/layout/Layout.vue'

const routes = [
  {
    path: '/',
    component: Layout,
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'Dashboard', component: () => import('@/views/Dashboard.vue'), meta: { title: '概览' } },
      { path: 'search', name: 'Search', component: () => import('@/views/Search.vue'), meta: { title: '知识搜索' } },
      { path: 'rag', name: 'RAG', component: () => import('@/views/Rag.vue'), meta: { title: 'RAG 问答' } },
      { path: 'ingest', name: 'Ingest', component: () => import('@/views/Ingest.vue'), meta: { title: '数据摄入' } },
      { path: 'sync', name: 'Sync', component: () => import('@/views/Sync.vue'), meta: { title: '同步' } },
      { path: 'cleanup', name: 'Cleanup', component: () => import('@/views/Cleanup.vue'), meta: { title: '清理' } },
      { path: 'chroma', name: 'ChromaManage', component: () => import('@/views/ChromaManage.vue'), meta: { title: 'Chroma 管理' } },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
