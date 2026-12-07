"""热点检测：把入选（去稳定/过稳定）且有坐标的变异按 3D 空间距离聚成候选位点。

纯逻辑、无 IO。只回答「强破坏突变是否在结构上聚成一片」，不判定成药性。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

from .screen import RankedVariant


@dataclass
class Hotspot:
    id: str
    positions: List[int]
    variant_count: int
    mean_ddg: float
    max_ddg: float
    in_disordered_region: bool


def _distance(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    dx = float(a["x"]) - float(b["x"])
    dy = float(a["y"]) - float(b["y"])
    dz = float(a["z"]) - float(b["z"])
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def detect_hotspots(
    ranked: Sequence[RankedVariant],
    distance_threshold: float,
) -> List[Hotspot]:
    """对入选且带坐标的变异做单连接聚类，返回候选位点（仅含 ≥2 个变异的簇）。"""
    selected = [
        r
        for r in ranked
        if r.impact_class in ("destabilizing", "stabilizing")
        and r.location is not None
        and r.ddg is not None
    ]
    n = len(selected)

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    for i in range(n):
        for j in range(i + 1, n):
            if _distance(selected[i].location, selected[j].location) <= distance_threshold:
                union(i, j)

    groups: Dict[int, List[RankedVariant]] = {}
    for i, r in enumerate(selected):
        groups.setdefault(find(i), []).append(r)

    hotspots: List[Hotspot] = []
    # 变异数多的簇优先编号
    for idx, members in enumerate(sorted(groups.values(), key=lambda g: -len(g)), start=1):
        if len(members) < 2:
            continue  # 孤立变异不算热点
        ddgs = [m.ddg for m in members if m.ddg is not None]
        hotspots.append(
            Hotspot(
                id=f"HS{idx}",
                positions=sorted(m.position for m in members),
                variant_count=len(members),
                mean_ddg=sum(ddgs) / len(ddgs),
                max_ddg=max(ddgs),
                in_disordered_region=any(
                    bool((m.confidence or {}).get("in_disordered_region")) for m in members
                ),
            )
        )
    return hotspots
