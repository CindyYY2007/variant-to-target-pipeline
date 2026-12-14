"""GTEx 表达广度评估（gene 级）。

广泛表达（breadth 高）-> 脱靶毒性风险 -> negative；组织特异 -> positive；无数据 -> unknown。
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

SOURCE = "gtex_expression"

BROAD_THRESHOLD = 0.5  # 表达广度 > 此值判「广泛」


@register("expression_gtex", level="gene")
class ExpressionGtex(Assessor):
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
                evidence={"reason": "无 GTEx 表达快照（无覆盖）"},
            )
        n = rec.get("n_tissues_expressed")
        total = rec.get("n_tissues_total")
        if not total:
            return AssessorResult(
                assessor=self.name,
                level=self.level,
                verdict=VERDICT_UNKNOWN,
                score=None,
                confidence=0.0,
                evidence={"reason": "快照缺 n_tissues_total"},
            )
        breadth = n / total
        if breadth > BROAD_THRESHOLD:
            verdict, score = VERDICT_NEGATIVE, max(0.0, 1.0 - breadth)
        else:
            verdict, score = VERDICT_POSITIVE, 1.0 - breadth
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=score,
            confidence=0.8,
            evidence={"n_tissues_expressed": n, "n_tissues_total": total, "breadth": breadth},
            sources=[{"name": SOURCE, "version": src.version}],
        )
