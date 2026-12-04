<template>
  <div class="trends-page">
    <div class="page-header">
      <div class="header-left">
        <h2>趋势分析</h2>
        <span class="subtitle">
          多维度分析热点数据变化趋势
          <template v-if="dataStore.meta.date">· 当前数据日期 {{ dataStore.meta.date }}</template>
        </span>
      </div>
      <div class="header-right">
        <el-radio-group v-model="selectedDays" size="small" @change="handleDaysChange">
          <el-radio-button :value="7">7 天</el-radio-button>
          <el-radio-button :value="14">14 天</el-radio-button>
          <el-radio-button :value="30">30 天</el-radio-button>
        </el-radio-group>
      </div>
    </div>

    <el-row :gutter="24">
      <el-col :span="24">
        <el-card class="chart-card" shadow="hover" v-loading="loading">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><Histogram /></el-icon>
                <span>热点数量趋势</span>
              </div>
              <el-tag size="small" effect="plain" type="info">
                近 {{ selectedDays }} 天共 {{ totalCount }} 条
              </el-tag>
            </div>
          </template>
          <div v-show="hasTrendData" ref="trendChartRef" class="chart-lg"></div>
          <el-empty v-if="!hasTrendData && !loading" description="暂无趋势数据" />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="24" style="margin-top: 24px">
      <el-col :span="12" :xs="24" :lg="12">
        <el-card class="chart-card" shadow="hover" v-loading="loadingComparison">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><DataAnalysis /></el-icon>
                <span>平台上榜数量对比</span>
              </div>
              <el-tag v-if="failedCount" size="small" type="warning" effect="plain">
                {{ failedCount }} 个平台抓取失败
              </el-tag>
            </div>
          </template>
          <div v-show="comparison.length" ref="platformChartRef" class="chart-md"></div>
          <el-empty v-if="!comparison.length && !loadingComparison" description="暂无平台数据" />
        </el-card>
      </el-col>
      <el-col :span="12" :xs="24" :lg="12">
        <el-card class="chart-card" shadow="hover" v-loading="loadingComparison">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><PieChart /></el-icon>
                <span>热点分布</span>
              </div>
            </div>
          </template>
          <div v-show="comparison.length" ref="pieChartRef" class="chart-md"></div>
          <el-empty v-if="!comparison.length && !loadingComparison" description="暂无平台数据" />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="24" style="margin-top: 24px">
      <el-col :span="24">
        <el-card class="table-card" shadow="hover" v-loading="loadingComparison">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><List /></el-icon>
                <span>各平台明细</span>
              </div>
            </div>
          </template>
          <el-table :data="comparison" stripe style="width: 100%">
            <el-table-column prop="platform_name" label="平台" width="160" />
            <el-table-column prop="count" label="上榜条数" width="110" align="center" sortable />
            <el-table-column prop="top_rank" label="最好名次" width="110" align="center">
              <template #default="{ row }">{{ row.top_rank || '-' }}</template>
            </el-table-column>
            <el-table-column label="榜首内容" min-width="400">
              <template #default="{ row }">
                <a
                  v-if="row.top_url"
                  :href="row.top_url"
                  target="_blank"
                  rel="noopener"
                  class="table-link"
                >{{ row.top_title || '（无标题）' }}</a>
                <span v-else class="muted">{{ row.failed ? '本轮抓取失败' : '暂无数据' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110" align="center">
              <template #default="{ row }">
                <el-tag v-if="row.failed" size="small" type="warning" effect="plain">抓取失败</el-tag>
                <el-tag v-else-if="row.count" size="small" type="success" effect="plain">正常</el-tag>
                <el-tag v-else size="small" type="info" effect="plain">无数据</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { useDataStore } from '@/stores/data'
import { trendsApi } from '@/api'
import type { PlatformComparison } from '@/api'

const dataStore = useDataStore()

const selectedDays = ref(7)
const loading = ref(false)
const loadingComparison = ref(false)
const comparison = ref<PlatformComparison[]>([])

const trendChartRef = ref<HTMLElement>()
const platformChartRef = ref<HTMLElement>()
const pieChartRef = ref<HTMLElement>()

let trendChart: echarts.ECharts | null = null
let platformChart: echarts.ECharts | null = null
let pieChart: echarts.ECharts | null = null

const hasTrendData = computed(() => dataStore.trends.some((t) => t.count > 0))
const totalCount = computed(() => dataStore.trends.reduce((sum, t) => sum + t.count, 0))
const failedCount = computed(() => comparison.value.filter((c) => c.failed).length)

/** 调色板（固定顺序，保证同一平台颜色稳定） */
const PALETTE = ['#409eff', '#67c23a', '#e6a23c', '#f56c6c', '#909399', '#36cfc9',
  '#b37feb', '#ffa940', '#5cdbd3', '#ff85c0', '#9ccc65', '#78909c',
  '#ffd666', '#69c0ff', '#d3adf7']

function colorOf(index: number) {
  return PALETTE[index % PALETTE.length]
}

/** 容器真正可见后再初始化，避免 display:none 下拿到 0 尺寸画布 */
function ensureChart(
  el: HTMLElement | undefined,
  instance: echarts.ECharts | null
): echarts.ECharts | null {
  if (!el) return instance
  // 元素不可见（无宽度）时跳过，等下次渲染
  if (!el.clientWidth || !el.clientHeight) return instance
  if (instance && !instance.isDisposed()) {
    instance.resize()
    return instance
  }
  return echarts.init(el)
}

/** 当天没有任何抓取数据时用 null 断开曲线，避免把“未抓取”误读成“热点为 0” */
function pointValue(t: { count: number; platforms: string[] }): number | null {
  return t.count > 0 || (t.platforms && t.platforms.length > 0) ? t.count : null
}

function renderTrendChart() {
  if (!trendChartRef.value || !hasTrendData.value) return
  trendChart = ensureChart(trendChartRef.value, trendChart)
  if (!trendChart) return
  const points = dataStore.trends

  trendChart.setOption(
    {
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
        data: points.map((t) => t.date.slice(5)),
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
          symbolSize: 7,
          connectNulls: false,
          data: points.map(pointValue),
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(64, 158, 255, 0.5)' },
              { offset: 1, color: 'rgba(64, 158, 255, 0.05)' }
            ])
          },
          itemStyle: { color: '#409eff', borderWidth: 2 }
        }
      ]
    },
    true
  )
}

