"""三值证据聚合：加权分数 + 证据覆盖度 + 结论。

- ``score`` 方向：0..1，越高越适合作为药物靶点。
- ``coverage`` = 非 unknown 的权重和 / 总权重和（衡量「证据是否完整」）。
- ``coverage < coverage_threshold`` -> 整体 ``insufficient_evidence``（而非硬判好坏）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .assessor import AssessorResult, VERDICT_UNKNOWN

_SCORE_FAVORABLE = 0.5  # score >= 此值判 positive


def aggregate(
    results: List[Tuple[str, AssessorResult, float]],
    coverage_threshold: float = 0.5,
    score_threshold: float = _SCORE_FAVORABLE,
) -> Dict[str, Any]:
    """聚合一组 assessor 结果 ``(名字, 结果, 权重)``。

    返回 ``{verdict, score, confidence, coverage}``。
    """
    enabled = [(r, w) for (_, r, w) in results if w > 0]
    total_w = sum(w for (_, w) in enabled)
    if total_w == 0:
        return {"verdict": "insufficient_evidence", "score": None, "confidence": None, "coverage": 0.0}

    known = [(r, w) for (r, w) in enabled if r.verdict != VERDICT_UNKNOWN]
    coverage = sum(w for (_, w) in known) / total_w

    if not known:
        return {"verdict": "insufficient_evidence", "score": None, "confidence": None, "coverage": coverage}

    scored = [(r, w) for (r, w) in known if r.score is not None]
    if scored:
        num = sum(r.score * w * r.confidence for (r, w) in scored)
        den = sum(w * r.confidence for (r, w) in scored)
        score = num / den if den else None
    else:
        score = None

    known_w = sum(w for (_, w) in known)
    confidence = sum(r.confidence * w for (r, w) in known) / known_w

    if score is None or coverage < coverage_threshold:
        verdict = "insufficient_evidence"
    elif score >= score_threshold:
        verdict = "positive"
    else:
        verdict = "negative"

    return {"verdict": verdict, "score": score, "confidence": confidence, "coverage": coverage}
