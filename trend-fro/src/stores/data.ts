import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { hotlistApi, trendsApi, systemApi } from '@/api'
import type { HotlistItem, PlatformInfo, DailyTrendPoint } from '@/api'

export interface DataMeta {
  date: string
  requestedDate: string
  isFallback: boolean
  timestamp: string
  failedIds: string[]
}

export const useDataStore = defineStore('data', () => {
  const hotlist = ref<HotlistItem[]>([])
  const platforms = ref<PlatformInfo[]>([])
  const platformCounts = ref<Record<string, number>>({})
  const trends = ref<DailyTrendPoint[]>([])
  const meta = ref<DataMeta>({
    date: '',
    requestedDate: '',
    isFallback: false,
    timestamp: '',
    failedIds: []
  })
  const loading = ref(false)
  const error = ref<string | null>(null)

  /** 平台 ID -> 显示名（含接口下发的权威映射） */
  const platformNameMap = computed<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const p of platforms.value) map[p.id] = p.name
    return map
  })

  function platformName(id: string): string {
    return platformNameMap.value[id] || id
  }

  async function fetchLatestHotlist(date?: string) {
    loading.value = true
    error.value = null
    try {
      const response = await hotlistApi.getLatest(date)
      hotlist.value = response.hotlist || []
      platformCounts.value = response.platform_counts || {}
      meta.value = {
        date: response.date || '',
        requestedDate: response.requested_date || response.date || '',
        isFallback: Boolean(response.is_fallback),
        timestamp: response.timestamp || '',
        failedIds: response.failed_ids || []
      }
      // 接口下发的平台名是权威来源，补进列表里（不覆盖已有的完整配置列表）
      const known = new Set(platforms.value.map((p) => p.id))
      const extra: PlatformInfo[] = []
      for (const [id, name] of Object.entries(response.platforms || {})) {
        if (!known.has(id)) extra.push({ id, name })
      }
      if (extra.length) platforms.value = [...platforms.value, ...extra]
    } catch (err: any) {
      error.value = err?.message || '获取数据失败'
      console.error('Fetch hotlist error:', err)
    } finally {
      loading.value = false
    }
  }

  async function fetchPlatforms() {
    try {
      const response = await hotlistApi.getPlatforms()
      platforms.value = response.platforms || []
    } catch (err: any) {
      console.error('Fetch platforms error:', err)
    }
  }

  async function fetchDailyTrends(days: number = 7, platformId?: string) {
    loading.value = true
    error.value = null
    try {
      const response = await trendsApi.getDaily(days, platformId)
      trends.value = response.trends || []
    } catch (err: any) {
      error.value = err?.message || '获取趋势数据失败'
      console.error('Fetch trends error:', err)
    } finally {
      loading.value = false
    }
  }

  /** 触发一次后端抓取（长任务，立即返回，通过 WebSocket 感知完成） */
  async function triggerRefresh() {
    const result = (await systemApi.refresh()) as any
    return result
  }

  function updateHotlist(newItems: HotlistItem[]) {
    hotlist.value = newItems
  }

  return {
    hotlist,
    platforms,
    platformCounts,
    platformNameMap,
    platformName,
    trends,
    meta,
    loading,
    error,
    fetchLatestHotlist,
    fetchPlatforms,
    fetchDailyTrends,
    triggerRefresh,
    updateHotlist
  }
})
