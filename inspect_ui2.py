# coding=utf-8
"""深入自检：表格行数、筛选、搜索、日期、单文件版。"""

import json
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
out = {}


def rows(page):
    return page.locator(".el-table__body tbody tr").count()


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    # 热点榜单：默认行数 / 平台筛选 / 搜索 / 分页
    page.goto(BASE + "/hotlist", wait_until="networkidle", timeout=45000)
    time.sleep(1.5)
    out["hotlist_default_rows"] = rows(page)
    out["hotlist_total_text"] = page.locator(".el-pagination__total").inner_text() if page.locator(".el-pagination__total").count() else ""

    # 点击“微博”平台
    page.locator(".platform-option:has-text('微博')").first.click()
    time.sleep(1.2)
    out["hotlist_weibo_rows"] = rows(page)
    out["hotlist_weibo_url"] = page.url
    out["hotlist_weibo_total"] = page.locator(".el-pagination__total").inner_text() if page.locator(".el-pagination__total").count() else ""

    # 搜索
    page.locator(".platform-option:has-text('全部平台')").first.click()
    time.sleep(0.6)
    page.fill("input[placeholder='输入关键词搜索热点...']", "贵州")
    time.sleep(1.2)
    out["hotlist_search_rows"] = rows(page)
    out["hotlist_search_total"] = page.locator(".el-pagination__total").inner_text() if page.locator(".el-pagination__total").count() else ""

    # 分页
    page.fill("input[placeholder='输入关键词搜索热点...']", "")
    time.sleep(1.0)
    next_btn = page.locator(".el-pagination button.btn-next")
    if next_btn.count() and next_btn.first.is_enabled():
        next_btn.first.click()
        time.sleep(1.0)
        out["hotlist_page2_rows"] = rows(page)
        out["hotlist_page_active"] = page.locator(".el-pager li.is-active").inner_text()

    # 趋势页：平台对比表格行数
    page.goto(BASE + "/trends", wait_until="networkidle", timeout=45000)
    time.sleep(1.8)
    out["trends_table_rows"] = rows(page)
    out["trends_total_tag"] = page.locator(".el-tag:has-text('近')").first.inner_text() if page.locator(".el-tag:has-text('近')").count() else ""

    # 预警页：切到历史 tab
    page.goto(BASE + "/alerts", wait_until="networkidle", timeout=45000)
    time.sleep(1.5)
    out["alerts_topic_items"] = page.locator(".alert-item").count()
    page.locator("label:has-text('预警历史')").first.click()
    time.sleep(2.0)
    out["alerts_history_items"] = page.locator(".alert-item").count()

    out["console_errors"] = errors[-8:]
    page.close()

    # 单文件版（file://）
    single = "file:///D:/360安全浏览器下载/ai-sentiment-analysis-hub-master/ai-sentiment-analysis-hub-master/黔舆监控-单文件版.html"
    page2 = browser.new_page(viewport={"width": 1600, "height": 1000})
    single_errors = []
    page2.on("console", lambda m: single_errors.append(m.text) if m.type == "error" else None)
    page2.goto(single, wait_until="load", timeout=60000)
    time.sleep(6)
    out["single_file"] = page2.evaluate(
        """() => ({
            appChildren: document.querySelector('#app')?.children.length || 0,
            textLen: (document.body.innerText || '').trim().length,
            hasNav: !!document.querySelector('.el-menu'),
            hash: location.hash,
            snippet: (document.body.innerText || '').trim().slice(0, 150).replace(/\\s+/g, ' ')
        })"""
    )
    # 单文件版导航
    try:
        page2.locator(".el-menu-item:has-text('热点榜单')").first.click()
        time.sleep(3)
        out["single_file_nav"] = page2.evaluate(
            """() => ({
                hash: location.hash,
                textLen: (document.body.innerText || '').trim().length,
                rows: document.querySelectorAll('.el-table__body tbody tr').length
            })"""
        )
    except Exception as e:
        out["single_file_nav_error"] = str(e)
    out["single_file_errors"] = single_errors[-8:]
    browser.close()

print(json.dumps(out, ensure_ascii=False, indent=2))
