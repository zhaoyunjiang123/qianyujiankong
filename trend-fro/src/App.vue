<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <div class="header-content">
        <h1 class="logo" @click="goHome">
          <img :src="appLogo" alt="黔舆监控" class="logo-icon" />
          <span class="logo-text">黔舆监控</span>
        </h1>
        <el-menu
          :default-active="activeMenu"
          mode="horizontal"
          :ellipsis="false"
          router
          class="nav-menu"
        >
          <el-menu-item index="/">
            <el-icon><Odometer /></el-icon>仪表盘
          </el-menu-item>
          <el-menu-item index="/hotlist">
            <el-icon><List /></el-icon>热点榜单
          </el-menu-item>
          <el-menu-item index="/trends">
            <el-icon><DataLine /></el-icon>趋势分析
          </el-menu-item>
          <el-menu-item index="/platforms">
            <el-icon><Platform /></el-icon>平台对比
          </el-menu-item>
          <el-menu-item index="/ai">
            <el-icon><Cpu /></el-icon>AI 洞察
          </el-menu-item>
          <el-menu-item index="/alerts">
            <el-icon><Bell /></el-icon>热点预警
          </el-menu-item>
        </el-menu>
        <div class="header-actions">
          <el-tooltip
            :content="isConnected ? '实时连接正常' : '连接已断开，正在自动重连'"
            placement="bottom"
          >
            <el-tag
              :type="isConnected ? 'success' : 'danger'"
              effect="light"
              round
              class="status-tag"
            >
              <el-icon><Connection /></el-icon>
              {{ isConnected ? '在线' : '离线' }}
            </el-tag>
          </el-tooltip>
        </div>
      </div>
      <div v-if="dataStore.meta.date" class="data-bar">
        <span class="data-bar-item">
          <el-icon><Calendar /></el-icon>
          数据日期 {{ dataStore.meta.date }}
          <el-tag
            v-if="dataStore.meta.isFallback"
            size="small"
            type="warning"
            effect="plain"
            style="margin-left: 6px"
          >今日暂无数据，展示最近一天</el-tag>
        </span>
        <span v-if="dataStore.meta.timestamp" class="data-bar-item">
          <el-icon><Clock /></el-icon>
          抓取时间 {{ dataStore.meta.timestamp }}
        </span>
        <span class="data-bar-item">
          <el-icon><Files /></el-icon>
          共 {{ dataStore.hotlist.length }} 条 / {{ activePlatformCount }} 个平台
        </span>
        <span v-if="dataStore.meta.failedIds?.length" class="data-bar-item warn">
          <el-icon><Warning /></el-icon>
          {{ dataStore.meta.failedIds.length }} 个平台本轮抓取失败
        </span>
      </div>
    </el-header>
    <el-main class="app-main">
      <div class="main-content">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </div>
    </el-main>
  </el-container>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useWebSocketStore } from '@/stores/websocket'
import { useDataStore } from '@/stores/data'
import { getAppLogo } from '@/utils/platformLogo'

const route = useRoute()
const router = useRouter()
const websocketStore = useWebSocketStore()
const dataStore = useDataStore()

const activeMenu = computed(() => route.path)
const isConnected = computed(() => websocketStore.isConnected)
const appLogo = getAppLogo()

const activePlatformCount = computed(() => {
  const ids = new Set(dataStore.hotlist.map((i) => i.source_id))
  return ids.size
})

function goHome() {
  router.push('/')
}

onMounted(async () => {
  // 建立 WebSocket 连接（断线自动重连，内部带心跳）
  websocketStore.connectWebSocket()

  // 初始数据：WebSocket 首帧到达前先拉一次，避免首屏空窗
  if (!dataStore.hotlist.length) {
    await dataStore.fetchLatestHotlist()
  }
  if (!dataStore.platforms.length) {
    await dataStore.fetchPlatforms()
  }
})

onUnmounted(() => {
  websocketStore.disconnectWebSocket()
})
</script>

<style scoped>
.app-container {
  min-height: 100vh;
  background-color: #f5f7fa;
  display: flex;
  flex-direction: column;
}

.app-header {
  background-color: #fff;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08);
  padding: 0;
  height: auto;
  min-height: 64px;
  position: sticky;
  top: 0;
  z-index: 100;
}

.header-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  max-width: 1600px;
  margin: 0 auto;
  height: 64px;
  padding: 0 24px;
  gap: 16px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: #303133;
  cursor: pointer;
  min-width: 180px;
  flex-shrink: 0;
}

.logo-icon {
  width: 34px;
  height: 34px;
  object-fit: contain;
}

.logo-text {
  background: linear-gradient(45deg, #409eff, #36cfc9);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.nav-menu {
  flex: 1;
  border-bottom: none;
  background: transparent;
  justify-content: center;
  min-width: 0;
}

.nav-menu :deep(.el-menu-item) {
  font-size: 15px;
  font-weight: 500;
  color: #606266;
  height: 64px;
  line-height: 64px;
  margin: 0 6px;
  padding: 0 12px;
}

.nav-menu :deep(.el-menu-item.is-active) {
  color: #409eff;
  border-bottom: 3px solid #409eff;
  background: transparent !important;
}

.nav-menu :deep(.el-menu-item:hover) {
  background-color: rgba(64, 158, 255, 0.05) !important;
  color: #409eff;
}

.header-actions {
  display: flex;
  align-items: center;
  min-width: 90px;
  justify-content: flex-end;
  flex-shrink: 0;
}

.status-tag {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  height: 32px;
  font-size: 14px;
}

.data-bar {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
  max-width: 1600px;
  margin: 0 auto;
  width: 100%;
  box-sizing: border-box;
  padding: 7px 24px 9px;
  border-top: 1px solid #f0f2f5;
  font-size: 12px;
  color: #909399;
}

.data-bar-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.data-bar-item.warn {
  color: #e6a23c;
}

.app-main {
  flex: 1;
  padding: 0;
  overflow-x: hidden;
}

.main-content {
  max-width: 1600px;
  margin: 0 auto;
  padding: 24px;
  width: 100%;
  box-sizing: border-box;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

@media (max-width: 1200px) {
  .header-content {
    flex-wrap: wrap;
    height: auto;
    padding: 8px 16px;
  }

  .nav-menu {
    order: 3;
    width: 100%;
    justify-content: flex-start;
    overflow-x: auto;
  }

  .nav-menu :deep(.el-menu-item) {
    height: 44px;
    line-height: 44px;
  }
}
</style>
