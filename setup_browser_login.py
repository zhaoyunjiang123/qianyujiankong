# coding=utf-8
"""
一次性人工验证脚本

运行后弹出可见浏览器窗口，打开抖音/快手/微博/小红书的贵州搜索页。
用户在窗口中完成验证码/扫码登录（人工操作，不做自动破解），
登录态保存在 .browser_profile 目录，之后每 3 分钟的自动抓取复用该登录态。
助手写入 browser_setup_done.txt 后本脚本退出并保存登录态。
"""
import time
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / ".browser_profile"
SENTINEL = ROOT / "browser_setup_done.txt"
if SENTINEL.exists():
    SENTINEL.unlink()

urls = [
    ("抖音", f"https://www.douyin.com/search/{quote('贵州')}?type=video&sort_type=1"),
    ("快手", f"https://www.kuaishou.com/search/video?searchKey={quote('贵州')}"),
    ("微博", f"https://s.weibo.com/weibo?q={quote('贵州')}&sort=hot"),
    ("小红书", f"https://www.xiaohongshu.com/search_result?keyword={quote('贵州')}"),
]

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE),
        headless=False,
        args=["--disable-blink-features=AutomationControlled",
              "--window-position=100,100", "--window-size=1366,900"],
        locale="zh-CN",
        viewport={"width": 1366, "height": 900},
    )
    for name, u in urls:
        pg = ctx.new_page()
        try:
            pg.goto(u, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            print(name, "打开失败:", e)
    print("请在弹出的浏览器窗口中完成各标签页的验证/登录，完成后告知助手")
    while not SENTINEL.exists():
        time.sleep(2)
    ctx.close()
print("登录态已保存到", PROFILE)