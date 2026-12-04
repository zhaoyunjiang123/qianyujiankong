<template>
  <div class="dashboard">
    <div class="page-header">
      <div>
        <h2>仪表盘概览</h2>
        <span class="subtitle">
          实时监控热点数据趋势
          <template v-if="dataStore.meta.date">
            · 数据日期 {{ dataStore.meta.date }}
            <el-tag v-if="dataStore.meta.isFallback" size="small" type="warning" effect="plain">
              今日暂无数据，展示最近一天
            </el-tag>
          </template>
        </span>
      </div>
      <div class="header-actions">
        <el-button :loading="refreshing" @click="refresh">
          <el-icon class="el-icon--left"><Refresh /></el-icon>{{ refreshing ? '抓取中…' : '立即抓取' }}
        </el-button>
      </div>
    </div>

    <el-row :gutter="24">
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card" shadow="hover" :body-style="{ padding: '20px' }">
          <div class="stat-content">
            <div class="stat-icon hot">
              <el-icon><TrendCharts /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">热点总数</div>
              <div class="stat-value">{{ hotlist.length }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card" shadow="hover" :body-style="{ padding: '20px' }">
          <div class="stat-content">
            <div class="stat-icon platform">
              <el-icon><Platform /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">覆盖平台</div>
              <div class="stat-value">{{ activePlatformCount }} / {{ platforms.length }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card" shadow="hover" :body-style="{ padding: '20px' }">
          <div class="stat-content">
            <div class="stat-icon time">
              <el-icon><Clock /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">最后更新</div>
              <div class="stat-value text-sm">{{ lastUpdateText }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card" shadow="hover" :body-style="{ padding: '20px' }">
          <div class="stat-content">
            <div class="stat-icon status" :class="{ 'is-connected': isConnected }">
              <el-icon><Connection /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">连接状态</div>
              <div class="stat-value status-text" :class="{ 'is-connected': isConnected }">
                {{ isConnected ? '已连接' : '未连接' }}
              </div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="24" style="margin-top: 24px">
      <el-col :span="16" :xs="24" :lg="16">
        <el-card class="chart-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><DataLine /></el-icon>
                <span>每日热点数量</span>
              </div>
              <div class="header-tools">
                <el-radio-group v-model="chartDays" size="small" @change="loadTrend">
                  <el-radio-button :value="7">7 天</el-radio-button>
                  <el-radio-button :value="14">14 天</el-radio-button>
                  <el-radio-button :value="30">30 天</el-radio-button>
                </el-radio-group>
              </div>
            </div>
          </template>
          <div ref="chartRef" class="chart-container" v-loading="chartLoading"></div>
        </el-card>
      </el-col>
      <el-col :span="8" :xs="24" :lg="8">
        <el-card class="list-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><Trophy /></el-icon>
                <span>Top 10 热点</span>
              </div>
            </div>
          </template>
          <div class="hot-list-container">
            <el-table :data="topHotlist" stripe style="width: 100%" :show-header="true">
              <el-table-column prop="rank" label="排名" width="70" align="center">
                <template #default="{ row }">
                  <span class="rank-badge" :class="'rank-' + row.rank">{{ row.rank }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="title" label="标题" show-overflow-tooltip>
                <template #default="{ row }">
                  <span class="hot-title">{{ row.title }}</span>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { useDataStore } from '@/stores/data'
import { useWebSocketStore } from '@/stores/websocket'

const dataStore = useDataStore()
const websocketStore = useWebSocketStore()

const chartRef = ref<HTMLElement>()
const chartDays = ref(7)
const chartLoading = ref(false)
const refreshing = ref(false)
let chart: echarts.ECharts | null = null

const hotlist = computed(() => dataStore.hotlist)
const platforms = computed(() => dataStore.platforms)
const isConnected = computed(() => websocketStore.isConnected)

const activePlatformCount = computed(() => {
  const ids = new Set(hotlist.value.map((i) => i.source_id))
  return ids.size
})

const lastUpdateText = computed(() => {
  const ts = dataStore.meta.timestamp
  if (ts && /^\d{2}-\d{2}$/.test(ts)) {
    return ts.replace('-', ':')
  }
  if (websocketStore.lastUpdate) {
    const date = new Date(websocketStore.lastUpdate)
    if (!isNaN(date.getTime())) {
      return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    }
  }
  return '暂无数据'
})

const topHotlist = computed(() => {
  // 跨平台按平台内名次排序没有意义，这里按“平台内名次 + 平台名”取前 10
  return [...hotlist.value]
    .sort((a, b) => (a.rank || 999) - (b.rank || 999))
    .slice(0, 10)
    .map((item, index) => ({ ...item, rank: index + 1 }))
})

async function loadTrend() {
  chartLoading.value = true
  try {
    await dataStore.fetchDailyTrends(chartDays.value)
    updateChart()
  } finally {
    chartLoading.value = false
  }
}

function updateChart() {
  if (!chart) return

  const points = dataStore.trends
  // 当天无抓取数据用 null 断线，避免误读成“热点为 0”
  const seriesData = points.map((t) =>
    t.count > 0 || (t.platforms && t.platforms.length > 0) ? t.count : null
  )
  const option = {
    tooltip: {
      trigger: 'axis',
      formatter: (params: any[]) => {
        const p = params?.[0]
        if (!p) return ''
        const point = points[p.dataIndex]
        if (p.value === null || p.value === undefined) {
          return `${p.axisValue}<br/>当日无抓取数据`
        }
        const extra = point?.is_fallback ? '<br/>（当日无数据，展示最近有数据的日期）' : ''
        return `${p.axisValue}<br/>热点数量：<b>${p.value}</b>${extra}`
      }
    },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: points.map((t) => t.date.slice(5)), // MM-DD
      axisLine: { lineStyle: { color: '#c0c4cc' } },
      axisLabel: { color: '#909399' }
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { type: 'dashed', color: '#ebeef5' } },
      axisLabel: { color: '#909399' }
    },
    series: [
      {
        name: '热点数量',
        type: 'line',
        smooth: true,
        showSymbol: true,
        symbolSize: 6,
        connectNulls: false,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(64, 158, 255, 0.45)' },
            { offset: 1, color: 'rgba(64, 158, 255, 0.03)' }
          ])
        },
        itemStyle: { color: '#409eff' },
        data: seriesData
      }
    ]
  }

  chart.setOption(option, true)
}

