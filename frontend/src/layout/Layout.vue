<template>
  <el-container class="layout">
    <el-aside width="220px" class="aside">
      <div class="logo">知识向量系统</div>
      <el-menu
        :default-active="activeMenu"
        router
        class="menu"
        background-color="#1a1d24"
        text-color="#a3a6ad"
        active-text-color="#409eff"
      >
        <el-menu-item index="/dashboard">
          <el-icon><DataLine /></el-icon>
          <span>概览</span>
        </el-menu-item>
        <el-menu-item index="/search">
          <el-icon><Search /></el-icon>
          <span>知识搜索</span>
        </el-menu-item>
        <el-menu-item index="/rag">
          <el-icon><ChatDotRound /></el-icon>
          <span>RAG 问答</span>
        </el-menu-item>
        <el-menu-item index="/ingest">
          <el-icon><Upload /></el-icon>
          <span>数据摄入</span>
        </el-menu-item>
        <el-menu-item index="/sync">
          <el-icon><Refresh /></el-icon>
          <span>同步</span>
        </el-menu-item>
        <el-menu-item index="/cleanup">
          <el-icon><Delete /></el-icon>
          <span>清理</span>
        </el-menu-item>
        <el-menu-item index="/chroma">
          <el-icon><Box /></el-icon>
          <span>Chroma 管理</span>
        </el-menu-item>
      </el-menu>
    </el-aside>
    <el-main class="main">
      <router-view v-slot="{ Component }">
        <component :is="Component" />
      </router-view>
    </el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { DataLine, Search, ChatDotRound, Upload, Refresh, Delete, Box } from '@element-plus/icons-vue'

const route = useRoute()
const activeMenu = computed(() => route.path)
</script>

<style scoped>
.layout {
  min-height: 100vh;
  background: #f0f2f5;
}
.aside {
  background: #1a1d24;
}
.logo {
  height: 56px;
  line-height: 56px;
  text-align: center;
  color: #fff;
  font-weight: 600;
  font-size: 15px;
  border-bottom: 1px solid #2c2f36;
}
.menu {
  border-right: none;
}
.main {
  padding: 20px;
  overflow-x: hidden;
}
</style>
