<template>
  <div class="ai-page">
    <div class="page-header">
      <div class="header-left">
        <h2>AI 洞察</h2>
        <span class="subtitle">
          基于大模型的深度热点分析与趋势预测
          <template v-if="dataStore.meta.date">· 分析数据日期 {{ dataStore.meta.date }}</template>
        </span>
      </div>
      <div class="header-right">
        <el-button type="primary" @click="analyze" :loading="loading" :disabled="loading">
          <el-icon class="el-icon--left"><Cpu /></el-icon>
          {{ loading ? 'AI 正在分析中...' : '开始分析' }}
        </el-button>
      </div>
    </div>

    <div v-if="loading" class="loading-container">
      <div class="ai-loader">
        <div class="circle"></div>
        <div class="circle"></div>
        <div class="circle"></div>
      </div>
      <p class="loading-text">正在分析全网热点数据，请稍候（通常 10-40 秒）...</p>
    </div>

    <div v-else-if="!result && !error" class="empty-state">
      <el-empty description="点击上方按钮开始 AI 分析" :image-size="200">
        <template #image>
          <div class="ai-illustration">
            <el-icon :size="100" color="#dcdfe6"><Cpu /></el-icon>
          </div>
        </template>
      </el-empty>
    </div>

    <div v-else-if="error" class="error-state">
      <el-result icon="error" title="分析失败" :sub-title="error">
        <template #extra>
          <el-button type="primary" @click="analyze">重试</el-button>
          <el-button v-if="needConfig" @click="showConfigHint">如何配置</el-button>
        </template>
      </el-result>
    </div>

    <div v-else class="analysis-content">
      <div class="analysis-meta">
        <div class="meta-item">
          <el-icon class="meta-icon"><Timer /></el-icon>
          <span class="meta-label">分析时间：</span>
          <span class="meta-value">{{ formatTime(result.analyzed_at) }}</span>
        </div>
        <div class="meta-item" v-if="result.analyzed_items">
          <el-icon class="meta-icon"><Document /></el-icon>
          <span class="meta-label">输入条目：</span>
          <span class="meta-value">{{ result.analyzed_items }} 条</span>
        </div>
        <div class="meta-item success">
          <el-icon class="meta-icon"><CircleCheckFilled /></el-icon>
          <span class="meta-value">分析完成</span>
        </div>
      </div>

      <div class="cards-grid">
        <div class="main-insights">
          <el-card class="analysis-card summary-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <div class="header-icon-wrapper">
                  <el-icon><TrendCharts /></el-icon>
                </div>
                <span>趋势概述</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.summary)"></div>
          </el-card>

          <el-card class="analysis-card conclusion-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <div class="header-icon-wrapper">
                  <el-icon><Lightbulb /></el-icon>
                </div>
                <span>总结与建议</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.conclusion)"></div>
          </el-card>
        </div>

        <div class="detail-grid">
          <el-card class="analysis-card detail-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <el-icon><Histogram /></el-icon>
                <span>热度走势</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.keyword_analysis)"></div>
          </el-card>

          <el-card class="analysis-card detail-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <el-icon><ChatDotRound /></el-icon>
                <span>情感倾向</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.sentiment)"></div>
          </el-card>

          <el-card class="analysis-card detail-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <el-icon><Connection /></el-icon>
                <span>跨平台关联</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.cross_platform)"></div>
          </el-card>

          <el-card class="analysis-card detail-card" shadow="hover">
            <template #header>
              <div class="card-header">
                <el-icon><Warning /></el-icon>
                <span>潜在影响</span>
              </div>
            </template>
            <div class="card-body markdown-body" v-html="render(result.impact)"></div>
          </el-card>
        </div>

        <el-card class="analysis-card signals-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <div class="header-icon-wrapper">
                <el-icon><Aim /></el-icon>
              </div>
              <span>值得关注的信号</span>
            </div>
          </template>
          <div class="card-body markdown-body" v-html="render(result.signals)"></div>
        </el-card>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { aiApi } from '@/api'
import { useDataStore } from '@/stores/data'
import { marked } from 'marked'

const dataStore = useDataStore()

const loading = ref(false)
const result = ref<any>(null)
const error = ref<string | null>(null)
const needConfig = ref(false)

/**
 * 安全渲染 Markdown
 *
 * 模型输出属于不可信内容，直接把 HTML 塞进 v-html 会引入 XSS。
 * 这里先 escape 原始输出，再交给 marked 处理——等价于禁用 HTML 标签，
 * 只保留 Markdown 语法（标题/列表/加粗/代码）。
 */
function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function render(text: string | undefined): string {
  if (!text) return '<p class="placeholder">暂无内容</p>'
  try {
    return marked.parse(escapeHtml(String(text))) as string
  } catch {
    return `<p>${escapeHtml(String(text))}</p>`
  }
}

