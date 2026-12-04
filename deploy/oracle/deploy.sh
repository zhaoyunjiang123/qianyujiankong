#!/usr/bin/env bash
# ============================================================
# 黔舆监控 - Oracle Cloud 一键部署脚本
# 适用: Ubuntu 22.04/24.04 ARM (aarch64) 免费实例
# 用法: 在项目根目录执行  bash deploy/oracle/deploy.sh
# ============================================================
set -euo pipefail

echo "============================================================"
echo "  黔舆监控 - 云端部署"
echo "============================================================"

PROJECT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$PROJECT_DIR"
echo "项目目录: $PROJECT_DIR"

# ---------- 1. 系统依赖 ----------
echo "[1/7] 安装系统依赖..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3 python3-venv python3-pip curl unzip >/dev/null

# ---------- 2. Python 虚拟环境 ----------
echo "[2/7] 创建 Python 虚拟环境..."
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
VENV_PY="$PROJECT_DIR/.venv/bin/python"

# ---------- 3. 安装 Python 依赖 ----------
echo "[3/7] 安装 Python 依赖..."
"$VENV_PY" -m pip install --quiet --upgrade pip
# 云端不需要浏览器抓取：不装 playwright / fastmcp（可选重型依赖）
"$VENV_PY" -m pip install --quiet \
    "requests>=2.32.5,<3" \
    "pytz>=2025.2,<2026" \
    "PyYAML>=6.0.3,<7" \
    "websockets>=13,<14" \
    "feedparser>=6,<7" \
    "boto3>=1.35,<2" \
    "fastapi>=0.115,<1" \
    "uvicorn[standard]>=0.32,<1" \
    "apscheduler>=3.10,<4"

# ---------- 4. 云端配置调整 ----------
echo "[4/7] 生成云端配置..."
CONFIG="config/config.yaml"
if [ ! -f "$CONFIG" ]; then
    echo "错误: 找不到 $CONFIG"; exit 1
fi
# 关闭 AI 分析（未配置密钥时会报错刷屏），如已配置可手动打开
"$VENV_PY" - <<'PY'
from pathlib import Path
p = Path("config/config.yaml")
s = p.read_text(encoding="utf-8")
# 仅当 ai_analysis 段存在且 enabled: true 时，改为 false（云端无密钥）
import re
s2 = re.sub(r'(^ai_analysis:\n(?:.*\n)*?\s*enabled:\s*)true', r'\1false', s, count=1)
if s2 != s:
    p.write_text(s2, encoding="utf-8")
    print("  已关闭云端 AI 分析（无密钥）")
else:
    print("  AI 分析配置保持不变")
PY

# ---------- 5. systemd 常驻服务 ----------
echo "[5/7] 配置 systemd 常驻服务..."
SERVICE_FILE="/etc/systemd/system/qianyu.service"
sudo tee "$SERVICE_FILE" >/dev/null <<EOF
[Unit]
Description=QianYu Monitor (FastAPI)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$PROJECT_DIR
Environment=PATH=$PROJECT_DIR/.venv/bin
ExecStart=$PROJECT_DIR/.venv/bin/uvicorn trendradar.api.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10
StandardOutput=append:$PROJECT_DIR/cloud_deploy.log
StandardError=append:$PROJECT_DIR/cloud_deploy.log

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable qianyu
sudo systemctl restart qianyu

# ---------- 6. 防火墙 ----------
echo "[6/7] 配置防火墙 (ufw)..."
if command -v ufw >/dev/null 2>&1; then
    sudo ufw allow 8000/tcp >/dev/null 2>&1 || true
    echo "  ufw 已放行 8000"
fi

# ---------- 7. 验证 ----------
echo "[7/7] 验证服务..."
for i in $(seq 1 20); do
    if curl -s -m 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then
        echo "  ✅ 服务已启动"
        break
    fi
    sleep 1
done
echo ""
echo "============================================================"
echo "  部署完成！"
echo "  本机验证: curl http://127.0.0.1:8000/health"
echo "  服务管理: sudo systemctl {status|restart|stop} qianyu"
echo "  日志: tail -f $PROJECT_DIR/cloud_deploy.log"
echo "============================================================"
