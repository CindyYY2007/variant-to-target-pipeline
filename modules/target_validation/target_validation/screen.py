"""初筛核心逻辑：join 变异与 ΔΔG 分数 → 分类 → 排序。

纯逻辑、无 IO，便于单测。分类只依赖 ΔΔG 符号与阈值；「是否入选」是独立概念：
- ``destabilizing`` 恒入选；
- ``stabilizing`` 仅在 ``impact_direction == "both"`` 时入选。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

_CLASS_ORDER = {"destabilizing": 0, "stabilizing": 1, "neutral": 2, "unscored": 3}


@dataclass
class RankedVariant:
    position: int
    wildtype: str
    mutant: str
    feature_id: Optional[str]
    hgvs_protein: Optional[str]
    ddg: Optional[float]
    ddg_unit: str
    impact_class: str  # destabilizing / stabilizing / neutral / unscored
    rank: int
    confidence: Dict[str, Any]
    location: Optional[Dict[str, Any]] = None  # {chain, resnum, x, y, z}


def classify(ddg: Optional[float], threshold: float) -> str:
    """按 ΔΔG 与阈值分类（不依赖方向）。"""
    if ddg is None:
        return "unscored"
    if ddg >= threshold:
        return "destabilizing"
    if ddg <= -threshold:
        return "stabilizing"
    return "neutral"


def _join_key(v: Dict[str, Any]) -> tuple:
    return (int(v.get("position", 0)), v.get("wildtype") or "", v.get("mutant") or "")


def _default_confidence() -> Dict[str, Any]:
    return {
        "plddt": None,
        "covered": False,
        "wildtype_match": None,
        "in_disordered_region": False,
    }


def build_score_map(scores: Optional[Dict[str, Any]]) -> Dict[tuple, Dict[str, Any]]:
    """把 scores 的 variant_scores 列表转成 {(position, wildtype, mutant): score}。"""
    result: Dict[tuple, Dict[str, Any]] = {}
    if not scores:
        return result
    for s in scores.get("variant_scores", []):
        result[_join_key(s)] = s
    return result


def screen(
    variants: Sequence[Dict[str, Any]],
    scores: Optional[Dict[str, Any]],
    threshold: float,
    impact_direction: str,
) -> List[RankedVariant]:
    """join + 分类 + 排序，返回排名后的 :class:`RankedVariant` 列表。"""
    score_map = build_score_map(scores)
    ranked: List[RankedVariant] = []
    for v in variants:
        s = score_map.get(_join_key(v))
        ddg = s.get("ddg") if s else None
        ranked.append(
            RankedVariant(
                position=int(v.get("position", 0)),
                wildtype=v.get("wildtype") or "",
                mutant=v.get("mutant") or "",
                feature_id=v.get("feature_id"),
                hgvs_protein=v.get("hgvs_protein"),
                ddg=ddg,
                ddg_unit=(s or {}).get("ddg_unit") or "kcal/mol",
                impact_class=classify(ddg, threshold),
                rank=0,
                confidence=(s or {}).get("confidence", _default_confidence()),
                location=(s or {}).get("location"),
            )
        )

    def _sort_key(r: RankedVariant) -> tuple:
        return (
            _CLASS_ORDER[r.impact_class],
            -(abs(r.ddg) if r.ddg is not None else 0.0),
            r.position,
        )

    ranked.sort(key=_sort_key)
    for i, r in enumerate(ranked, start=1):
        r.rank = i
    return ranked


def compute_metrics(
    ranked: Sequence[RankedVariant], impact_direction: str
) -> Dict[str, int]:
    """统计各分类数量与入选数量。"""
    n_destabilizing = sum(1 for r in ranked if r.impact_class == "destabilizing")
    n_stabilizing = sum(1 for r in ranked if r.impact_class == "stabilizing")
    n_neutral = sum(1 for r in ranked if r.impact_class == "neutral")
    n_unscored = sum(1 for r in ranked if r.impact_class == "unscored")
    n_scored = len(ranked) - n_unscored
    selected = n_destabilizing + (n_stabilizing if impact_direction == "both" else 0)
    return {
        "n_variants_total": len(ranked),
        "n_scored": n_scored,
        "n_selected": selected,
        "n_destabilizing": n_destabilizing,
        "n_stabilizing": n_stabilizing,
        "n_neutral": n_neutral,
        "n_unscored": n_unscored,
    }
