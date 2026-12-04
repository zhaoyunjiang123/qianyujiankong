# coding=utf-8
"""端到端页面自检：加载各路由，收集控制台错误、接口失败与关键 DOM 状态。"""

import json
import sys
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
ROUTES = [
    ("/", "仪表盘"),
    ("/hotlist", "热点榜单"),
    ("/trends", "趋势分析"),
    ("/platforms", "平台对比"),
    ("/ai", "AI 洞察"),
    ("/alerts", "热点预警"),
]


def main() -> int:
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1600, "height": 1000})

        console_errors = []
        failed_requests = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on(
            "requestfailed",
            lambda r: failed_requests.append(f"{r.method} {r.url} -> {r.failure}")
            if "/api/" in r.url or "/ws/" in r.url
            else None,
        )

        results = []
        for path, name in ROUTES:
            console_errors.clear()
            failed_requests.clear()
            resp = page.goto(BASE + path, wait_until="networkidle", timeout=45000)
            time.sleep(1.2)

            info = page.evaluate(
                """() => {
                    const app = document.querySelector('#app');
                    const text = (document.body.innerText || '').trim();
                    const textLen = text.length;
                    const hasNav = !!document.querySelector('.el-menu');
                    const charts = document.querySelectorAll('canvas').length;
                    const cards = document.querySelectorAll('.el-card').length;
                    return { textLen, hasNav, charts, cards,
                             snippet: text.slice(0, 120).replace(/\\s+/g, ' ') };
                }"""
            )

            ok = (
                resp is not None
                and resp.status == 200
                and info["textLen"] > 60
                and info["hasNav"]
            )
            if not ok:
                failures.append(f"{name} 渲染异常: {info}")

            results.append(
                {
                    "route": path,
                    "name": name,
                    "status": resp.status if resp else None,
                    "render_ok": ok,
                    **info,
                    "console_errors": list(console_errors[:5]),
                    "failed_requests": list(failed_requests[:5]),
                }
            )

        # 交互：热点榜单点“查看详情”，确认弹窗有反馈
        page.goto(BASE + "/hotlist", wait_until="networkidle", timeout=45000)
        time.sleep(1.0)
        interaction = {}
        try:
            detail_btn = page.locator("button:has-text('查看详情')").first
            detail_btn.click(timeout=8000)
            page.wait_for_selector(".el-dialog", timeout=15000)
            # 等待抓取完成（成功或失败都会有内容）
            page.wait_for_function(
                """() => {
                    const d = document.querySelector('.el-dialog');
                    if (!d) return false;
                    return !d.querySelector('.el-loading-mask.is-active, .is-loading');
                }""",
                timeout=70000,
            )
            time.sleep(0.6)
            interaction["dialog"] = page.evaluate(
                """() => {
                    const d = document.querySelector('.el-dialog__body');
                    return { open: !!d, textLen: (d?.innerText || '').length,
                             snippet: (d?.innerText || '').slice(0, 150).replace(/\\s+/g, ' ') };
                }"""
            )
        except Exception as e:
            interaction["dialog_error"] = str(e)

        # 交互：预警页打开配置抽屉
        page.goto(BASE + "/alerts", wait_until="networkidle", timeout=45000)
        time.sleep(1.0)
        try:
            page.locator("button:has-text('预警设置')").first.click(timeout=8000)
            page.wait_for_selector(".el-drawer", timeout=10000)
            time.sleep(1.2)
            interaction["config_drawer"] = page.evaluate(
                """() => {
                    const inputs = document.querySelectorAll('.el-drawer .el-input-number input');
                    return { open: !!document.querySelector('.el-drawer'), inputs: inputs.length,
                             first: inputs[0]?.value || '' };
                }"""
            )
        except Exception as e:
            interaction["config_drawer_error"] = str(e)

        browser.close()

    print(json.dumps({"results": results, "interaction": interaction}, ensure_ascii=False, indent=2))
    if failures:
        print("FAILURES:", *failures, sep="\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
