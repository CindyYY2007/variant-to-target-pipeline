"""评估计划（YAML）加载、校验与绑定：维度/权重/数据源都在这里读入。

代码只提供「名字 -> 实现」的注册表（:data:`ASSESSORS`）；本模块负责：
- 读 YAML 计划（维度 + 每个维度下的 assessor 名字 + 权重 + 数据源）。
- 用 ``target_assessment_config.schema.json`` 校验计划结构。
- 把数据源实例化成 ``DataSource``（离线读快照 / 在线占位）。
- 把 assessor 名字绑定到注册表实例，拼写错误 -> 启动即报错。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

from .assessor import ASSESSORS
from .datasource import DataSource, OfflineJsonSource, OnlineSource

try:
    import jsonschema
except ImportError:  # pragma: no cover - 可选，缺失时跳过校验
    jsonschema = None

_SCHEMA_DIR = Path(__file__).resolve().parents[3] / "schemas"


def load_plan(plan_path: str | Path) -> Dict[str, Any]:
    p = Path(plan_path)
    if not p.exists():
        raise FileNotFoundError(f"评估计划文件不存在：{p}")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def validate_plan(plan: Dict[str, Any]) -> None:
    """用 config schema 校验计划（jsonschema 缺失或 schema 找不到时跳过）。"""
    if jsonschema is None:
        return
    schema_path = _SCHEMA_DIR / "target_assessment_config.schema.json"
    if not schema_path.exists():
        return
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=plan, schema=schema)


def build_sources(plan: Dict[str, Any], sources_dir: str | Path) -> Dict[str, DataSource]:
    """按计划的 ``sources`` 段实例化数据源。离线快照路径相对 ``sources_dir``。"""
    sources_dir = Path(sources_dir)
    sources: Dict[str, DataSource] = {}
    for name, cfg in (plan.get("sources") or {}).items():
        mode = cfg.get("mode", "offline")
        version = cfg.get("version", "")
        if mode == "offline":
            path = cfg.get("path")
            full = None
            if path:
                p = Path(path)
                full = str(p if p.is_absolute() else sources_dir / p)
            sources[name] = OfflineJsonSource(name, full, version)
        else:
            sources[name] = OnlineSource(name, cfg.get("url", ""), version)
    return sources


def build_assessor_plan(plan: Dict[str, Any]) -> Dict[str, List[Tuple[str, float]]]:
    """返回 ``{维度名: [(assessor 名, 权重)]}``，并校验名字已在注册表中。"""
    dims: Dict[str, List[Tuple[str, float]]] = {}
    for dim, items in (plan.get("dimensions") or {}).items():
        for it in items:
            name = it["assessor"]
            if name not in ASSESSORS:
                raise KeyError(
                    f"评估计划引用了未注册的 assessor：{name!r}（维度 {dim!r}）；"
                    f"已注册：{sorted(ASSESSORS)}"
                )
            dims.setdefault(dim, []).append((name, it["weight"]))
    return dims
