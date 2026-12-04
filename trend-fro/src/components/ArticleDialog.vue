<template>
  <el-dialog
    v-model="visible"
    :title="displayTitle"
    width="820px"
    top="6vh"
    destroy-on-close
    class="article-dialog"
    @closed="handleClosed"
  >
    <div v-loading="loading" element-loading-text="正在抓取正文…" class="article-body">
      <!-- 抓取失败：给出原因和替代入口 -->
      <el-result
        v-if="!loading && !article?.fetched"
        icon="warning"
        :title="article?.fallback_reason || '无法获取正文'"
        sub-title="原站限制了直接访问，可通过下方入口查看原文或重试抓取。"
      >
        <template #extra>
          <div class="fallback-actions">
            <el-button :loading="loading" @click="retry">
              <el-icon class="el-icon--left"><Refresh /></el-icon>重新抓取
            </el-button>
            <el-button
              v-if="article?.fallback_url"
              type="primary"
              @click="openExternal(article.fallback_url)"
            >
              <el-icon class="el-icon--left"><Search /></el-icon>
              搜索查看相关内容
            </el-button>
            <el-button
              v-if="article?.source_url"
              @click="openExternal(article.source_url)"
            >
              <el-icon class="el-icon--left"><TopRight /></el-icon>
              打开原站链接
            </el-button>
          </div>
        </template>
      </el-result>

      <!-- 抓取成功 -->
      <template v-else-if="article?.fetched">
        <div class="article-meta">
          <el-tag v-if="article.via_browser" size="small" type="warning" effect="plain">
            <el-icon class="el-icon--left"><Monitor /></el-icon>
            经浏览器登录态获取
          </el-tag>
          <el-tag v-if="article.mirror_of" size="small" type="info" effect="plain">
            来自转载版本
          </el-tag>
          <el-tag v-if="cached" size="small" type="info" effect="plain">缓存</el-tag>
          <span class="meta-source">
            <el-icon><Link /></el-icon>
            {{ sourceLabel }}
          </span>
          <span class="meta-length">{{ article.length }} 字</span>
        </div>

        <div v-if="article.summary" class="article-summary">
          <el-icon class="summary-icon"><ChatLineSquare /></el-icon>
          <span>{{ article.summary }}</span>
        </div>

        <el-divider />
        <div class="article-content">{{ article.content }}</div>
      </template>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <span class="footer-hint">
          <el-icon><InfoFilled /></el-icon>
          正文由系统抓取，仅供参考
        </span>
        <div class="footer-actions">
          <el-button
            v-if="article?.fetched && article?.content"
            @click="copyContent"
          >
            <el-icon class="el-icon--left"><CopyDocument /></el-icon>复制正文
          </el-button>
          <el-button
            v-if="article?.source_url"
            @click="openExternal(article.source_url)"
          >
            <el-icon class="el-icon--left"><TopRight /></el-icon>打开原站
          </el-button>
          <el-button type="primary" @click="visible = false">关闭</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { articleApi } from '@/api'

interface ArticleData {
  fetched: boolean
  title: string
  content: string
  summary: string
  source_url: string
  fallback_url: string
  fallback_reason: string
  blocked: boolean
  via_browser: boolean
  mirror_of: string
  length: number
}

const visible = ref(false)
const loading = ref(false)
const cached = ref(false)
const article = ref<ArticleData | null>(null)
const rowTitle = ref('')
const rowSource = ref('')
const lastUrl = ref('')

const displayTitle = computed(() => {
  if (loading.value) return '加载中…'
  return article.value?.title || rowTitle.value || '热点详情'
})

const sourceLabel = computed(() => {
  const host = (() => {
    try {
      return new URL(article.value?.source_url || '').hostname.replace(/^www\./, '')
    } catch {
      return ''
    }
  })()
  return rowSource.value ? `${rowSource.value}${host ? ' · ' + host : ''}` : host
})

function emptyArticle(url: string, reason: string): ArticleData {
  return {
    fetched: false,
    title: rowTitle.value,
    content: '',
    summary: '',
    source_url: url,
    fallback_url: '',
    fallback_reason: reason,
    blocked: false,
    via_browser: false,
    mirror_of: '',
    length: 0
  }
}

async function load(url: string, title: string) {
  loading.value = true
  article.value = null
  cached.value = false

  try {
    const result: any = await articleApi.getArticle(url, title)
    if (result?.success && result.data) {
      article.value = result.data
      cached.value = Boolean(result.cached)
    } else {
      article.value = emptyArticle(url, result?.error || '获取失败')
    }
  } catch (e: any) {
    const isTimeout = e?.code === 'ECONNABORTED' || String(e?.message || '').includes('timeout')
    article.value = emptyArticle(
      url,
      isTimeout ? '抓取超时（原站响应过慢），可点“重新抓取”或打开原站' : e?.message || '获取失败，请稍后重试'
    )
  } finally {
    loading.value = false
  }
}

/** 打开详情 */
async function open(url: string, title: string, source: string) {
  if (!url) {
    ElMessage.warning('该条目没有可用的原文链接')
    return
  }
  visible.value = true
  rowTitle.value = title || ''
  rowSource.value = source || ''
  lastUrl.value = url
  await load(url, title || '')
}

function retry() {
  if (!lastUrl.value) return
  load(lastUrl.value, rowTitle.value)
}

async function copyContent() {
  const text = article.value?.content || ''
  if (!text) return
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      // 老内核 / 非安全上下文的降级方案
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      document.body.removeChild(ta)
    }
    ElMessage.success('正文已复制')
  } catch {
    ElMessage.error('复制失败，可手动选中正文复制')
  }
}

function openExternal(url: string) {
  if (url) {
    window.open(url, '_blank', 'noopener')
  }
}

function handleClosed() {
  article.value = null
  rowTitle.value = ''
  rowSource.value = ''
  cached.value = false
}

defineExpose({ open })
</script>

<style scoped>
.article-body {
  min-height: 240px;
  max-height: 66vh;
  overflow-y: auto;
  padding-right: 8px;
}

.article-meta {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 12px;
  font-size: 12px;
  color: #909399;
}

.meta-source {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.article-summary {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px 14px;
  background: #f4f4f5;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.7;
  color: #606266;
}

.summary-icon {
  margin-top: 3px;
  flex-shrink: 0;
  color: #909399;
}

.article-content {
  font-size: 15px;
  line-height: 1.9;
  color: #303133;
  white-space: pre-wrap;
  word-break: break-word;
}

.fallback-actions {
  display: flex;
  gap: 10px;
  justify-content: center;
  flex-wrap: wrap;
}

.dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.footer-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: #909399;
}

.footer-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
