"""数据源抽象：离线快照优先，保留在线接口。

assessor 只依赖 :class:`DataSource` 抽象，离线/在线切换只改配置，不动 assessor 代码。
快照不存在时视为空 -> assessor 返回 unknown（无覆盖，非否定）。
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional


class DataSource(ABC):
    name: str = ""
    mode: str = "offline"
    version: str = ""

    @abstractmethod
    def fetch(self, key: str) -> Optional[Dict[str, Any]]:
        """按 key（gene symbol 或 uniprot accession）取记录；无数据返回 None。"""


class OfflineJsonSource(DataSource):
    """读本地 JSON 快照（对象按 key 索引）；文件不存在时视为空。"""

    def __init__(self, name: str, path: Optional[str], version: str = ""):
        self.name = name
        self.mode = "offline"
        self.version = version
        self.path = path
        self._data: Dict[str, Any] = {}
        if path:
            p = Path(path)
            if p.exists():
                loaded = json.loads(p.read_text(encoding="utf-8"))
                self._data = loaded if isinstance(loaded, dict) else {}

    def fetch(self, key: str) -> Optional[Dict[str, Any]]:
        return self._data.get(key)


class OnlineSource(DataSource):
    """在线 API 占位：保留接口，尚未实现（后续在此接 REST）。"""

    def __init__(self, name: str, url: str, version: str = ""):
        self.name = name
        self.mode = "online"
        self.url = url
        self.version = version

    def fetch(self, key: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError(
            f"在线数据源 {self.name} 尚未实现（mode=online 为预留接口）"
        )
