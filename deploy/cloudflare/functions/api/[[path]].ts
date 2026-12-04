/**
 * /api/* 路由 —— 代理到本地后端
 * 覆盖：/api/hotlist/*、/api/trends/*、/api/alerts/*、/api/article
 * 其中 /api/alerts/ws 是预警 WebSocket
 */
import { proxyRequest } from '../_shared/proxy'

export const onRequest: PagesFunction = async (context) => {
  return proxyRequest(context.request, context.env as any)
}
