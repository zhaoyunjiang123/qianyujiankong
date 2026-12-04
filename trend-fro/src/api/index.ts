import axios from 'axios'

/**
 * API 基址解析。
 *
 * - 正常 dev / 部署环境：走同源相对路径 /api，由 vite 代理或后端托管
 * - 单文件版（file:// 直接打开）：没有同源服务器，改用绝对地址直连后端
 *
 * 后端地址可用 window.__API_BASE__ 覆盖（单文件版可在打开前注入）。
 */
function resolveApiBase(): string {
  const injected = (window as any).__API_BASE__
  if (injected) return injected.replace(/\/$/, '')

  if (window.location.protocol === 'file:') {
    return 'http://localhost:8000/api'
  }
  return '/api'
}

/** WebSocket 基址，与 API 基址保持同源 */
export function resolveWsBase(): string {
  const injected = (window as any).__WS_BASE__
  if (injected) return injected.replace(/\/$/, '')

  if (window.location.protocol === 'file:') {
    return 'ws://localhost:8000'
  }
  return window.location.origin
}

const instance = axios.create({
  baseURL: resolveApiBase(),
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json'
  }
})

instance.interceptors.response.use(
  (response) => response.data,
  (error) => {
    // 后端用 detail 返回业务错误，前端统一取出来，避免只显示 "Request failed with status code 404"
    const detail = error?.response?.data?.detail || error?.response?.data?.error
    if (detail) {
      error.message = String(detail)
    }
    console.error('API Error:', error?.message || error)
    return Promise.reject(error)
  }
)

/**
 * 拦截器已把响应解包成业务数据（response.data），
 * 这里补上对应类型，避免调用点拿到 AxiosResponse 而读不到业务字段。
 */
type ApiResponse<T = any> = Omit<
  ReturnType<typeof instance.get>,
  'then' | 'catch' | 'finally'
> & Promise<T>

const api = instance as unknown as {
  get: <T = any>(url: string, config?: any) => ApiResponse<T>
  post: <T = any>(url: string, data?: any, config?: any) => ApiResponse<T>
  put: <T = any>(url: string, data?: any, config?: any) => ApiResponse<T>
  delete: <T = any>(url: string, config?: any) => ApiResponse<T>
}

export interface HotlistItem {
  title: string
  source_id: string
  source_name?: string
  rank: number
  url: string
  mobile_url?: string
  crawl_time?: string
  ranks?: number[]
  first_time?: string
  last_time?: string
  count?: number
}

export interface LatestHotlistResponse {
  date: string
  requested_date: string
  is_fallback: boolean
  timestamp: string
  count: number
  hotlist: HotlistItem[]
  platforms: Record<string, string>
  platform_counts: Record<string, number>
  failed_ids: string[]
}

export interface PlatformInfo {
  id: string
  name: string
}

export interface DailyTrendPoint {
  date: string
  count: number
  platforms: string[]
  platform_counts: Record<string, number>
  is_fallback: boolean
}

export interface PlatformComparison {
  platform_id: string
  platform_name: string
  count: number
  top_rank: number
  top_title: string
  top_url: string
  failed: boolean
}

export const hotlistApi = {
  getLatest: (date?: string) =>
    api.get<LatestHotlistResponse>('/hotlist/latest', { params: { date } }),
  getPlatforms: () => api.get<{ platforms: PlatformInfo[]; total: number }>('/hotlist/platforms'),
  getPlatformHotlist: (platformId: string, date?: string) =>
    api.get(`/hotlist/platform/${platformId}`, { params: { date } }),
  search: (keyword: string, date?: string, platformId?: string) =>
    api.get('/hotlist/search', { params: { keyword, date, platform_id: platformId } })
}

export const trendsApi = {
  getDaily: (days: number = 7, platformId?: string) =>
    api.get<{ days: number; total_count: number; trends: DailyTrendPoint[] }>('/trends/daily', {
      params: { days, platform_id: platformId }
    }),
  getTop: (limit: number = 10, date?: string) =>
    api.get('/trends/top', { params: { limit, date } }),
  getComparison: (date?: string) =>
    api.get<{ date: string; timestamp: string; total: number; comparison: PlatformComparison[] }>(
      '/trends/comparison',
      { params: { date } }
    )
}

export const aiApi = {
  analyzeDaily: (date?: string) =>
    api.get('/ai/daily', { params: { date }, timeout: 180000 }) // AI 分析可能较慢
}

export const alertsApi = {
  // 监控话题列表（按热度排序）
  getTopics: (minLevel: string = 'low', limit: number = 50) =>
    api.get('/alerts/topics', { params: { min_level: minLevel, limit } }),
  // 预警历史
  getHistory: (hours: number = 24, minLevel: string = 'medium') =>
    api.get('/alerts/history', { params: { hours, min_level: minLevel } }),
  // 统计概览（级别分布等）
  getStatistics: (hours: number = 24) =>
    api.get('/alerts/statistics', { params: { hours } }),
  // 每小时预警数量趋势
  getTrend: (hours: number = 24) =>
    api.get('/alerts/trend', { params: { hours } }),
  // 手动触发一次分析
  analyze: (hotlistData: Record<string, any[]>) =>
    api.post('/alerts/analyze', hotlistData),
  // 读取 / 更新预警配置
  getConfig: () => api.get('/alerts/config'),
  updateConfig: (config: Record<string, any>) =>
    api.post('/alerts/config', config),
  // 发送测试预警到已配置的通知渠道（验证 webhook）
  testNotification: () => api.post('/alerts/test-notification', {}, { timeout: 60000 })
}

export const articleApi = {
  // 抓取文章正文（供详情弹窗使用）
  getArticle: (url: string, title: string = '') =>
    api.get('/article', { params: { url, title }, timeout: 60000 })
}

export const systemApi = {
  getStatus: () => api.get('/system/status'),
  refresh: () => api.post('/system/refresh')
}

export default api
