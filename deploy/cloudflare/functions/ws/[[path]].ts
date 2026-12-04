/**
 * /ws/* 路由
 *
 * Cloudflare Pages Functions 无法转发 WebSocket 升级（101），
 * 所以这里不做代理，直接返回明确的 503 + WS_UNSUPPORTED。
 *
 * 前端的处理策略：
 *   - 收到 503 / 连接立即失败时，不再无限重连，改为轮询 /api/hotlist/latest
 *   - 页面功能完全不受影响（所有数据接口都是普通 HTTP）
 *
 * 如果需要真正的实时推送，把前端 WS 地址改成直连源站（见 README 的说明），
 * 或用 Cloudflare Workers + Durable Objects 另建一个 WS 网关。
 */
import { wsUnsupported } from '../_shared/proxy'

export const onRequest: PagesFunction = async () => {
  return wsUnsupported()
}
