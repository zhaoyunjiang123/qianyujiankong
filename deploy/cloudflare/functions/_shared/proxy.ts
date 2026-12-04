/**
 * 共享的反向代理逻辑
 *
 * 放在下划线开头的目录里，避免被 Pages 当成路由：
 *   functions/_shared/proxy.ts
 *
 * 被 api/[[path]].ts 与 ws/[[path]].ts 共用。
 *
 * ⚠️ WebSocket 限制（重要）
 * Cloudflare Pages Functions 不支持把后端返回的 101 Switching Protocols
 * 透传给浏览器 —— Function 的 Response 无法携带 upgrade 后的 socket。
 * 因此 Pages 上的 /ws/* 只能：
 *   1. 返回明确的 503 + 说明（让前端停止重连、降级为轮询）
 *   2. 或者由前端直接连源站 WebSocket（见 ws/[[path]].ts 注释）
 *
 * 页面功能不依赖 WebSocket 也能用：所有数据接口都是普通 HTTP，
 * 前端在 WS 不可用时会自动退化为轮询。
 */

interface ProxyEnv {
  API_ORIGIN?: string
}

/** 允许透传的请求头（避免把 cf-* 等边缘头带给源站） */
const DROP_REQUEST_HEADERS = [
  'host',
  'cf-connecting-ip',
  'cf-ipcountry',
  'cf-ray',
  'cf-visitor',
  'cf-worker',
  'x-forwarded-proto',
  'x-forwarded-host',
  'x-real-ip',
]

export async function proxyRequest(request: Request, env: ProxyEnv): Promise<Response> {
  const origin = (env.API_ORIGIN || '').replace(/\/$/, '')

  if (!origin) {
    return json(
      {
        success: false,
        error: 'API_ORIGIN 未配置。请在 Pages 项目设置里添加环境变量 API_ORIGIN（公网 HTTPS 地址）。',
      },
      500
    )
  }

  // 提前拦住最常见的配置错误，给出可读提示而不是 502
  if (/^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0)/i.test(origin)) {
    return json(
      {
        success: false,
        error:
          'API_ORIGIN 指向了 localhost，但 Pages Functions 运行在 Cloudflare 边缘，无法访问你本机的服务。' +
          '请改用 cloudflared tunnel 暴露的公网域名（https://api-internal.你的域名）或公网服务器地址。',
      },
      502
    )
  }

  const incoming = new URL(request.url)
  const target = `${origin}${incoming.pathname}${incoming.search}`

  const headers = new Headers(request.headers)
  for (const name of DROP_REQUEST_HEADERS) {
    headers.delete(name)
  }
  headers.set('X-Forwarded-Proto', 'https')
  headers.set('X-Forwarded-Host', incoming.host)

  // WebSocket 升级请求在 Pages 上无法完成，直接给出可读错误
  if ((request.headers.get('Upgrade') || '').toLowerCase() === 'websocket') {
    return wsUnsupported()
  }

  try {
    const response = await fetch(target, {
      method: request.method,
      headers,
      body:
        request.method === 'GET' || request.method === 'HEAD'
          ? undefined
          : await request.arrayBuffer(),
      redirect: 'manual',
    })

    const outHeaders = new Headers(response.headers)
    // 让 Cloudflare 重新压缩；保留源站的 content-encoding 会导致响应损坏
    outHeaders.delete('content-encoding')
    outHeaders.delete('content-length')
    // 避免浏览器与边缘缓存住接口响应
    outHeaders.set('Cache-Control', 'no-store')

    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: outHeaders,
    })
  } catch (err) {
    return json(
      {
        success: false,
        error: `回源失败：${err instanceof Error ? err.message : String(err)}`,
        hint: '请确认 cloudflared tunnel 正在运行，且 API_ORIGIN 与 Tunnel 的 Public Hostname 一致。',
      },
      502
    )
  }
}

/** WebSocket 不支持时的统一响应 */
export function wsUnsupported(): Response {
  return json(
    {
      success: false,
      code: 'WS_UNSUPPORTED',
      error:
        'Cloudflare Pages Functions 无法转发 WebSocket。前端会自动降级为定时轮询，' +
        '功能不受影响；若需要实时推送，请让浏览器直连源站的 WebSocket 地址。',
    },
    503
  )
}

function json(payload: unknown, status: number): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
    },
  })
}
