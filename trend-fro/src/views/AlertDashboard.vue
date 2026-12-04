<template>
  <div class="alert-dashboard">
    <div class="page-header">
      <div class="header-left">
        <h2>热点爆发预警</h2>
        <span class="subtitle">实时监测贵州舆情热点：跨平台扩散 · 敏感突发 · 排名飙升 · 新上榜高位</span>
      </div>
      <div class="header-right">
        <el-tag :type="connectionStatus.type" effect="dark">
          <el-icon v-if="connectionStatus.connected"><Connection /></el-icon>
          <el-icon v-else><CircleClose /></el-icon>
          {{ connectionStatus.text }}
        </el-tag>
        <el-button @click="openConfig">
          <el-icon class="el-icon--left"><Setting /></el-icon>预警设置
        </el-button>
        <el-button @click="sendTestNotification" :loading="testingNotification">
          <el-icon class="el-icon--left"><Promotion /></el-icon>测试推送
        </el-button>
        <el-button type="primary" @click="refreshData" :loading="loading">
          <el-icon class="el-icon--left"><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <el-row :gutter="20" class="stats-row">
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card critical" shadow="hover">
          <div class="stat-content">
            <div class="stat-icon">🔴</div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.critical }}</div>
              <div class="stat-label">紧急预警</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card high" shadow="hover">
          <div class="stat-content">
            <div class="stat-icon">🟠</div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.high }}</div>
              <div class="stat-label">高优先级</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card medium" shadow="hover">
          <div class="stat-content">
            <div class="stat-icon">🟡</div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.medium }}</div>
              <div class="stat-label">中优先级</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6" :xs="12" :sm="12" :md="6">
        <el-card class="stat-card total" shadow="hover">
          <div class="stat-content">
            <div class="stat-icon">📊</div>
            <div class="stat-info">
              <div class="stat-value">{{ stats.total }}</div>
              <div class="stat-label">24h 预警总数</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 预警列表 -->
    <el-row :gutter="20" style="margin-top: 24px">
      <el-col :span="16" :xs="24" :lg="16">
        <el-card class="alert-list-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><Bell /></el-icon>
                <span>{{ tab === 'topics' ? '监控中的话题' : '预警历史' }}</span>
              </div>
              <div class="header-actions">
                <el-radio-group v-model="tab" size="small" @change="onTabChange">
                  <el-radio-button value="topics">监控话题</el-radio-button>
                  <el-radio-button value="history">预警历史</el-radio-button>
                </el-radio-group>
                <el-radio-group v-model="filterLevel" size="small" style="margin-left: 10px">
                  <el-radio-button value="all">全部</el-radio-button>
                  <el-radio-button value="critical">紧急</el-radio-button>
                  <el-radio-button value="high">高</el-radio-button>
                  <el-radio-button value="medium">中</el-radio-button>
                  <el-radio-button value="low">低</el-radio-button>
                </el-radio-group>
              </div>
            </div>
          </template>

          <div v-loading="loading" class="alert-list">
            <template v-if="tab === 'topics'">
              <div
                v-for="alert in filteredAlerts"
                :key="alert.topic.topic_id"
                class="alert-item"
                :class="`level-${alert.topic.alert_level}`"
              >
                <div class="alert-header">
                  <div class="alert-level-badge" :class="alert.topic.alert_level">
                    {{ getLevelText(alert.topic.alert_level) }}
                  </div>
                  <div class="alert-time">{{ formatTime(alert.topic.last_updated_at) }}</div>
                </div>

                <div class="alert-title">{{ alert.topic.topic_title }}</div>

                <div class="alert-metrics">
                  <el-tag size="small" effect="plain" class="metric-tag">
                    热度: {{ Number(alert.topic.overall_heat_score || 0).toFixed(1) }}
                  </el-tag>
                  <el-tag size="small" effect="plain" class="metric-tag">
                    增速: {{ Number(alert.topic.heat_growth_rate || 0).toFixed(3) }}
                  </el-tag>
                  <el-tag size="small" effect="plain" class="metric-tag">
                    {{ alert.topic.cross_platform_count }} 个平台
                  </el-tag>
                  <el-tag
                    v-if="alert.confidence_score"
                    size="small"
                    effect="plain"
                    type="success"
                    class="metric-tag"
                  >
                    置信度 {{ (Number(alert.confidence_score) * 100).toFixed(0) }}%
                  </el-tag>
                </div>

                <div class="alert-platforms">
                  <span
                    v-for="(platform, pid) in alert.topic.platforms"
                    :key="pid"
                    class="platform-tag"
                  >
                    {{ platform.name }} #{{ platform.rank }}
                    <span v-if="platform.rank_change > 0" class="rank-up">↑{{ platform.rank_change }}</span>
                    <span v-else-if="platform.rank_change < 0" class="rank-down">↓{{ Math.abs(platform.rank_change) }}</span>
                  </span>
                </div>

                <div class="alert-reason" v-if="alert.alert_reason">
                  <el-icon><Warning /></el-icon>
                  {{ alert.alert_reason }}
                </div>

                <div class="alert-action" v-if="alert.recommended_action">
                  <el-icon><InfoFilled /></el-icon>
                  {{ alert.recommended_action }}
                </div>
              </div>

              <el-empty v-if="!loading && filteredAlerts.length === 0" description="暂无预警数据">
                <template #description>
                  <p>暂无预警数据</p>
                  <p class="empty-hint">预警需在「预警设置」中确认已启用，且需等待下一轮抓取分析</p>
                </template>
              </el-empty>
            </template>

            <template v-else>
              <div
                v-for="item in filteredHistory"
                :key="item.alert_id"
                class="alert-item"
                :class="`level-${item.alert_level}`"
              >
                <div class="alert-header">
                  <div class="alert-level-badge" :class="item.alert_level">
                    {{ getLevelText(item.alert_level) }}
                  </div>
                  <div class="alert-time">{{ formatTime(item.alert_time) }}</div>
                </div>
                <div class="alert-title">{{ item.topic_title }}</div>
                <div class="alert-metrics">
                  <el-tag size="small" effect="plain" class="metric-tag">
                    热度: {{ Number(item.heat_score || 0).toFixed(1) }}
                  </el-tag>
                </div>
                <div class="alert-reason" v-if="item.alert_reason">
                  <el-icon><Warning /></el-icon>
                  {{ item.alert_reason }}
                </div>
                <div class="alert-action" v-if="item.recommended_action">
                  <el-icon><InfoFilled /></el-icon>
                  {{ item.recommended_action }}
                </div>
              </div>

              <el-empty v-if="!loading && filteredHistory.length === 0" description="该时间范围内没有预警记录" />
            </template>
          </div>
        </el-card>
      </el-col>

      <!-- 图表 -->
      <el-col :span="8" :xs="24" :lg="8">
        <el-card class="chart-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><TrendCharts /></el-icon>
                <span>预警趋势（24h）</span>
              </div>
            </div>
          </template>
          <div ref="alertTrendChartRef" class="chart-sm"></div>
        </el-card>

        <el-card class="chart-card" shadow="hover" style="margin-top: 20px">
          <template #header>
            <div class="card-header">
              <div class="header-title">
                <el-icon><PieChart /></el-icon>
                <span>级别分布</span>
              </div>
            </div>
          </template>
          <div ref="levelPieChartRef" class="chart-xs"></div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 预警配置抽屉 -->
    <el-drawer v-model="configVisible" title="预警设置" size="420px">
      <div v-loading="configLoading" class="config-body">
        <el-alert
          type="info"
          :closable="false"
          show-icon
          title="修改会在下一轮扫描生效，并保存到 config/alert_overrides.json"
          style="margin-bottom: 18px"
        />

        <el-form label-position="top">
          <el-form-item label="触发预警的最少平台数">
            <el-input-number v-model="configForm.min_platform_count" :min="1" :max="10" />
            <div class="form-hint">同一话题在 N 个平台同时上榜才计入跨平台扩散</div>
          </el-form-item>

          <el-form-item label="排名上升触发阈值（位）">
            <el-input-number v-model="configForm.rank_jump_threshold" :min="1" :max="50" />
            <div class="form-hint">达到该值记中危，达到两倍记高危</div>
          </el-form-item>

          <el-form-item label="同话题冷却时间（分钟）">
            <el-input-number v-model="configForm.alert_cooldown_minutes" :min="5" :max="1440" :step="5" />
            <div class="form-hint">冷却期内同话题不重复预警（级别升高除外）</div>
          </el-form-item>

          <el-form-item label="单轮最多预警条数">
            <el-input-number v-model="configForm.max_hits_per_cycle" :min="1" :max="100" />
          </el-form-item>

          <el-divider />

          <el-form-item label="外部通知状态">
            <div class="notify-status">
              <el-tag :type="configForm.notify_enabled ? 'success' : 'info'" effect="plain">
                {{ configForm.notify_enabled ? '已启用外部推送' : '外部推送已关闭' }}
              </el-tag>
              <el-tag effect="plain" type="warning">
                最低推送级别：{{ getLevelText(configForm.notify_min_level) }}
              </el-tag>
            </div>
            <div class="form-hint">
              未配置任何 webhook 时，预警只在页面内展示（可在 config/config.yaml 的
              notification.channels 段配置飞书/钉钉/企业微信）
            </div>
          </el-form-item>
        </el-form>
      </div>

      <template #footer>
        <div class="drawer-footer">
          <el-button @click="configVisible = false">取消</el-button>
          <el-button type="primary" :loading="configSaving" @click="saveConfig">保存并生效</el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { alertsApi, resolveWsBase } from '@/api'