function formatTime(isoString: string) {
  if (!isoString) return ''
  const date = new Date(isoString)
  if (isNaN(date.getTime())) return isoString
  return date.toLocaleString('zh-CN')
}

async function analyze() {
  loading.value = true
  error.value = null
  needConfig.value = false
  result.value = null

  try {
    const response: any = await aiApi.analyzeDaily()

    if (response?.success === false) {
      error.value = response.error || 'AI 分析失败'
      needConfig.value = ['AI_DISABLED', 'AI_NO_KEY'].includes(response.code)
      return
    }

    result.value = response
    ElMessage.success('分析完成')
  } catch (err: any) {
    error.value = err?.message || '分析失败，请稍后重试'
    needConfig.value = true
  } finally {
    loading.value = false
  }
}

function showConfigHint() {
  ElMessageBox.alert(
    '请在 config/config.yaml 的 ai_analysis 段启用 AI 分析并填写 api_key，' +
      '或设置环境变量 AI_API_KEY / AI_PROVIDER / AI_MODEL / AI_BASE_URL。修改后需重启后端。',
    '如何启用 AI 分析',
    { confirmButtonText: '知道了' }
  )
}

onMounted(async () => {
  if (!dataStore.meta.date) {
    await dataStore.fetchLatestHotlist()
  }
})
</script>

<style scoped>
.ai-page {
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

/* Loading 动画 */
.loading-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 400px;
}

.ai-loader {
  display: flex;
  gap: 10px;
  margin-bottom: 20px;
}

.circle {
  width: 15px;
  height: 15px;
  background: #409eff;
  border-radius: 50%;
  animation: bounce 1.4s infinite ease-in-out both;
}

.circle:nth-child(1) { animation-delay: -0.32s; }
.circle:nth-child(2) { animation-delay: -0.16s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0); }
  40% { transform: scale(1); }
}

.loading-text {
  color: #909399;
  font-size: 16px;
}

/* 分析结果布局 */
.analysis-meta {
  margin-bottom: 24px;
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.meta-item {
  display: flex;
  align-items: center;
  gap: 8px;
  background: #fff;
  padding: 8px 16px;
  border-radius: 20px;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  font-size: 14px;
  color: #606266;
}

.meta-item.success {
  background: #f0f9eb;
  color: #67c23a;
}

.meta-icon {
  font-size: 16px;
}

.meta-label {
  font-weight: 500;
}

.meta-value {
  font-family: 'Inter', monospace;
  font-weight: 500;
}

.cards-grid {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.main-insights {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 24px;
}

.analysis-card {
  border: none;
  border-radius: 12px;
  overflow: hidden;
  height: 100%;
  transition: all 0.3s;
}

.analysis-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.08);
}

.card-header {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.header-icon-wrapper {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  font-size: 18px;
}

.summary-card .header-icon-wrapper {
  background: rgba(24, 144, 255, 0.1);
  color: #1890ff;
}

.conclusion-card .header-icon-wrapper {
  background: rgba(82, 196, 26, 0.1);
  color: #52c41a;
}

.signals-card .header-icon-wrapper {
  background: rgba(250, 140, 22, 0.1);
  color: #fa8c16;
}

.detail-card .card-header .el-icon {
  color: #606266;
  font-size: 18px;
}

.card-body {
  font-size: 14px;
  line-height: 1.7;
  color: #606266;
}

.summary-card :deep(.el-card__header) {
  background: linear-gradient(135deg, #f0faff 0%, #ffffff 100%);
  border-bottom: 1px solid #e6f7ff;
}

.conclusion-card :deep(.el-card__header) {
  background: linear-gradient(135deg, #f6ffed 0%, #ffffff 100%);
  border-bottom: 1px solid #f6ffed;
}

.signals-card :deep(.el-card__header) {
  background: linear-gradient(135deg, #fff7e6 0%, #ffffff 100%);
  border-bottom: 1px solid #fff7e6;
}

.detail-card :deep(.el-card__header) {
  background: #fff;
  border-bottom: 1px solid #f0f2f5;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 24px;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
  margin-top: 0;
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 12px;
  color: #303133;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 20px;
  margin-bottom: 0;
}

.markdown-body :deep(li) {
  margin-bottom: 6px;
}

.markdown-body :deep(p) {
  margin-bottom: 10px;
}

.markdown-body :deep(p:last-child) {
  margin-bottom: 0;
}

.markdown-body :deep(strong) {
  color: #303133;
  font-weight: 600;
}

.markdown-body :deep(code) {
  background: #f5f7fa;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 13px;
}

.markdown-body :deep(.placeholder) {
  color: #c0c4cc;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}

@media (max-width: 768px) {
  .detail-grid, .main-insights {
    grid-template-columns: 1fr;
  }

  .analysis-meta {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .meta-item {
    width: 100%;
  }
}
</style>
