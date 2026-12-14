"""DepMap 必需性评估（gene 级）。

必需基因作为药物靶点有安全性风险 -> negative；非必需 -> positive；无数据 -> unknown。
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

SOURCE = "depmap_essentiality"


@register("essentiality_depmap", level="gene")
class EssentialityDepmap(Assessor):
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
                evidence={"reason": "无 DepMap 必需性快照（无覆盖）"},
            )
        essentiality = rec.get("essentiality", "nonessential")
        if essentiality in ("essential", "common_essential"):
            verdict, score = VERDICT_NEGATIVE, 0.15
        else:
            verdict, score = VERDICT_POSITIVE, 0.85
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=score,
            confidence=0.9,
            evidence={"essentiality": essentiality},
            sources=[{"name": SOURCE, "version": src.version}],
        )
