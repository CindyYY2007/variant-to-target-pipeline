"""TTD 可成药性评估（gene 级）。

TTD 是「肯定型」来源：在 TTD 中 => 已知靶点（positive）；不在 TTD => 无覆盖（unknown），
而非「不可成药」（negative 需来自其它能给出否定结论的角度，如靶点类别）。
"""

from __future__ import annotations

from ..assessor import (
    AssessContext,
    Assessor,
    AssessorResult,
    register,
    VERDICT_POSITIVE,
    VERDICT_UNKNOWN,
)

SOURCE = "ttd"

# 最高药物状态 -> 分数（越高越可成药）
_STATUS_SCORE = {
    "approved": 0.9,
    "clinical": 0.85,
    "preclinical": 0.6,
    "target_only": 0.5,
}


@register("druggability_ttd", level="gene")
class TtdDruggability(Assessor):
    def assess(self, ctx: AssessContext) -> AssessorResult:
        src = ctx.sources.get(SOURCE)
        rec = src.fetch(ctx.gene_symbol) if src else None
        if rec is None:
            return AssessorResult(
                assessor=self.name,
                level=self.level,
                verdict=VERDICT_UNKNOWN,
                score=None,
                confidence=0.0,
                evidence={"reason": "未在 TTD 快照中找到该基因（无覆盖）"},
            )
        status = rec.get("highest_status", "target_only")
        score = _STATUS_SCORE.get(status, 0.5)
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=VERDICT_POSITIVE,
            score=score,
            confidence=0.9,
            evidence={"highest_status": status, "n_drugs": rec.get("n_drugs")},
            sources=[{"name": SOURCE, "version": src.version, "accession": str(rec.get("target_id", ""))}],
        )
