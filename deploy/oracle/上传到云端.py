#!/usr/bin/env python3
"""
把项目上传到 Oracle Cloud 实例（无需在云端装 git）。
用法:
    python deploy/oracle/上传到云端.py <服务器公网IP>

需要本机已生成 SSH 密钥: ~/.ssh/oracle_cloud (注册指南第三步)
"""
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
KEY = Path.home() / ".ssh" / "oracle_cloud"

# 排除目录：虚拟环境、浏览器登录态、日志、临时脚本、缓存
EXCLUDES = [
    ".venv", ".git", "node_modules", ".browser_profile",
    "__pycache__", ".pytest_cache", "output", "dist-single",
    "*.log", "inspect_*.py", "check_*.py", "*.png",
    "deploy/cloudflare/.tunnel.token", "黔舆监控-单文件版.html",
]


def main():
    if len(sys.argv) < 2:
        print("用法: python deploy/oracle/上传到云端.py <服务器公网IP>")
        sys.exit(1)

    host = sys.argv[1]
    user = "ubuntu"  # Oracle Ubuntu 镜像默认用户

    if not KEY.exists():
        print(f"错误: 找不到 SSH 私钥 {KEY}")
        print("请先按注册指南第三步生成密钥: ssh-keygen -t rsa -b 4096 -f %USERPROFILE%\\.ssh\\oracle_cloud")
        sys.exit(1)

    print(f"目标: {user}@{host}")
    print(f"项目: {PROJECT_ROOT}")
    print("\n[1/3] 测试 SSH 连接...")
    r = subprocess.run(
        ["ssh", "-i", str(KEY), "-o", "StrictHostKeyChecking=no",
         "-o", "ConnectTimeout=15", f"{user}@{host}", "echo OK"],
        capture_output=True, text=True, timeout=30,
    )
    if r.returncode != 0 or "OK" not in r.stdout:
        print("SSH 连接失败:")
        print(r.stderr)
        print("\n排查: 确认实例 Running、安全列表放行 22 端口、公钥已粘贴到实例")
        sys.exit(1)
    print("  ✅ SSH 连接成功")

    # 用 tar 打包上传（排除大文件/敏感文件）
    print("\n[2/3] 打包并上传项目...")
    exclude_args = []
    for e in EXCLUDES:
        exclude_args += ["--exclude", e]

    remote_dir = "/home/ubuntu/qianyu"
    # 通过 ssh 在远端建目录，tar 流直接解压
    tar_cmd = ["tar", "-czf", "-", "-C", str(PROJECT_ROOT)] + exclude_args + ["."]
    ssh_cmd = ["ssh", "-i", str(KEY), "-o", "StrictHostKeyChecking=no",
               f"{user}@{host}", f"mkdir -p {remote_dir} && tar -xzf - -C {remote_dir}"]

    p1 = subprocess.Popen(tar_cmd, stdout=subprocess.PIPE)
    p2 = subprocess.Popen(ssh_cmd, stdin=p1.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p1.stdout.close()
    out, err = p2.communicate(timeout=300)
    if p2.returncode != 0:
        print("上传失败:", err.decode("utf-8", "ignore"))
        sys.exit(1)
    print("  ✅ 项目已上传")

    # 执行部署脚本
    print("\n[3/3] 在云端执行部署脚本...")
    deploy_cmd = f"cd {remote_dir} && bash deploy/oracle/deploy.sh"
    r = subprocess.run(
        ["ssh", "-i", str(KEY), "-o", "StrictHostKeyChecking=no", f"{user}@{host}", deploy_cmd],
        timeout=600,
    )
    if r.returncode != 0:
        print("部署脚本执行失败，请检查云端日志")
        sys.exit(1)

    print("\n" + "=" * 60)
    print("  部署完成！")
    print(f"  公网访问: http://{host}:8000")
    print("  下一步: 把 Cloudflare 域名指向这个 IP")
    print("=" * 60)


if __name__ == "__main__":
    main()
