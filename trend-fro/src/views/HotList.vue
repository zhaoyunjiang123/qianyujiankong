<template>
  <div class="hotlist-page">
    <div class="page-header">
      <div class="header-left">
        <h2>热点榜单</h2>
        <span class="subtitle">
          汇聚全网热门内容，实时掌握流量趋势
          <template v-if="dataStore.meta.date">
            · 数据日期 {{ dataStore.meta.date }}
            <el-tag v-if="dataStore.meta.isFallback" size="small" type="warning" effect="plain">
              今日暂无数据
            </el-tag>
          </template>
        </span>
      </div>
      <div class="header-right">
        <el-date-picker
          v-model="selectedDate"
          type="date"
          placeholder="选择日期"
          size="default"
          value-format="YYYY-MM-DD"
          :disabled-date="disabledDate"
          :clearable="true"
          style="width: 150px; margin-right: 10px"
          @change="handleDateChange"
        />
        <el-button @click="triggerCrawl" :loading="crawling">
          <el-icon class="el-icon--left"><Download /></el-icon>{{ crawling ? '已提交…' : '立即抓取' }}
        </el-button>
        <el-button type="primary" @click="refreshData" :loading="loading">
          <el-icon class="el-icon--left"><Refresh /></el-icon>{{ loading ? '加载中…' : '刷新数据' }}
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
    >
      <template #default>
        <span>请确认后端服务已启动，或点击“刷新数据”重试。</span>
      </template>
    </el-alert>

    <el-card class="filter-card" shadow="never">
      <div class="filter-container">
        <div class="filter-item platform-filter">
          <span class="filter-label">所属平台：</span>
          <div class="platform-list">
            <div
              class="platform-option"
              :class="{ active: selectedPlatform === '' }"
              @click="handlePlatformSelect('')"
            >
              <span class="platform-name">全部平台</span>
              <span class="platform-count">{{ hotlist.length }}</span>
            </div>
            <div
              v-for="platform in platforms"
              :key="platform.id"
              class="platform-option"
              :class="{ active: selectedPlatform === platform.id, empty: !platformCount(platform.id) }"
              @click="handlePlatformSelect(platform.id)"
            >
              <img
                :src="getPlatformLogo(platform.id)"
                class="platform-logo"
                :alt="platform.name"
                @error="handleImageError"
              >
              <span class="platform-name">{{ platform.name }}</span>
              <span class="platform-count">{{ platformCount(platform.id) }}</span>
            </div>
          </div>
        </div>

        <div class="filter-item search-item">
          <el-input
            v-model="searchKeyword"
            placeholder="输入关键词搜索热点..."
            style="width: 320px"
            clearable
          >
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
          </el-input>
        </div>
      </div>
    </el-card>

    <el-card class="table-card" shadow="hover">
      <el-table
        :data="paginatedHotlist"
        stripe
        style="width: 100%"
        v-loading="loading"
        :header-cell-style="{ background: '#f5f7fa', color: '#606266' }"
      >
        <el-table-column prop="rank" label="排名" width="80" align="center">
          <template #default="{ row }">
            <span class="rank-badge" :class="'rank-' + row.displayRank">{{ row.displayRank }}</span>
          </template>
        </el-table-column>

        <el-table-column prop="title" label="热点标题" min-width="380">
          <template #default="{ row }">
            <a
              :href="row.url || undefined"
              target="_blank"
              rel="noopener"
              class="title-link"
            >
              {{ row.title }}
              <el-icon v-if="row.url" class="link-icon"><TopRight /></el-icon>
            </a>
          </template>
        </el-table-column>

        <el-table-column label="来源" width="150" align="center">
          <template #default="{ row }">
            <div class="source-cell">
              <img
                :src="getPlatformLogo(row.source_id)"
                class="source-logo"
                alt=""
                @error="handleImageError"
              >
              <span class="source-name">{{ platformName(row.source_id) }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column label="上榜次数" width="100" align="center">
          <template #default="{ row }">
            <span class="count-text">{{ row.count || 1 }}</span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="150" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              type="primary"
              link
              size="small"
              @click="showDetail(row)"
            >
              查看详情
            </el-button>
            <el-button
              type="info"
              link
              size="small"
              :disabled="!row.url"
              @click="openLink(row.url)"
            >
              原文
            </el-button>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty :description="emptyText" />
        </template>
      </el-table>

      <div class="pagination-container">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          background
          layout="total, sizes, prev, pager, next, jumper"
          :page-sizes="[20, 50, 100]"
          :total="filteredHotlist.length"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
    </el-card>

    <!-- 详情弹窗：系统内抓取正文，避免直接打开原链被风控 -->
    <ArticleDialog ref="articleDialogRef" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useDataStore } from '@/stores/data'
