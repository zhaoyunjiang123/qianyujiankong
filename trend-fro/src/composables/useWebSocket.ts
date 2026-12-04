import { ref, onUnmounted } from 'vue'
import { useWebSocketStore } from '@/stores/websocket'
import { useDataStore } from '@/stores/data'
import { resolveWsBase } from '@/api'

/**
 * 主数据实时通道
 *
 * 三层降级策略（部署在 Cloudflare Pages 之类不支持 WS 转发的地方时尤其重要）：
 *   1. WebSocket 正常 → 用推送
 *   2. WS 握手失败/被 503 拒绝 → 停止重连，改为定时轮询 HTTP 接口
 *   3. 轮询也失败 → 页面仍显示已加载的数据，不白屏
 *
 * 另外每 25 秒发一次 ping：Nginx / Cloudflare 对空闲连接有超时，
 * 不心跳会被静默掐断。
 */
export function useWebSocket() {
  const ws = ref<WebSocket | null>(null)
  const reconnectTimer = ref<number | null>(null)
  const pingTimer = ref<number | null>(null)
  const pollTimer = ref<number | null>(null)
  const retryCount = ref(0)
  // WS 被服务端明确拒绝（503 WS_UNSUPPORTED）或多次失败后，切轮询
  const fallbackMode = ref(false)

  const PING_INTERVAL = 25000
  const POLL_INTERVAL = 60000
  const MAX_WS_RETRY = 3

  function clearWsTimers() {
    if (reconnectTimer.value) {
      clearTimeout(reconnectTimer.value)
      reconnectTimer.value = null
    }
    if (pingTimer.value) {
      clearInterval(pingTimer.value)
      pingTimer.value = null
    }
  }

  function stopPolling() {
    if (pollTimer.value) {
      clearInterval(pollTimer.value)
      pollTimer.value = null
    }
  }

  /** 降级为 HTTP 轮询（WS 不可用时的兜底，保证数据仍然会更新） */
  function startPolling() {
    const store = useWebSocketStore()
    const dataStore = useDataStore()

    if (pollTimer.value) return
    fallbackMode.value = true

    const tick = async () => {
      try {
        await dataStore.fetchLatestHotlist()
        store.setConnected(true)
        store.setLastUpdate(new Date().toISOString())
      } catch {
        store.setConnected(false)
      }
    }

    tick()
    pollTimer.value = window.setInterval(tick, POLL_INTERVAL)
    console.info('[ws] WebSocket 不可用，已切换为 60s 轮询')
  }

  function startPing() {
    if (pingTimer.value) clearInterval(pingTimer.value)
    pingTimer.value = window.setInterval(() => {
      if (ws.value?.readyState === WebSocket.OPEN) {
        ws.value.send('ping')
      }
    }, PING_INTERVAL)
  }

  function connect() {
    const store = useWebSocketStore()

    if (fallbackMode.value) {
      startPolling()
      return
    }
    if (ws.value?.readyState === WebSocket.OPEN || ws.value?.readyState === WebSocket.CONNECTING) {
      return
    }

    const wsUrl = `${resolveWsBase()}/ws/updates`

    let socket: WebSocket
    try {
      socket = new WebSocket(wsUrl)
    } catch (e) {
      console.warn('[ws] 创建失败，转轮询:', e)
      startPolling()
      return
    }
    ws.value = socket

    socket.onopen = () => {
      retryCount.value = 0
      stopPolling()
      store.setConnected(true)
      startPing()
      socket.send('get_latest')
    }

    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data)

        if (message.type === 'ping' || message.type === 'pong') {
          store.setConnected(true)
          return
        }

        if (message.type === 'data_update') {
          store.setLastUpdate(message.timestamp || message.data?.timestamp || '')
          // 广播只带平台摘要，需要重新拉一次完整数据
          useDataStore().fetchLatestHotlist()
          window.dispatchEvent(new CustomEvent('data-update', { detail: message.data }))
          return
        }

        if (message.type === 'latest_data') {
          const payload = message.data || {}
          store.setLastUpdate(payload.timestamp || '')
          if (Array.isArray(payload.hotlist)) {
            useDataStore().updateHotlist(payload.hotlist)
          }
          window.dispatchEvent(new CustomEvent('latest-data', { detail: payload }))
          return
        }

        if (message.type === 'error') {
          console.warn('[ws] 服务端错误:', message.message)
        }
      } catch (err) {
        console.error('Failed to parse WebSocket message:', err)
      }
    }

    socket.onerror = () => {
      store.setConnected(false)
    }

    socket.onclose = () => {
      store.setConnected(false)
      clearWsTimers()

      // 1006 异常断开、或被反代拒绝，累计几次后转轮询
      retryCount.value += 1
      if (retryCount.value >= MAX_WS_RETRY) {
        startPolling()
        return
      }

      const store2 = useWebSocketStore()
      if (!store2.wantConnected) return

      const delay = Math.min(3000 * Math.pow(1.8, retryCount.value - 1), 20000)
      reconnectTimer.value = window.setTimeout(() => {
        reconnectTimer.value = null
        connect()
      }, delay)
    }
  }

  function disconnect() {
    const store = useWebSocketStore()
    store.setConnected(false)
    clearWsTimers()
    stopPolling()

    if (ws.value) {
      ws.value.onclose = null
      ws.value.close()
      ws.value = null
    }
  }

  function sendMessage(message: string) {
    if (ws.value?.readyState === WebSocket.OPEN) {
      ws.value.send(message)
    }
  }

  onUnmounted(() => {
    disconnect()
  })

  return {
    connect,
    disconnect,
    sendMessage,
    fallbackMode
  }
}
