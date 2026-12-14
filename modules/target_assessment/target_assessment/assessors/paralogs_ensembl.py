"""Ensembl 旁系同源评估（gene 级）。

大量近源旁系 -> 选择性差、脱靶风险 -> negative；旁系少 -> positive；无数据 -> unknown。
"""

from __future__ import annotations

from ..assessor import (
    AssessContext,
    Assessor,
    AssessorResult,
    register,
    VERDICT_NEGATIVE,
    VERDICT_POSITIVE,
    VERDICT_UNKNOWN,
)

SOURCE = "ensembl_paralogs"


@register("paralogs_ensembl", level="gene")
class ParalogsEnsembl(Assessor):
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
                evidence={"reason": "无旁系同源快照（无覆盖）"},
            )
        n = rec.get("n_paralogs", 0)
        top = rec.get("top_identity", 0.0)
        if n > 5 or top > 0.8:
            verdict, score = VERDICT_NEGATIVE, 0.2
        else:
            verdict, score = VERDICT_POSITIVE, 0.8
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=score,
            confidence=0.8,
            evidence={"n_paralogs": n, "top_identity": top},
            sources=[{"name": SOURCE, "version": src.version}],
        )