import { getPlatformLogo } from '@/utils/platformLogo'
import ArticleDialog from '@/components/ArticleDialog.vue'

const dataStore = useDataStore()
const route = useRoute()
const router = useRouter()

const searchKeyword = ref('')
const selectedPlatform = ref('')
const selectedDate = ref<string>('')
const currentPage = ref(1)
const pageSize = ref(20)
const crawling = ref(false)
const loading = computed(() => dataStore.loading)

const articleDialogRef = ref<InstanceType<typeof ArticleDialog> | null>(null)

/** 打开详情弹窗（后端抓取正文，避免原链被风控） */
function showDetail(row: { title: string; url: string; source_id: string }) {
  if (!row.url) {
    return
  }
  articleDialogRef.value?.open(row.url, row.title, platformName(row.source_id))
}

const hotlist = computed(() => dataStore.hotlist)
const platforms = computed(() => dataStore.platforms)

const emptyText = computed(() => {
  if (dataStore.error) return '数据加载失败'
  if (searchKeyword.value) return `没有匹配「${searchKeyword.value}」的热点`
  if (selectedPlatform.value) return `${platformName(selectedPlatform.value)} 当前暂无热点`
  return '暂无热点数据'
})

function platformCount(platformId: string) {
  const fromStore = dataStore.platformCounts?.[platformId]
  if (typeof fromStore === 'number') return fromStore
  return hotlist.value.filter((i) => i.source_id === platformId).length
}

function platformName(id: string) {
  return dataStore.platformName(id)
}

/** 参与筛选与展示的列表（带展示名次） */
const filteredHotlist = computed(() => {
  let result = hotlist.value

  if (selectedPlatform.value) {
    result = result.filter((item) => item.source_id === selectedPlatform.value)
  }

  if (searchKeyword.value) {
    const keyword = searchKeyword.value.trim().toLowerCase()
    result = result.filter(
      (item) =>
        (item.title || '').toLowerCase().includes(keyword) ||
        platformName(item.source_id).toLowerCase().includes(keyword)
    )
  }

  // 全部平台视图：按列表顺序全局连续编号；单平台视图保留该平台本地名次
  if (!selectedPlatform.value) {
    return result.map((item, index) => ({ ...item, displayRank: index + 1 }))
  }
  return result
    .slice()
    .sort((a, b) => (a.rank || 999) - (b.rank || 999))
    .map((item) => ({ ...item, displayRank: item.rank || 0 }))
})

const paginatedHotlist = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredHotlist.value.slice(start, start + pageSize.value)
})

watch([selectedPlatform, searchKeyword], () => {
  currentPage.value = 1
})

watch(
  () => route.query.platform,
  (platform) => {
    if (typeof platform === 'string') {
      selectedPlatform.value = platform
    }
  },
  { immediate: true }
)

watch(selectedPlatform, (platform) => {
  const query = { ...route.query }
  if (platform) {
    query.platform = platform
  } else {
    delete query.platform
  }
  // 只在确实变化时替换，避免无意义的导航
  if (query.platform !== route.query.platform) {
    router.replace({ query })
  }
})

function openLink(url: string) {
  if (!url) return
  window.open(url, '_blank', 'noopener')
}

function handlePlatformSelect(platformId: string) {
  selectedPlatform.value = platformId
}