interface AlertTopic {
  topic_id: string
  topic_title: string
  overall_heat_score: number
  heat_growth_rate: number
  cross_platform_count: number
  alert_level: 'critical' | 'high' | 'medium' | 'low'
  platforms: Record<string, { name: string; rank: number; rank_change: number }>
  last_updated_at: string
}

interface Alert {
  alert_id: string
  alert_level: string
  alert_reason: string
  recommended_action: string
  confidence_score: number
  topic: AlertTopic
  created_at: string
}

interface HistoryItem {
  alert_id: string
  topic_id: string
  topic_title: string
  alert_level: string
  alert_reason: string
  recommended_action: string
  alert_time: string
  heat_score: number
}

const loading = ref(false)
const testingNotification = ref(false)
const tab = ref<'topics' | 'history'>('topics')
const alerts = ref<Alert[]>([])
const history = ref<HistoryItem[]>([])
const filterLevel = ref('all')

const statistics = ref<{
  total_alerts: number
  unique_topics: number
  level_distribution: Record<string, number>
}>({ total_alerts: 0, unique_topics: 0, level_distribution: {} })

const connectionStatus = ref({
  connected: false,
  type: 'info' as 'success' | 'info' | 'warning' | 'danger',
  text: '未连接'
})

const stats = computed(() => {
  const dist = statistics.value.level_distribution || {}
  return {
    critical: dist.critical || 0,
    high: dist.high || 0,
    medium: dist.medium || 0,
    low: dist.low || 0,
    total: statistics.value.total_alerts || 0
  }
})

