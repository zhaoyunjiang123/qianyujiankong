# coding=utf-8
"""
预警通知模块

将预警信息发送到各种通知渠道。

与热榜报告推送（trendradar.notification）分离：报告推的是每日汇总，
预警推的是实时突发事件，两者频率、格式、触发条件都不同。

支持的渠道：
- 飞书 / 钉钉 / 企业微信（webhook）
- Telegram / Slack / ntfy / Bark
- 通用 Webhook（Discord、Matrix、IFTTT 等）

多账号：webhook 配置支持用 ; 分隔多个地址，逐个发送。
"""

import json
import logging
import email.header
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

from .models import TrendAlert, AlertLevel

logger = logging.getLogger(__name__)

# 级别元数据：图标、中文名、优先级
LEVEL_META = {
    "critical": ("🔴", "紧急", 4),
    "high": ("🟠", "高", 3),
    "medium": ("🟡", "中", 2),
    "low": ("🟢", "低", 1),
}

# 级别 -> 通知标题里的标记
LEVEL_TAG = {
    "critical": "紧急",
    "high": "高危",
    "medium": "中危",
    "low": "提示",
}


def _encode_header_value(value: str) -> str:
    """
    编码 HTTP 头值。

    HTTP 头只允许 latin-1 字符，中文标题需按 RFC 2047 编码为 =?utf-8?B?...?=，
    否则 requests 会抛 'latin-1 codec can't encode characters'。
    """
    try:
        value.encode("latin-1")
        return value
    except UnicodeEncodeError:
        return email.header.Header(value, "utf-8").encode()