function handlePageChange(page: number) {
  currentPage.value = page
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function handleSizeChange(size: number) {
  pageSize.value = size
  currentPage.value = 1
}

function handleImageError(e: Event) {
  const target = e.target as HTMLImageElement
  target.style.display = 'none'
}

function disabledDate(date: Date) {
  // 不允许选未来日期
  return date.getTime() > Date.now()
}

async function handleDateChange() {
  currentPage.value = 1
  await dataStore.fetchLatestHotlist(selectedDate.value || undefined)
}

async function refreshData() {
  await dataStore.fetchLatestHotlist(selectedDate.value || undefined)
}

/** 触发后端抓取一轮（长任务，提交后由 WebSocket 推送结果） */
async function triggerCrawl() {
  crawling.value = true
  try {
    const result: any = await dataStore.triggerRefresh()
    if (result?.started) {
      ElMessage.success(result.message || '已开始抓取，请稍候')
    } else {
      ElMessage.info(result?.message || '抓取任务已在运行')
    }
  } catch (e: any) {
    ElMessage.error(e?.message || '触发抓取失败')
  } finally {
    crawling.value = false
  }
}

onMounted(async () => {
  await Promise.all([dataStore.fetchLatestHotlist(), dataStore.fetchPlatforms()])
})
</script>

<style scoped>
.hotlist-page {
  animation: fadeIn 0.5s ease-out;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 24px;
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

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.error-alert {
  margin-bottom: 16px;
}

.filter-card {
  margin-bottom: 24px;
  border: none;
  background: #fff;
  border-radius: 8px;
}

.filter-container {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.filter-item {
  display: flex;
  align-items: flex-start;
}

.platform-filter {
  width: 100%;
}

.filter-label {
  font-size: 14px;
  color: #606266;
  font-weight: 600;
  margin-top: 8px;
  min-width: 80px;
}

.platform-list {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  flex: 1;
}

.platform-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 20px;
  border: 1px solid #dcdfe6;
  cursor: pointer;
  transition: all 0.25s;
  background: #fff;
}

.platform-option:hover {
  border-color: #409eff;
  color: #409eff;
  transform: translateY(-2px);
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.12);
}

.platform-option.active {
  background: #409eff;
  border-color: #409eff;
  color: #fff;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.3);
}

.platform-option.active .platform-count {
  background: rgba(255, 255, 255, 0.25);
  color: #fff;
}

.platform-option.empty {
  opacity: 0.65;
}

.platform-logo {
  width: 18px;
  height: 18px;
  object-fit: contain;
  border-radius: 4px;
}

.platform-option.active .platform-logo {
  background: #fff;
  padding: 1px;
}

.platform-name {
  font-size: 14px;
}

.platform-count {
  font-size: 12px;
  padding: 0 7px;
  border-radius: 10px;
  background: #f0f2f5;
  color: #909399;
  line-height: 18px;
}

.search-item {
  width: 100%;
  justify-content: flex-end;
  border-top: 1px solid #ebeef5;
  padding-top: 16px;
}

.table-card {
  border: none;
  border-radius: 8px;
}

.source-cell {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.source-logo {
  width: 20px;
  height: 20px;
  object-fit: contain;
}

.source-name {
  font-size: 13px;
}

.count-text {
  color: #909399;
  font-size: 13px;
}

.rank-badge {
  display: inline-block;
  width: 28px;
  height: 28px;
  line-height: 28px;
  text-align: center;
  border-radius: 6px;
  background-color: #f0f2f5;
  color: #909399;
  font-weight: 600;
  font-size: 14px;
}

.rank-badge.rank-1 {
  background-color: #f56c6c;
  color: #fff;
  box-shadow: 0 2px 6px rgba(245, 108, 108, 0.4);
}

.rank-badge.rank-2 {
  background-color: #e6a23c;
  color: #fff;
  box-shadow: 0 2px 6px rgba(230, 162, 60, 0.4);
}

.rank-badge.rank-3 {
  background-color: #faad14;
  color: #fff;
  opacity: 0.9;
}

.title-link {
  color: #303133;
  text-decoration: none;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  transition: color 0.2s;
  line-height: 1.6;
}

.title-link:hover {
  color: #409eff;
}

.link-icon {
  font-size: 12px;
  opacity: 0.35;
  transition: opacity 0.2s;
}

.title-link:hover .link-icon {
  opacity: 1;
}

.pagination-container {
  margin-top: 24px;
  display: flex;
  justify-content: flex-end;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
