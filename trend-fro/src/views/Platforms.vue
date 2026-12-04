<template>
  <div class="platforms-page">
    <div class="page-header">
      <div class="header-left">
        <h2>平台对比</h2>
        <span class="subtitle">
          各主流内容平台热点数据监控
          <template v-if="dataStore.meta.date">· 数据日期 {{ dataStore.meta.date }}</template>
        </span>
      </div>
      <div class="header-right">
        <el-button :loading="loading" @click="reload">
          <el-icon class="el-icon--left"><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="dataStore.error"
      class="error-alert"
      type="error"
      :title="dataStore.error"
      :closable="false"
      show-icon
    />

    <el-empty v-if="!loading && !platforms.length" description="暂无平台数据" />

    <div v-else class="platforms-grid" v-loading="loading">
      <div
        v-for="platform in platforms"
        :key="platform.id"
        class="platform-column"
      >
        <el-card class="platform-card" shadow="hover" :body-style="{ padding: '0' }">
          <template #header>
            <div class="card-header">
              <div class="platform-info">
                <img
                  :src="getPlatformLogo(platform.id)"
                  class="platform-logo"
                  :alt="platform.name"
                  @error="handleImageError"
                >
                <span class="platform-name">{{ platform.name }}</span>
              </div>
              <el-tag
                size="small"
                effect="plain"
                round
                :type="getPlatformCount(platform.id) ? 'primary' : 'info'"
              >{{ getPlatformCount(platform.id) }} 条</el-tag>
            </div>
          </template>

          <div class="card-content">
            <el-table
              v-if="getPlatformHotlist(platform.id).length"
              :data="getPlatformHotlist(platform.id)"
              :show-header="false"
              style="width: 100%"
              size="small"
              class="mini-table"
            >
              <el-table-column prop="rank" width="40" align="center">
                <template #default="{ row }">
                  <span class="rank-number" :class="'rank-' + row.rank">{{ row.rank }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="title" min-width="150">
                <template #default="{ row }">
                  <span class="mini-link" :title="row.title" @click="showDetail(row, platform)">
                    {{ row.title }}
                  </span>
                </template>
              </el-table-column>
            </el-table>

            <div v-else class="empty-cell">
              <span>{{ isFailed(platform.id) ? '本轮抓取失败' : '当前暂无热点' }}</span>
            </div>

            <div class="card-footer">
              <el-button type="primary" link size="small" @click="goToPlatform(platform.id)">
                查看更多 <el-icon class="el-icon--right"><ArrowRight /></el-icon>
              </el-button>
            </div>
          </div>
        </el-card>
      </div>
    </div>

    <ArticleDialog ref="articleDialogRef" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useDataStore } from '@/stores/data'
import { getPlatformLogo } from '@/utils/platformLogo'
import ArticleDialog from '@/components/ArticleDialog.vue'

const router = useRouter()
const dataStore = useDataStore()

const loading = computed(() => dataStore.loading)
const hotlist = computed(() => dataStore.hotlist)
const platforms = computed(() => dataStore.platforms)

const articleDialogRef = ref<InstanceType<typeof ArticleDialog> | null>(null)

function getPlatformCount(platformId: string) {
  const fromStore = dataStore.platformCounts?.[platformId]
  if (typeof fromStore === 'number') return fromStore
  return hotlist.value.filter((item) => item.source_id === platformId).length
}

function getPlatformHotlist(platformId: string) {
  return hotlist.value
    .filter((item) => item.source_id === platformId)
    .sort((a, b) => (a.rank || 999) - (b.rank || 999))
    .slice(0, 5)
}

function isFailed(platformId: string) {
  return (dataStore.meta.failedIds || []).includes(platformId)
}

function showDetail(
  row: { title: string; url: string },
  platform: { id: string; name: string }
) {
  if (!row.url) return
  articleDialogRef.value?.open(row.url, row.title, platform.name)
}

function goToPlatform(platformId: string) {
  router.push({ path: '/hotlist', query: { platform: platformId } })
}

function handleImageError(e: Event) {
  const target = e.target as HTMLImageElement
  target.style.display = 'none'
}

async function reload() {
  await Promise.all([dataStore.fetchLatestHotlist(), dataStore.fetchPlatforms()])
}

onMounted(reload)
</script>

<style scoped>
.platforms-page {
  animation: fadeIn 0.5s ease-out;
}

.page-header {
  margin-bottom: 24px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}

.page-header h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 600;
  color: #303133;
}

.subtitle {
  font-size: 14px;
  color: #909399;
  margin-top: 8px;
  display: block;
}

.error-alert {
  margin-bottom: 16px;
}

.platforms-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(350px, 1fr));
  gap: 24px;
}

.platform-card {
  height: 100%;
  border: none;
  transition: all 0.3s;
  border-radius: 8px;
  overflow: hidden;
}

.platform-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.1);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  background: #fff;
  border-bottom: 1px solid #f0f2f5;
}

.platform-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.platform-logo {
  width: 24px;
  height: 24px;
  object-fit: contain;
}

.platform-name {
  font-weight: 600;
  font-size: 16px;
  color: #303133;
}

.card-content {
  background: #fff;
}

.mini-table {
  --el-table-border-color: transparent;
  --el-table-header-bg-color: transparent;
  --el-table-row-hover-bg-color: #f5f7fa;
}

.mini-table :deep(.el-table__inner-wrapper::before) {
  display: none;
}

.rank-number {
  font-weight: 700;
  color: #909399;
  font-size: 12px;
  font-family: 'Inter', monospace;
  width: 20px;
  display: inline-block;
}

.rank-1 { color: #f56c6c; font-size: 14px; }
.rank-2 { color: #e6a23c; font-size: 14px; }
.rank-3 { color: #faad14; font-size: 14px; }

.mini-link {
  color: #606266;
  font-size: 14px;
  cursor: pointer;
  transition: color 0.2s;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.5;
}

.mini-link:hover {
  color: #409eff;
}

.empty-cell {
  padding: 28px 16px;
  text-align: center;
  color: #c0c4cc;
  font-size: 13px;
}

.card-footer {
  padding: 12px 16px;
  border-top: 1px solid #f0f2f5;
  text-align: center;
  background-color: #fafafa;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