function renderPlatformChart() {
  if (!platformChartRef.value || !comparison.value.length) return
  platformChart = ensureChart(platformChartRef.value, platformChart)
  if (!platformChart) return
  const rows = [...comparison.value].sort((a, b) => a.count - b.count)

  platformChart.setOption(
    {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: '3%', right: '8%', bottom: '3%', top: 10, containLabel: true },
      xAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { type: 'dashed' } } },
      yAxis: {
        type: 'category',
        data: rows.map((r) => r.platform_name),
        axisLabel: { color: '#606266' }
      },
      series: [
        {
          name: '上榜条数',
          type: 'bar',
          barMaxWidth: 18,
          data: rows.map((r, i) => ({
            value: r.count,
            itemStyle: { color: r.failed ? '#dcdfe6' : colorOf(i) }
          })),
          label: { show: true, position: 'right', color: '#909399', fontSize: 12 }
        }
      ]
    },
    true
  )
}

function renderPieChart() {
  if (!pieChartRef.value || !comparison.value.length) return
  pieChart = ensureChart(pieChartRef.value, pieChart)
  if (!pieChart) return
  const data = comparison.value
    .filter((c) => c.count > 0)
    .map((c) => ({ name: c.platform_name, value: c.count }))

  pieChart.setOption(
    {
      tooltip: { trigger: 'item', formatter: '{b}: {c} 条 ({d}%)' },
      legend: { type: 'scroll', orient: 'vertical', left: 'left', top: 'middle', textStyle: { color: '#606266' } },
      series: [
        {
          name: '热点分布',
          type: 'pie',
          radius: ['38%', '62%'],
          center: ['62%', '50%'],
          avoidLabelOverlap: true,
          itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
          label: { show: false },
          data
        }
      ]
    },
    true
  )
}

async function loadTrend() {
  loading.value = true
  try {
    await dataStore.fetchDailyTrends(selectedDays.value)
    await nextTick()
    renderTrendChart()
  } finally {
    loading.value = false
  }
}

async function loadComparison() {
  loadingComparison.value = true
  try {
    const result = (await trendsApi.getComparison()) as any
    comparison.value = result?.comparison || []
    await nextTick()
    renderPlatformChart()
    renderPieChart()
  } catch (e: any) {
    comparison.value = []
    ElMessage.error(e?.message || '获取平台对比数据失败')
  } finally {
    loadingComparison.value = false
  }
}

function handleDaysChange() {
  loadTrend()
}

function handleResize() {
  if (trendChart && !trendChart.isDisposed()) trendChart.resize()
  if (platformChart && !platformChart.isDisposed()) platformChart.resize()
  if (pieChart && !pieChart.isDisposed()) pieChart.resize()
}

onMounted(async () => {
  // 图表延后到数据就绪、容器可见后再 init（见 renderXxxChart）
  window.addEventListener('resize', handleResize)
  await Promise.all([loadTrend(), loadComparison()])
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  platformChart?.dispose()
  pieChart?.dispose()
})
</script>

<style scoped>
.trends-page {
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

.chart-lg {
  height: 400px;
}

.chart-md {
  height: 350px;
}

.chart-card,
.table-card {
  border: none;
  border-radius: 8px;
}

.table-link {
  color: #303133;
  text-decoration: none;
}

.table-link:hover {
  color: #409eff;
  text-decoration: underline;
}

.muted {
  color: #c0c4cc;
  font-size: 13px;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
