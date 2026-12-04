import { defineStore } from 'pinia'
import { ref } from 'vue'
import { useWebSocket } from '@/composables/useWebSocket'

export const useWebSocketStore = defineStore('websocket', () => {
  const isConnected = ref(false)
  const lastUpdate = ref<string | null>(null)
  // 标记“用户希望保持连接”：断线重连时据此判断是否继续重试
  const wantConnected = ref(false)
  const { connect, disconnect, sendMessage } = useWebSocket()

  function connectWebSocket() {
    wantConnected.value = true
    connect()
  }

  function disconnectWebSocket() {
    wantConnected.value = false
    disconnect()
  }

  function setConnected(status: boolean) {
    isConnected.value = status
  }

  function setLastUpdate(timestamp: string) {
    if (timestamp) lastUpdate.value = timestamp
  }

  return {
    isConnected,
    lastUpdate,
    wantConnected,
    connectWebSocket,
    disconnectWebSocket,
    setConnected,
    setLastUpdate,
    sendMessage
  }
})