class AlertNotifier:
    """
    预警通知器

    将热点预警按渠道格式发送到外部系统。
    所有渠道统一走 requests.post，单个渠道失败不影响其他渠道。
    """

    def __init__(self, config: Dict[str, Any] = None, proxy_url: str = ""):
        """
        初始化通知器

        Args:
            config: 通知渠道配置（通常是 load_config() 的结果）
            proxy_url: 代理地址（可选）
        """
        self.config = config or {}
        self.proxy_url = proxy_url
        self.websocket_clients = []
        self.timeout = 30

    # ------------------------------------------------------------------
    # 对外入口
    # ------------------------------------------------------------------

    def has_configured_channel(self) -> bool:
        """是否至少配置了一个可用的通知渠道"""
        return bool(self.configured_channels())

    def configured_channels(self) -> List[str]:
        """返回已配置的渠道名列表"""
        channels = []
        if self.config.get("FEISHU_WEBHOOK_URL"):
            channels.append("feishu")
        if self.config.get("DINGTALK_WEBHOOK_URL"):
            channels.append("dingtalk")
        if self.config.get("WEWORK_WEBHOOK_URL"):
            channels.append("wework")
        if self.config.get("TELEGRAM_BOT_TOKEN") and self.config.get("TELEGRAM_CHAT_ID"):
            channels.append("telegram")
        if self.config.get("SLACK_WEBHOOK_URL"):
            channels.append("slack")
        if self.config.get("BARK_URL"):
            channels.append("bark")
        if self.config.get("NTFY_TOPIC"):
            channels.append("ntfy")
        if self.config.get("GENERIC_WEBHOOK_URL"):
            channels.append("generic_webhook")
        return channels

    def send_notification(
        self,
        alert: TrendAlert,
        channels: List[str] = None,
        min_level: str = "medium",
    ) -> Dict[str, bool]:
        """
        发送预警到多个通知渠道

        Args:
            alert: 预警记录
            channels: 指定渠道列表，为空则发送到所有已配置渠道
            min_level: 最低推送级别（low/medium/high/critical），低于该级别不推

        Returns:
            各渠道发送结果 {渠道名: 是否成功}
        """
        if channels is None:
            channels = self.configured_channels()

        if not channels:
            logger.debug("未配置任何通知渠道，跳过预警推送")
            return {}

        level = alert.alert_level.value
        min_priority = LEVEL_META.get(min_level, (None, None, 2))[2]
        if LEVEL_META.get(level, (None, None, 1))[2] < min_priority:
            logger.debug(f"预警级别 {level} 低于推送门槛 {min_level}，跳过推送")
            return {}

        results: Dict[str, bool] = {}
        for channel in channels:
            try:
                handler = getattr(self, f"_send_{channel}", None)
                if handler is None:
                    results[channel] = False
                    continue
                results[channel] = handler(alert)
            except Exception as e:
                logger.error(f"[AlertNotifier] {channel} 发送失败: {e}")
                results[channel] = False

        return results

    async def send_websocket_alert(self, alert: TrendAlert, websocket_manager=None):
        """
        通过 WebSocket 发送预警

        Args:
            alert: 预警记录
            websocket_manager: WebSocket 管理器，需提供 broadcast 方法
        """
        if websocket_manager is None:
            return

        message = {
            "type": "hotspot_alert",
            "data": alert.to_dict(),
            "timestamp": datetime.now().isoformat(),
        }

        try:
            await websocket_manager.broadcast(message)
        except Exception as e:
            logger.error(f"[AlertNotifier] WebSocket 发送失败: {e}")

    # ------------------------------------------------------------------
    # 消息格式化
    # ------------------------------------------------------------------

    def format_alert_message(self, alert: TrendAlert, format_type: str = "markdown") -> str:
        """
        格式化预警消息

        Args:
            alert: 预警记录
            format_type: 格式类型 (markdown/text/html)

        Returns:
            格式化后的消息
        """
        topic = alert.topic_trend

        level_icon, level_name, _ = LEVEL_META.get(
            alert.alert_level.value, ("⚪", "未知", 1)
        )

        if format_type == "markdown":
            return self._format_markdown(alert, topic, level_icon, level_name)
        elif format_type == "html":
            return self._format_html(alert, topic, level_icon, level_name)
        else:
            return self._format_text(alert, topic, level_icon, level_name)

    def _format_markdown(
        self,
        alert: TrendAlert,
        topic: Any,
        level_icon: str,
        level_name: str,
    ) -> str:
        """格式化为 Markdown"""
        lines = [
            f"## {level_icon} 热点爆发预警 - {level_name}级别",
            "",
            f"**话题**: {topic.topic_title}",
            f"**预警时间**: {alert.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**置信度**: {alert.confidence_score * 100:.1f}%",
            "",
            "### 📊 热度指标",
            f"- 综合热度: {topic.overall_heat_score:.1f}/100",
            f"- 增长速度: {topic.heat_growth_rate:.3f}",
            f"- 覆盖平台: {topic.cross_platform_count} 个",
        ]

        if topic.platform_trends:
            lines.extend(["", "### 📈 平台分布"])
            for pt in topic.platform_trends.values():
                if pt.rank_change > 0:
                    change = f" (↑{pt.rank_change})"
                elif pt.rank_change < 0:
                    change = f" (↓{abs(pt.rank_change)})"
                else:
                    change = ""
                lines.append(f"- {pt.platform_name}: 第 {pt.current_rank} 名{change}")

        lines.extend([
            "",
            "### ⚠️ 预警原因",
            alert.alert_reason,
            "",
            "### 💡 建议行动",
            alert.recommended_action,
        ])

        if alert.predicted_peak_time:
            lines.extend([
                "",
                "### ⏰ 预测峰值时间",
                f"预计在 {alert.predicted_peak_time.strftime('%Y-%m-%d %H:%M')} 左右达到峰值",
            ])

        return "\n".join(lines)

    def _format_text(
        self,
        alert: TrendAlert,
        topic: Any,
        level_icon: str,
        level_name: str,
    ) -> str:
        """格式化为纯文本"""
        lines = [
            f"【热点爆发预警 - {level_name}级别】",
            f"话题: {topic.topic_title}",
            f"时间: {alert.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
            f"热度: {topic.overall_heat_score:.1f}/100 | 平台: {topic.cross_platform_count}个",
            f"原因: {alert.alert_reason}",
            f"建议: {alert.recommended_action}",
        ]

        if alert.predicted_peak_time:
            lines.append(f"预测峰值: {alert.predicted_peak_time.strftime('%m-%d %H:%M')}")

        return " | ".join(lines)

    def _format_html(
        self,
        alert: TrendAlert,
        topic: Any,
        level_icon: str,
        level_name: str,
    ) -> str:
        """格式化为 HTML"""
        level_colors = {
            "critical": "#ff4d4f",
            "high": "#ff7a45",
            "medium": "#ffa940",
            "low": "#73d13d",
        }
        color = level_colors.get(alert.alert_level.value, "#999")

        platforms_html = ""
        for pt in topic.platform_trends.values():
            if pt.rank_change > 0:
                change = f"<span style='color:#f56c6c'>↑{pt.rank_change}</span>"
            elif pt.rank_change < 0:
                change = f"<span style='color:#67c23a'>↓{abs(pt.rank_change)}</span>"
            else:
                change = ""
            platforms_html += f"<li>{pt.platform_name}: 第 {pt.current_rank} 名 {change}</li>"

        peak_time_html = ""
        if alert.predicted_peak_time:
            peak_time_html = (
                f"<p><strong>预测峰值时间:</strong> "
                f"{alert.predicted_peak_time.strftime('%Y-%m-%d %H:%M')}</p>"
            )

        return f"""
        <div style="border: 2px solid {color}; border-radius: 8px; padding: 16px; margin: 10px 0; background: #fafafa;">
            <h3 style="color: {color}; margin-top: 0;">{level_icon} 热点爆发预警 - {level_name}级别</h3>
            <p><strong>话题:</strong> {topic.topic_title}</p>
            <p><strong>预警时间:</strong> {alert.created_at.strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>置信度:</strong> {alert.confidence_score * 100:.1f}%</p>

            <h4>📊 热度指标</h4>
            <ul>
                <li>综合热度: {topic.overall_heat_score:.1f}/100</li>
                <li>增长速度: {topic.heat_growth_rate:.3f}</li>
                <li>覆盖平台: {topic.cross_platform_count} 个</li>
            </ul>

            <h4>📈 平台分布</h4>
            <ul>{platforms_html}</ul>

            <h4>⚠️ 预警原因</h4>
            <p>{alert.alert_reason}</p>

            <h4>💡 建议行动</h4>
            <p>{alert.recommended_action}</p>

            {peak_time_html}
        </div>
        """

    def _format_slack(self, alert: TrendAlert) -> str:
        """格式化为 Slack mrkdwn（Slack 用 *bold* 而非 **bold**）"""
        text = self.format_alert_message(alert, "markdown")
        lines = []
        for line in text.split("\n"):
            if line.startswith("## "):
                lines.append(f"*{line[3:].strip()}*")
            elif line.startswith("### "):
                lines.append(f"*{line[4:].strip()}*")
            else:
                lines.append(line.replace("**", "*"))
        return "\n".join(lines)

    def _format_telegram(self, alert: TrendAlert) -> str:
        """格式化为 Telegram HTML（parse_mode=HTML，需转义尖括号）"""
        text = self.format_alert_message(alert, "text")
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _plain_text(self, alert: TrendAlert) -> str:
        """去除 markdown 记号的纯文本（ntfy / Bark 用）"""
        text = self.format_alert_message(alert, "markdown")
        replacements = {
            "## ": "", "### ": "", "**": "", "📊": "", "📈": "",
            "⚠️": "", "💡": "", "⏰": "", "- ": "· ",
        }
        for old, new in replacements.items():
            text = text.replace(old, new)
        return text

    # ------------------------------------------------------------------
    # 各渠道发送实现
    # ------------------------------------------------------------------

    def _post(self, url: str, payload: Dict[str, Any], headers: Dict[str, str] = None) -> bool:
        """统一 POST 请求"""
        proxies = None
        if self.proxy_url:
            proxies = {"http": self.proxy_url, "https": self.proxy_url}
        try:
            response = requests.post(
                url,
                headers=headers or {"Content-Type": "application/json"},
                json=payload,
                proxies=proxies,
                timeout=self.timeout,
            )
            if response.status_code == 200:
                return True
            logger.error(
                f"[AlertNotifier] 请求失败，状态码：{response.status_code}，"
                f"响应：{response.text[:200]}"
            )
            return False
        except Exception as e:
            logger.error(f"[AlertNotifier] 请求出错：{e}")
            return False

    def _split_accounts(self, value: str) -> List[str]:
        """按 ; 分隔多账号"""
        if not value:
            return []
        return [acc.strip() for acc in value.split(";") if acc.strip()]

    def _send_feishu(self, alert: TrendAlert) -> bool:
        """发送到飞书"""
        webhooks = self._split_accounts(self.config.get("FEISHU_WEBHOOK_URL", ""))
        if not webhooks:
            return False

        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        content = self.format_alert_message(alert, "markdown")
        payload = {
            "msg_type": "text",
            "content": {"text": f"[{level_tag}] {content}"},
        }

        ok = False
        for webhook in webhooks:
            if self._post(webhook, payload):
                ok = True
        if ok:
            logger.info(f"[AlertNotifier] 飞书预警已发送: {alert.topic_trend.topic_title}")
        return ok

    def _send_dingtalk(self, alert: TrendAlert) -> bool:
        """发送到钉钉"""
        webhooks = self._split_accounts(self.config.get("DINGTALK_WEBHOOK_URL", ""))
        if not webhooks:
            return False

        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        title = f"{level_tag}级热点预警 - {alert.topic_trend.topic_title[:30]}"
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": f"### {title}\n\n{self.format_alert_message(alert, 'markdown')}",
            },
        }

        ok = False
        for webhook in webhooks:
            if self._post(webhook, payload):
                ok = True
        if ok:
            logger.info(f"[AlertNotifier] 钉钉预警已发送: {alert.topic_trend.topic_title}")
        return ok

    def _send_wework(self, alert: TrendAlert) -> bool:
        """发送到企业微信"""
        webhooks = self._split_accounts(self.config.get("WEWORK_WEBHOOK_URL", ""))
        if not webhooks:
            return False

        msg_type = self.config.get("WEWORK_MSG_TYPE", "markdown")
        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        title = f"{level_tag}级热点预警 - {alert.topic_trend.topic_title[:30]}"

        if msg_type == "markdown":
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "content": f"### {title}\n\n{self.format_alert_message(alert, 'markdown')}"
                },
            }
        else:
            payload = {
                "msgtype": "text",
                "text": {"content": self.format_alert_message(alert, "text")},
            }

        ok = False
        for webhook in webhooks:
            if self._post(webhook, payload):
                ok = True
        if ok:
            logger.info(f"[AlertNotifier] 企业微信预警已发送: {alert.topic_trend.topic_title}")
        return ok

    def _send_telegram(self, alert: TrendAlert) -> bool:
        """发送到 Telegram"""
        bot_token = self.config.get("TELEGRAM_BOT_TOKEN", "")
        chat_id = self.config.get("TELEGRAM_CHAT_ID", "")
        if not bot_token or not chat_id:
            return False

        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": self._format_telegram(alert),
            "disable_web_page_preview": True,
        }

        if self._post(url, payload):
            logger.info(f"[AlertNotifier] Telegram 预警已发送: {alert.topic_trend.topic_title}")
            return True
        return False

    def _send_slack(self, alert: TrendAlert) -> bool:
        """发送到 Slack"""
        webhooks = self._split_accounts(self.config.get("SLACK_WEBHOOK_URL", ""))
        if not webhooks:
            return False

        payload = {"text": self._format_slack(alert)}

        ok = False
        for webhook in webhooks:
            proxies = None
            if self.proxy_url:
                proxies = {"http": self.proxy_url, "https": self.proxy_url}
            try:
                response = requests.post(
                    webhook,
                    headers={"Content-Type": "application/json"},
                    json=payload,
                    proxies=proxies,
                    timeout=self.timeout,
                )
                if response.status_code == 200:
                    ok = True
                else:
                    logger.error(f"[AlertNotifier] Slack 发送失败，状态码：{response.status_code}")
            except Exception as e:
                logger.error(f"[AlertNotifier] Slack 发送出错：{e}")
        if ok:
            logger.info(f"[AlertNotifier] Slack 预警已发送: {alert.topic_trend.topic_title}")
        return ok

    def _send_bark(self, alert: TrendAlert) -> bool:
        """发送到 Bark（iOS 推送）"""
        bark_url = self.config.get("BARK_URL", "")
        if not bark_url:
            return False

        parsed = urlparse(bark_url)
        device_key = parsed.path.strip("/").split("/")[0] if parsed.path else None
        if not device_key:
            logger.error(f"[AlertNotifier] Bark URL 格式错误，无法提取 device_key: {bark_url}")
            return False

        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        payload = {
            "title": f"{level_tag}级热点预警",
            "body": self._plain_text(alert),
            "markdown": self.format_alert_message(alert, "markdown"),
            "device_key": device_key,
            "sound": "default",
            "group": "热点预警",
            "action": "none",
        }

        if self._post(f"{parsed.scheme}://{parsed.netloc}/push", payload):
            logger.info(f"[AlertNotifier] Bark 预警已发送: {alert.topic_trend.topic_title}")
            return True
        return False

    def _send_ntfy(self, alert: TrendAlert) -> bool:
        """发送到 ntfy"""
        topic = self.config.get("NTFY_TOPIC", "")
        if not topic:
            return False

        server_url = (self.config.get("NTFY_SERVER_URL") or "https://ntfy.sh").rstrip("/")
        if not server_url.startswith(("http://", "https://")):
            server_url = f"https://{server_url}"

        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        headers = {
            # HTTP 头只能放 latin-1 字符，中文标题需按 RFC 2047 编码
            "Title": _encode_header_value(f"{level_tag}级热点预警"),
            "Content-Type": "text/plain; charset=utf-8",
        }
        token = self.config.get("NTFY_TOKEN", "")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        proxies = None
        if self.proxy_url:
            proxies = {"http": self.proxy_url, "https": self.proxy_url}

        try:
            response = requests.post(
                f"{server_url}/{topic}",
                headers=headers,
                data=self._plain_text(alert).encode("utf-8"),
                proxies=proxies,
                timeout=self.timeout,
            )
            if response.status_code == 200:
                logger.info(f"[AlertNotifier] ntfy 预警已发送: {alert.topic_trend.topic_title}")
                return True
            logger.error(f"[AlertNotifier] ntfy 发送失败，状态码：{response.status_code}")
            return False
        except Exception as e:
            logger.error(f"[AlertNotifier] ntfy 发送出错：{e}")
            return False

    def _send_generic_webhook(self, alert: TrendAlert) -> bool:
        """发送到通用 Webhook（Discord / Matrix / IFTTT 等）"""
        webhooks = self._split_accounts(self.config.get("GENERIC_WEBHOOK_URL", ""))
        if not webhooks:
            return False

        level_tag = LEVEL_TAG.get(alert.alert_level.value, "提示")
        title = f"{level_tag}级热点预警 - {alert.topic_trend.topic_title[:30]}"
        content = self.format_alert_message(alert, "markdown")

        template = self.config.get("GENERIC_WEBHOOK_TEMPLATE", "")
        if template:
            try:
                payload = json.loads(
                    template.replace("{title}", title).replace("{content}", content)
                )
            except json.JSONDecodeError:
                logger.error("[AlertNotifier] 通用 Webhook 模板解析失败，回退默认格式")
                payload = {"title": title, "content": content}
        else:
            payload = {"title": title, "content": content}

        ok = False
        for webhook in webhooks:
            if self._post(webhook, payload):
                ok = True
        if ok:
            logger.info(
                f"[AlertNotifier] 通用 Webhook 预警已发送: {alert.topic_trend.topic_title}"
            )
        return ok
