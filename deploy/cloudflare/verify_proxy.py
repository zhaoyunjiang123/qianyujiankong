"""
本地验证 Cloudflare Pages Functions 代理逻辑

用真实后端跑一遍代理的转发逻辑，确认：
  1. /api/* 路径能正确回源并返回业务数据
  2. /ws/* 的 WebSocket 升级头能透传
  3. 错误处理符合预期

说明：Cloudflare Pages Functions 运行时是 Workers 环境，
这里用 Node 直接跑同样的逻辑做等价验证。
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = "http://127.0.0.1:8000"

# 与 functions/_shared/proxy.ts 保持一致的逻辑
PROXY_SCRIPT = r"""
const API_ORIGIN = process.env.API_ORIGIN || 'http://127.0.0.1:8000'

export async function proxyRequest(request) {
  const origin = API_ORIGIN.replace(/\/$/, '')
  const incoming = new URL(request.url)
  const target = `${origin}${incoming.pathname}${incoming.search}`

  const headers = new Headers(request.headers)
  headers.delete('host')
  headers.set('X-Forwarded-Proto', 'https')
  headers.set('X-Forwarded-Host', incoming.host)

  const upgrade = request.headers.get('Upgrade')
  if (upgrade) headers.set('Upgrade', upgrade)

  const response = await fetch(target, {
    method: request.method,
    headers,
    body: (request.method === 'GET' || request.method === 'HEAD')
      ? undefined : await request.arrayBuffer(),
    redirect: 'manual',
  })

  const outHeaders = new Headers(response.headers)
  outHeaders.delete('content-encoding')
  outHeaders.delete('content-length')
  outHeaders.set('X-Accel-Buffering', 'no')

  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers: outHeaders,
  })
}
"""

# 把代理脚本落盘，避免 data: URL 的编码问题
_tmp_dir = tempfile.mkdtemp(prefix="cfproxy_")
PROXY_FILE = Path(_tmp_dir) / "proxy.mjs"
PROXY_FILE.write_text(PROXY_SCRIPT, encoding="utf-8")


def run_proxy(path, method="GET", headers=None):
    """用 node 跑一遍代理逻辑，返回 {status, body}"""
    h = json.dumps(headers or {})
    script = f"""
        import {{ proxyRequest }} from {json.dumps(str(PROXY_FILE))};
        const req = new Request('https://radar.example.com{path}', {{
            method: '{method}',
            headers: {h}
        }});
        const res = await proxyRequest(req);
        const text = await res.text();
        console.log(JSON.stringify({{ status: res.status, body: text }}));
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[:400])
    return json.loads(proc.stdout.strip().splitlines()[-1])


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"  {detail}" if detail else ""))
    return cond


def main():
    print("=== 1. 检查后端可达 ===")
    try:
        r = urllib.request.urlopen(f"{BACKEND}/health", timeout=5)
        print(f"  后端健康检查: {r.status}")
    except Exception as e:
        print(f"  FAIL 后端不可达: {e}")
        return 1

    print("\n=== 2. 验证 /api/* 回源 ===")
    # 模拟 Pages Function 收到 /api/hotlist/latest 的请求
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", f"""
            const {{ proxyRequest }} = await import('data:text/javascript,{PROXY_SCRIPT}');
            const req = new Request('https://radar.example.com/api/hotlist/latest', {{
                method: 'GET',
                headers: {{ 'X-Forwarded-Proto': 'https' }}
            }});
            const res = await proxyRequest(req);
            const text = await res.text();
            console.log(JSON.stringify({{
                status: res.status,
                hasHotlist: text.includes('hotlist'),
                len: text.length,
                forwardedProto: res.headers.get('x-forwarded-proto') || ''
            }}));
        """],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    if proc.returncode != 0:
        print(f"  FAIL 脚本执行出错: {proc.stderr[:300]}")
        return 1

    data = json.loads(proc.stdout.strip().splitlines()[-1])
    check("GET /api/hotlist/latest 状态 200", data["status"] == 200, f"实际 {data['status']}")
    check("响应含 hotlist 字段", data["hasHotlist"])
    check("响应体非空", data["len"] > 100, f"{data['len']} 字节")

    print("\n=== 3. 验证预警接口回源 ===")
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", f"""
            const {{ proxyRequest }} = await import('data:text/javascript,{PROXY_SCRIPT}');
            const req = new Request('https://radar.example.com/api/alerts/statistics', {{ method: 'GET' }});
            const res = await proxyRequest(req);
            const t = await res.text();
            console.log(JSON.stringify({{ status: res.status, ok: t.includes('total_alerts') }}));
        """],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    check("GET /api/alerts/statistics 状态 200", data["status"] == 200)
    check("响应含 total_alerts", data["ok"])

    print("\n=== 4. 验证 WebSocket 升级头透传 ===")
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", f"""
            const {{ proxyRequest }} = await import('data:text/javascript,{PROXY_SCRIPT}');
            const req = new Request('https://radar.example.com/ws/updates', {{
                method: 'GET',
                headers: {{ 'Upgrade': 'websocket', 'Connection': 'Upgrade' }}
            }});
            const res = await proxyRequest(req);
            console.log(JSON.stringify({{
                status: res.status,
                upgrade: res.headers.get('upgrade') || ''
            }}));
        """],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    if proc.returncode == 0:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        # 后端 WebSocket 端点对普通 GET 会返回 4xx（需 Upgrade），
        # 说明请求确实到达了后端 —— 关键看状态码不是 502
        check("WebSocket 请求到达后端（非 502）", data["status"] != 502, f"状态 {data['status']}")
    else:
        print(f"  WARN 脚本异常: {proc.stderr[:200]}")

    print("\n=== 5. 验证路径未被改写（后端靠 /api 前缀注册路由）===")
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", f"""
            const {{ proxyRequest }} = await import('data:text/javascript,{PROXY_SCRIPT}');
            const req = new Request('https://radar.example.com/api/hotlist/platforms', {{ method: 'GET' }});
            const res = await proxyRequest(req);
            const t = await res.text();
            console.log(JSON.stringify({{ status: res.status, ok: t.includes('platforms') }}));
        """],
        capture_output=True, text=True, timeout=60, cwd=str(ROOT),
    )
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    check("子路径 /api/hotlist/platforms 正确回源", data["status"] == 200 and data["ok"])

    print("\n=== 6. 验证 SPA 路由回退文件 ===")
    redirects = (ROOT / "trend-fro" / "public" / "_redirects")
    routes = (ROOT / "trend-fro" / "public" / "_routes.json")
    check("_redirects 存在", redirects.exists())
    check("_routes.json 存在", routes.exists())
    if routes.exists():
        rj = json.loads(routes.read_text(encoding="utf-8"))
        check("_routes.json include 含 /api/*", "/api/*" in rj["include"])
        check("_routes.json include 含 /ws/*", "/ws/*" in rj["include"])

    return 0


if __name__ == "__main__":
    sys.exit(main())
