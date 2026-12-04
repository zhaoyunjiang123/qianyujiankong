import os
import uvicorn
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    """
    启动 TrendRadar API 服务器

    云端部署（Fly.io / Render 等）通过 PORT 环境变量注入端口，
    本地开发默认仍使用 8000。reload 只在本地开发时开启。
    """
    port = int(os.getenv("PORT", "8000"))
    reload = os.getenv("UVICORN_RELOAD", "0") == "1"

    logger.info(f"Starting TrendRadar API server on 0.0.0.0:{port}")
    uvicorn.run(
        "trendradar.api.main:app",
        host="0.0.0.0",
        port=port,
        reload=reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