const filteredAlerts = computed(() => {
  if (filterLevel.value === 'all') return alerts.value
  return alerts.value.filter((a) => a.topic.alert_level === filterLevel.value)
})

const filteredHistory = computed(() => {
  if (filterLevel.value === 'all') return history.value
  return history.value.filter((h) => h.alert_level === filterLevel.value)
})

const alertTrendChartRef = ref<HTMLElement>()
const levelPieChartRef = ref<HTMLElement>()
let alertTrendChart: echarts.ECharts | null = null
let levelPieChart: echarts.ECharts | null = null

let ws: WebSocket | null = null
let reconnectTimer: number | null = null
let pingTimer: number | null = null
let retryCount = 0
let destroyed = false

// 配置抽屉
const configVisible = ref(false)
const configLoading = ref(false)
const configSaving = ref(false)
const configForm = ref({
  min_platform_count: 2,
  rank_jump_threshold: 5,
  alert_cooldown_minutes: 60,
  max_hits_per_cycle: 30,
  notify_enabled: true,
  notify_min_level: 'medium'
})

function getLevelText(level: string): string {
  const map: Record<string, string> = {
    critical: '紧急',
    high: '高',
    medium: '中',
    low: '低'
  }
  return map[level] || level
}

function formatTime(isoTime: string): string {
  if (!isoTime) return ''
  const date = new Date(isoTime)
  if (isNaN(date.getTime())) return isoTime
  return date.toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

async function refreshData(showMessage = false) {
  loading.value = true
  try {
    const result: any = await alertsApi.getTopics('low', 200)

    if (result?.success) {
      alerts.value = (result.data || []).map(
        (topic: AlertTopic & {
          alert_reason?: string
          recommended_action?: string
          confidence_score?: number
        }) => ({
          alert_id: topic.topic_id,
          alert_level: topic.alert_level,
          alert_reason: topic.alert_reason || '',
          recommended_action: topic.recommended_action || '',
          topic,
          created_at: topic.last_updated_at,
          confidence_score: topic.confidence_score || 0
        })
      )
    }

    try {
      const statResult: any = await alertsApi.getStatistics(24)
      if (statResult?.success && statResult.data) {
        statistics.value = statResult.data
      }
    } catch (e) {
      console.error('获取统计数据失败:', e)
    }

    await renderCharts()
    if (showMessage) ElMessage.success('数据已更新')
  } catch (error: any) {
    console.error('获取数据失败:', error)
    ElMessage.error(error?.message || '获取预警数据失败')
  } finally {
    loading.value = false
  }
}

async function loadHistory() {
  loading.value = true
  try {
    const result: any = await alertsApi.getHistory(72, 'low')
    history.value = result?.success ? result.data || [] : []
  } catch (error: any) {
    ElMessage.error(error?.message || '获取预警历史失败')
    history.value = []
  } finally {
    loading.value = false
  }
}

function onTabChange() {
  if (tab.value === 'history' && !history.value.length) {
    loadHistory()
  }
}

async function sendTestNotification() {
  testingNotification.value = true
  try {
    const result: any = await alertsApi.testNotification()

    if (result?.success) {
      const failed = Object.entries(result.results || {})
        .filter(([, ok]) => !ok)
        .map(([name]) => name)
      if (failed.length) {
        ElMessage.warning(`部分渠道发送失败：${failed.join('、')}`)
      } else {
        ElMessage.success(`测试消息已发送至：${(result.channels || []).join('、')}`)
      }
    } else {
      ElMessage.error(result?.error || '测试发送失败')
    }
  } catch (error: any) {
    ElMessage.error(error?.message || '测试发送失败')
  } finally {
    testingNotification.value = false
  }
}

async function openConfig() {
  configVisible.value = true
  configLoading.value = true
  try {
    const result: any = await alertsApi.getConfig()
    if (result?.success && result.data) {
      const d = result.data
      configForm.value = {
        min_platform_count: d.min_platform_count ?? 2,
        rank_jump_threshold: d.rank_jump_threshold ?? 5,
        alert_cooldown_minutes: d.alert_cooldown_minutes ?? 60,
        max_hits_per_cycle: d.max_hits_per_cycle ?? 30,
        notify_enabled: d.notify_enabled ?? true,
        notify_min_level: d.notify_min_level || 'medium'
      }
    }
  } catch (error: any) {
    ElMessage.error(error?.message || '读取预警配置失败')
  } finally {
    configLoading.value = false
  }
}

async function saveConfig() {
  configSaving.value = true
  try {
    const result: any = await alertsApi.updateConfig({
      min_platform_count: configForm.value.min_platform_count,
      rank_jump_threshold: configForm.value.rank_jump_threshold,
      alert_cooldown_minutes: configForm.value.alert_cooldown_minutes,
      max_hits_per_cycle: configForm.value.max_hits_per_cycle
    })
    if (result?.success) {
      ElMessage.success(result.message || '配置已更新')
      configVisible.value = false
    } else {
      ElMessage.error(result?.error || '保存失败')
    }
  } catch (error: any) {
    ElMessage.error(error?.message || '保存失败')
  } finally {
    configSaving.value = false
  }
}

function initCharts() {
  if (alertTrendChartRef.value) alertTrendChart = echarts.init(alertTrendChartRef.value)
  if (levelPieChartRef.value) levelPieChart = echarts.init(levelPieChartRef.value)
  renderCharts()
  window.addEventListener('resize', handleResize)
}

async function renderCharts() {
  if (alertTrendChart) {
    let hours: string[] = []
    let data: number[] = []
    try {
      const result: any = await alertsApi.getTrend(24)
      if (result?.success && Array.isArray(result.data)) {
        hours = result.data.map((d: { hour: string }) => d.hour)
        data = result.data.map((d: { count: number }) => d.count)
      }
    } catch (e) {
      console.error('获取预警趋势失败:', e)
    }
    if (!hours.length) {
      hours = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, '0')}:00`)
      data = hours.map(() => 0)
    }

    alertTrendChart.setOption(
      {
        tooltip: { trigger: 'axis' },
        grid: { left: '3%', right: '4%', bottom: '3%', top: 16, containLabel: true },
        xAxis: {
          type: 'category',
          data: hours,
          axisLabel: { interval: 3, color: '#909399' }
        },
        yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { type: 'dashed' } } },
        series: [
          {
            data,
            type: 'line',
            smooth: true,
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: 'rgba(255, 77, 79, 0.5)' },
                { offset: 1, color: 'rgba(255, 77, 79, 0.04)' }
              ])
            },
            itemStyle: { color: '#ff4d4f' }
          }
        ]
      },
      true
    )
  }

  if (levelPieChart) {
    levelPieChart.setOption(
      {
        tooltip: { trigger: 'item', formatter: '{b}: {c} 条 ({d}%)' },
        legend: { bottom: 0, textStyle: { color: '#606266' } },
        series: [
          {
            type: 'pie',
            radius: ['42%', '68%'],
            avoidLabelOverlap: false,
            itemStyle: { borderRadius: 8, borderColor: '#fff', borderWidth: 2 },
            label: { show: false },
            data: [
              { value: stats.value.critical, name: '紧急', itemStyle: { color: '#ff4d4f' } },
              { value: stats.value.high, name: '高', itemStyle: { color: '#ff7a45' } },
              { value: stats.value.medium, name: '中', itemStyle: { color: '#ffa940' } },
              { value: stats.value.low, name: '低', itemStyle: { color: '#73d13d' } }
            ].filter((d) => d.value > 0)
          }
        ]
      },
      true
    )
  }
}

function handleResize() {
  alertTrendChart?.resize()
  levelPieChart?.resize()
}

function connectWebSocket() {
  if (destroyed) return

  const wsUrl = `${resolveWsBase()}/api/alerts/ws`
  let socket: WebSocket
  try {
    socket = new WebSocket(wsUrl)
  } catch {
    scheduleReconnect()
    return
  }
  ws = socket

  socket.onopen = () => {
    retryCount = 0
    connectionStatus.value = { connected: true, type: 'success', text: '实时连接中' }
    if (pingTimer) clearInterval(pingTimer)
    // 心跳：反代对空闲连接有超时，不心跳会被静默断开
    pingTimer = window.setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send('ping')
    }, 25000)
  }

  socket.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data.type === 'ping') {
        // 服务端心跳，说明连接仍然可用
        connectionStatus.value = { connected: true, type: 'success', text: '实时连接中' }
        return
      }
      if (data.type === 'hotspot_alert') {
        const newAlert = data.data as Alert
        alerts.value.unshift(newAlert)
        if (alerts.value.length > 200) alerts.value = alerts.value.slice(0, 200)

        if (newAlert.topic.alert_level === 'critical' || newAlert.topic.alert_level === 'high') {
          ElMessage.warning(`${newAlert.topic.topic_title} - 热点预警！`)
        }
        renderCharts()
        // 统计数字也跟着变，重新拉一次
        alertsApi.getStatistics(24).then((res: any) => {
          if (res?.success) statistics.value = res.data
        }).catch(() => {})
      }
    } catch (err) {
      console.error('解析预警消息失败:', err)
    }
  }

  socket.onclose = () => {
    connectionStatus.value = { connected: false, type: 'warning', text: '连接已断开' }
    if (pingTimer) {
      clearInterval(pingTimer)
      pingTimer = null
    }
    scheduleReconnect()
  }

  socket.onerror = () => {
    connectionStatus.value = { connected: false, type: 'danger', text: '连接错误' }
  }
}

function scheduleReconnect() {
  if (destroyed || reconnectTimer) return
  retryCount += 1
  const delay = Math.min(3000 * Math.pow(1.6, retryCount - 1), 30000)
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null
    connectWebSocket()
  }, delay)
}

onMounted(() => {
  refreshData()
  initCharts()
  connectWebSocket()
})

onUnmounted(() => {
  destroyed = true
  window.removeEventListener('resize', handleResize)
  if (reconnectTimer) clearTimeout(reconnectTimer)
  if (pingTimer) clearInterval(pingTimer)
  ws?.close()
  alertTrendChart?.dispose()
  levelPieChart?.dispose()
})
</script>

<style scoped>
.alert-dashboard {
  padding: 4px 0;
  animation: fadeIn 0.4s ease-out;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 24px;
  gap: 16px;
  flex-wrap: wrap;
}

.header-left h2 {
  margin: 0 0 8px 0;
  font-size: 24px;
  color: #303133;
}

.subtitle {
  color: #909399;
  font-size: 14px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.stats-row {
  margin-bottom: 8px;
}

.stat-content {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat-icon {
  font-size: 38px;
  width: 58px;
  height: 58px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.2);
  flex-shrink: 0;
}

.stat-value {
  font-size: 30px;
  font-weight: bold;
  color: #fff;
  line-height: 1.2;
}

.stat-label {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.85);
}

.stat-card.critical {
  background: linear-gradient(135deg, #ff4d4f 0%, #ff7875 100%);
  border: none;
}

.stat-card.high {
  background: linear-gradient(135deg, #ff7a45 0%, #ff9c6e 100%);
  border: none;
}

.stat-card.medium {
  background: linear-gradient(135deg, #ffa940 0%, #ffc53d 100%);
  border: none;
}

.stat-card.total {
  background: linear-gradient(135deg, #409eff 0%, #69c0ff 100%);
  border: none;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: #303133;
}

.header-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}

.alert-list {
  max-height: 640px;
  overflow-y: auto;
}

.alert-item {
  padding: 16px;
  border-radius: 8px;
  margin-bottom: 12px;
  background: #f5f7fa;
  border-left: 4px solid #dcdfe6;
  transition: box-shadow 0.3s;
}

.alert-item:hover {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}

.alert-item.level-critical {
  border-left-color: #ff4d4f;
  background: #fff1f0;
}

.alert-item.level-high {
  border-left-color: #ff7a45;
  background: #fff2e8;
}

.alert-item.level-medium {
  border-left-color: #ffa940;
  background: #fffbe6;
}

.alert-item.level-low {
  border-left-color: #73d13d;
  background: #f6ffed;
}

.alert-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.alert-level-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  color: #fff;
}

.alert-level-badge.critical { background: #ff4d4f; }
.alert-level-badge.high { background: #ff7a45; }
.alert-level-badge.medium { background: #ffa940; }
.alert-level-badge.low { background: #73d13d; }

.alert-time {
  font-size: 12px;
  color: #909399;
}

.alert-title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 12px;
  line-height: 1.5;
}

.alert-metrics {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.metric-tag {
  font-size: 12px;
}

.alert-platforms {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.platform-tag {
  font-size: 12px;
  padding: 4px 8px;
  background: rgba(64, 158, 255, 0.1);
  border-radius: 4px;
  color: #409eff;
}

.platform-tag .rank-up {
  color: #f56c6c;
  margin-left: 4px;
}

.platform-tag .rank-down {
  color: #67c23a;
  margin-left: 4px;
}

.alert-reason,
.alert-action {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  margin-top: 8px;
  padding: 8px 12px;
  border-radius: 4px;
  line-height: 1.6;
}

.alert-reason .el-icon,
.alert-action .el-icon {
  margin-top: 2px;
  flex-shrink: 0;
}

.alert-reason {
  background: rgba(255, 77, 79, 0.1);
  color: #cf1322;
}

.alert-action {
  background: rgba(64, 158, 255, 0.1);
  color: #096dd9;
}

.empty-hint {
  font-size: 12px;
  color: #c0c4cc;
  margin: 6px 0 0;
}

.chart-card {
  margin-bottom: 20px;
}

.chart-sm {
  height: 300px;
}

.chart-xs {
  height: 250px;
}

.config-body {
  padding: 0 4px;
}

.form-hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.6;
  margin-top: 4px;
}

.notify-status {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(16px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
