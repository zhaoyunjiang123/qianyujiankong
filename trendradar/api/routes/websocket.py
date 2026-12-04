# coding=utf-8
"""
实时更新 WebSocket

前端主数据通道：连接后发 `get_latest` 拉首屏数据，之后由定时任务
广播 `data_update` 触发刷新。
"""

import asyncio
from datetime import datetime
from typing import Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from trendradar.api.state import get_storage_manager
from trendradar.utils.time import format_date_folder

router = APIRouter()


class ConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        # 用 discard 而不是 remove：连接可能已被异常路径移除，
        # remove 会抛 KeyError 并让整个 handler 异常退出。
        self.active_connections.discard(websocket)

    async def broadcast(self, message: dict):
        dead = []
        # 复制一份再遍历，发送过程中集合可能被改动
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                dead.append(connection)
        for conn in dead:
            self.disconnect(conn)


manager = ConnectionManager()


def _build_latest_payload() -> dict:
    """读取最新快照并转成前端需要的结构（无数据时返回空结构而不是 None）"""
    storage_manager = get_storage_manager()
    backend = storage_manager.get_backend()
    today = format_date_folder()
    latest_data = backend.get_latest_crawl_data(today)

    if not latest_data:
        return {
            "date": today,
            "timestamp": "",
            "hotlist": [],
            "platforms": {},
            "is_fallback": False,
        }

    all_items = []
    for items in (latest_data.items or {}).values():
        all_items.extend(items or [])
    all_items.sort(key=lambda i: (i.source_id, i.rank or 0, i.title))

    return {
        "date": latest_data.date or today,
        "timestamp": latest_data.crawl_time,
        "hotlist": [
            {
                "rank": item.rank,
                "title": item.title,
                "source_id": item.source_id,
                "url": item.url,
            }
            for item in all_items
        ],
        "platforms": latest_data.id_to_name or {},
        "is_fallback": (latest_data.date or today) != today,
    }


@router.websocket("/updates")
async def websocket_updates(websocket: WebSocket):
    """
    实时数据更新通道

    服务端每 25 秒发送一次心跳，避免反代把空闲连接掐断；
    客户端发 `ping` 仍会收到 `pong`。
    """
    await manager.connect(websocket)

    async def heartbeat():
        try:
            while True:
                await asyncio.sleep(25)
                await websocket.send_json({
                    "type": "ping",
                    "timestamp": datetime.now().isoformat(),
                })
        except Exception:
            return

    hb_task = asyncio.create_task(heartbeat())

    try:
        # 连上先推一份当前数据，前端不用再单独发 get_latest
        try:
            await websocket.send_json({
                "type": "latest_data",
                "data": _build_latest_payload(),
            })
        except Exception:
            pass

        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.now().isoformat(),
                })
            elif data == "get_latest":
                try:
                    await websocket.send_json({
                        "type": "latest_data",
                        "data": _build_latest_payload(),
                    })
                except Exception as e:
                    await websocket.send_json({
                        "type": "error",
                        "message": f"读取最新数据失败：{e}",
                    })
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
    finally:
        hb_task.cancel()


async def broadcast_update(update_type: str, data: dict):
    """广播数据更新到所有连接的客户端"""
    message = {
        "type": update_type,
        "timestamp": datetime.now().isoformat(),
        "data": data,
    }
    await manager.broadcast(message)
