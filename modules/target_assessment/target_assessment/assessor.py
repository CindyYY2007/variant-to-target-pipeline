"""Assessor 接口、上下文与声明式注册表。

评估角度（assessor）的**实现**写在代码里（YAML 装不下逻辑）；名字 + level 作为 key 注册。
维度分组、权重、启用/停用全部在 YAML 评估计划里声明，运行时按名字绑定。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# 三值证据结论
VERDICT_POSITIVE = "positive"
VERDICT_NEGATIVE = "negative"
VERDICT_UNKNOWN = "unknown"


@dataclass
class AssessorResult:
    """单个评估角度产出的三值结果。``score`` 方向：0..1，越高越适合作为药物靶点。"""

    assessor: str
    level: str  # "gene" | "site"
    verdict: str  # positive / negative / unknown
    score: Optional[float]  # unknown 时为 None
    confidence: float  # 0..1，该结论的置信度
    evidence: Dict[str, Any] = field(default_factory=dict)
    sources: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转成契约里的 assessor_result 对象。"""
        return {
            "assessor": self.assessor,
            "level": self.level,
            "verdict": self.verdict,
            "score": self.score,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "sources": self.sources,
        }


@dataclass
class SiteInfo:
    """site 级评估的位点上下文。"""

    position: Optional[int]
    wildtype: str
    mutant: str
    structure_path: Optional[str] = None
    location: Optional[Dict[str, Any]] = None  # {chain, resnum, x, y, z}


@dataclass
class AssessContext:
    """评估上下文：gene 级只用 gene 字段；site 级额外带 ``site``。

    ``structure_path``：野生型结构（PDB）路径，供 gene 级结构计算（如 pocket/fpocket）使用。
    """

    gene_symbol: str
    uniprot_accession: str
    sources: Dict[str, Any]  # 数据源名 -> DataSource
    site: Optional[SiteInfo] = None
    structure_path: Optional[str] = None


class Assessor(ABC):
    name: str = ""
    level: str = "gene"

    @abstractmethod
    def assess(self, ctx: AssessContext) -> AssessorResult:
        """评估一个靶点（gene 或 site 级），返回三值结果。"""


# 声明式注册表：名字 -> Assessor 实例。代码只提供「名字 -> 实现」，维度/权重在 YAML。
ASSESSORS: Dict[str, Assessor] = {}


def register(name: str, level: str):
    """装饰器：把 assessor 类注册进 ``ASSESSORS``（只带名字 + level）。"""

    def deco(cls):
        cls.name = name
        cls.level = level
        ASSESSORS[name] = cls()
        return cls

    return deco