function initChart() {
  if (!chartRef.value) return
  if (!chartRef.value.clientWidth || !chartRef.value.clientHeight) return
  chart = echarts.init(chartRef.value)
  updateChart()
  window.addEventListener('resize', handleResize)
}

function handleResize() {
  chart?.resize()
}

async function refresh() {
  refreshing.value = true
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
    refreshing.value = false
  }
}

// 数据变化时重画图表（WebSocket 推送更新后走势也要跟着变）
watch(() => dataStore.trends, updateChart, { deep: true })

onMounted(async () => {
  initChart()
  await Promise.all([dataStore.fetchLatestHotlist(), dataStore.fetchPlatforms()])
  await loadTrend()
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>

<style scoped>
.dashboard {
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
  line-height: 1.8;
}

.stat-card {
  border: none;
  transition: all 0.3s;
  height: 100%;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.stat-content {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  flex-shrink: 0;
}

.stat-icon.hot {
  background-color: rgba(64, 158, 255, 0.1);
  color: #409eff;
}

.stat-icon.platform {
  background-color: rgba(103, 194, 58, 0.1);
  color: #67c23a;
}

.stat-icon.time {
  background-color: rgba(230, 162, 60, 0.1);
  color: #e6a23c;
}

.stat-icon.status {
  background-color: rgba(245, 108, 108, 0.1);
  color: #f56c6c;
}

.stat-icon.status.is-connected {
  background-color: rgba(103, 194, 58, 0.1);
  color: #67c23a;
}

.stat-info {
  flex: 1;
  min-width: 0;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-bottom: 4px;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #303133;
}

.stat-value.text-sm {
  font-size: 20px;
}

.status-text {
  font-size: 18px;
  font-weight: 600;
  color: #f56c6c;
}

.status-text.is-connected {
  color: #67c23a;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.chart-container {
  height: 450px;
}

.list-card {
  height: 100%;
}

.hot-list-container {
  max-height: 450px;
  overflow-y: auto;
}

.rank-badge {
  display: inline-block;
  width: 24px;
  height: 24px;
  line-height: 24px;
  text-align: center;
  border-radius: 4px;
  background-color: #f0f2f5;
  color: #909399;
  font-weight: 600;
  font-size: 12px;
}

.rank-badge.rank-1 {
  background-color: #f56c6c;
  color: #fff;
}

.rank-badge.rank-2 {
  background-color: #e6a23c;
  color: #fff;
}

.rank-badge.rank-3 {
  background-color: #e6a23c;
  color: #fff;
  opacity: 0.8;
}

.hot-title {
  font-weight: 500;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
