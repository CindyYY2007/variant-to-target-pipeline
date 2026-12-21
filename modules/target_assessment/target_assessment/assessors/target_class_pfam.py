"""靶点类别评估（gene 级，基于 Pfam 结构域）。

把蛋白的结构域分类为「可成药类 / 结构蛋白等难成药类」。第一版用一小张人工整理的表
（可扩展），未命中的结构域 -> unknown（无覆盖），而非否定。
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

SOURCE = "target_class"

# 结构蛋白/难成药类 -> negative；可成药类 -> positive（人工整理，可扩展；口袋层面由 pocket assessor 用 fpocket 补足）
UNDRUGGABLE_DOMAINS = {
    "PF00038",  # intermediate filament（keratin 等）
    "PF00091",  # tubulin
    "PF01391",  # collagen
}
DRUGGABLE_DOMAINS = {
    # 激酶类（最主要的小分子药物靶点家族）
    "PF00069",  # protein kinase (Pkinase，丝/苏氨酸激酶)
    "PF07714",  # protein tyrosine kinase (Pkinase_Tyr，酪氨酸激酶)
    # 其它经典可成药家族
    "PF00001",  # 7tm_1（GPCR）
    "PF00104",  # Hormone_recep（核受体配体结合域）
    "PF00102",  # Y_phosphatase（蛋白酪氨酸磷酸酶）
    "PF00026",  # Asp（天冬氨酸蛋白酶）
    "PF00089",  # Trypsin（丝氨酸蛋白酶）
}


@register("target_class_pfam", level="gene")
class TargetClassPfam(Assessor):
    def assess(self, ctx: AssessContext) -> AssessorResult:
        src = ctx.sources.get(SOURCE)
        rec = src.fetch(ctx.uniprot_accession) if src else None
        if rec is None:
            return AssessorResult(
                assessor=self.name,
                level=self.level,
                verdict=VERDICT_UNKNOWN,
                score=None,
                confidence=0.0,
                evidence={"reason": "无 Pfam 结构域快照（无覆盖）"},
            )
        domains = set(rec.get("pfam_domains") or [])
        if domains & DRUGGABLE_DOMAINS:
            verdict, score, confidence = VERDICT_POSITIVE, 0.85, 0.8
        elif domains & UNDRUGGABLE_DOMAINS:
            verdict, score, confidence = VERDICT_NEGATIVE, 0.15, 0.8
        else:
            verdict, score, confidence = VERDICT_UNKNOWN, None, 0.0
        return AssessorResult(
            assessor=self.name,
            level=self.level,
            verdict=verdict,
            score=score,
            confidence=confidence,
            evidence={"pfam_domains": sorted(domains)},
            sources=[{"name": SOURCE, "version": src.version}],
        )
