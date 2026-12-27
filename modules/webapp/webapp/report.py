"""把 target_assessment 的 assessment_scores 解读成人类可读的报告。

每个评估角度的原始分数（positive/negative/unknown + score + confidence）在这里
被翻译成自然的成段文字，供前端「置顶报告」直接渲染。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# 维度名映射
_DIMENSION_NAME = {"druggability": "可成药性", "safety": "安全性", "specificity": "特异性"}

# 各维度的「结论句」模板（按维度 + verdict）
_DIMENSION_CONCLUSION = {
    "druggability": {
        "positive": "具备较好的可成药性",
        "negative": "可成药性较低",
        "insufficient_evidence": "可成药性证据不足",
    },
    "safety": {
        "positive": "安全性总体有利",
        "negative": "存在安全性风险",
        "insufficient_evidence": "安全性证据不足",
    },
    "specificity": {
        "positive": "特异性较好",
        "negative": "特异性较差",
        "insufficient_evidence": "特异性证据不足",
    },
}

# 综合评级的人话
_VERDICT_LABEL = {
    "positive": "现有计算证据偏向有利",
    "negative": "现有计算证据偏向不利",
    "insufficient_evidence": "证据不足，结论需谨慎",
}


def _ttd(a: Dict[str, Any]) -> str:
    if a.get("verdict") == "positive":
        status = (a.get("evidence") or {}).get("highest_status", "")
        return f"已被 TTD 收录为药物靶点（最高状态 {status}）" if status else "已被 TTD 收录为药物靶点"
    return "不在 TTD 药物靶点库中，无已知药物记录"


def _target_class(a: Dict[str, Any]) -> str:
    domains = (a.get("evidence") or {}).get("pfam_domains") or []
    ds = "、".join(domains)
    if a.get("verdict") == "positive":
        return f"属于可成药蛋白家族（含 {ds} 结构域）"
    if a.get("verdict") == "negative":
        return f"属于结构蛋白/难成药家族（含 {ds} 结构域）"
    return "无结构域分类数据"


def _pocket(a: Dict[str, Any]) -> str:
    ev = a.get("evidence") or {}
    if a.get("verdict") == "positive":
        return f"结构上检出了可成药口袋（drug_score {ev.get('max_drug_score')}）"
    if a.get("verdict") == "negative":
        return "未检出可成药口袋"
    return f"未做口袋检测（{ev.get('reason', '无结构')}）"


def _essentiality(a: Dict[str, Any]) -> str:
    if a.get("verdict") == "positive":
        return "非必需基因，抑制它不会直接危及细胞存活"
    if a.get("verdict") == "negative":
        return "必需基因，抑制它可能带来安全风险"
    return "无必需性数据"


def _expression(a: Dict[str, Any]) -> str:
    ev = a.get("evidence") or {}
    n, total = ev.get("n_tissues_expressed"), ev.get("n_tissues_total")
    if a.get("verdict") == "positive":
        return f"表达较局限（{n}/{total} 个组织中检出），脱靶毒性风险较低"
    if a.get("verdict") == "negative":
        return f"表达较广（{n}/{total} 个组织中检出），存在脱靶毒性风险"
    return "无表达数据"


def _paralogs(a: Dict[str, Any]) -> str:
    ev = a.get("evidence") or {}
    n = ev.get("n_paralogs")
    top = ev.get("top_identity")
    if a.get("verdict") == "positive":
        return f"旁系同源较少（{n} 个），选择性较好"
    if a.get("verdict") == "negative":
        return f"旁系同源较多（{n} 个，最高一致性 {round(top, 2)}），选择性较差"
    return "无旁系同源数据"


_SENTENCE = {
    "druggability_ttd": _ttd,
    "target_class_pfam": _target_class,
    "pocket": _pocket,
    "essentiality_depmap": _essentiality,
    "expression_gtex": _expression,
    "paralogs_ensembl": _paralogs,
}


def _drug_direction(druggability_dim: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """基于可成药性维度的子信号，给出「下一步成药方向」建议。"""
    assessors = {a.get("assessor"): a for a in (druggability_dim or {}).get("assessors", [])}
    ttd = assessors.get("druggability_ttd", {})
    cls = assessors.get("target_class_pfam", {})
    pocket = assessors.get("pocket", {})

    if ttd.get("verdict") == "positive":
        return {
            "label": "药物优化 / 重定位",
            "detail": "该靶点已有药物记录，成药方向是药物优化或新适应症重定位。",
        }
    if cls.get("verdict") == "positive":
        return {
            "label": "小分子抑制剂 / 调节剂",
            "detail": "属于可成药蛋白家族，可开发小分子抑制剂或调节剂。",
        }
    if pocket.get("verdict") == "positive":
        return {
            "label": "小分子",
            "detail": "结构上检出了可成药口袋，可考虑小分子，但建议先确认蛋白类别。",
        }
    if cls.get("verdict") == "negative":
        return {
            "label": "PROTAC / 反义 / 基因治疗",
            "detail": "属于结构蛋白或难成药家族，经典小分子难以成药，可考虑 PROTAC（靶向蛋白降解）、反义寡核苷酸或基因治疗等替代模态。",
        }
    return {
        "label": "待定",
        "detail": "证据不足，建议先补齐结构、口袋、表达等数据，再判断成药方向。",
    }


def interpret(scores: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """把 assessment_scores 解读成报告；输入为 None 时返回 None。"""
    if not scores:
        return None

    gene = scores.get("gene_symbol", "该基因")
    ranking = (scores.get("ranking") or [{}])[0]
    verdict = ranking.get("verdict", "insufficient_evidence")
    coverage = ranking.get("coverage", 0.0) or 0.0

    gene_map = scores.get("gene") or {}
    druggability_dim = gene_map.get("druggability")

    dimensions: List[Dict[str, Any]] = []
    caveats: List[str] = []
    for dim_key, dim_info in gene_map.items():
        assessors = dim_info.get("assessors", [])
        agg = dim_info.get("aggregate", {})
        dim_verdict = agg.get("verdict", "insufficient_evidence")
        conclusion = _DIMENSION_CONCLUSION.get(dim_key, {}).get(dim_verdict, "证据不足")

        evidences: List[str] = []
        for a in assessors:
            gen = _SENTENCE.get(a.get("assessor"))
            if not gen:
                continue
            sentence = gen(a)
            evidences.append(sentence)
            if a.get("verdict") == "negative":
                caveats.append(sentence)

        dimensions.append(
            {
                "name": _DIMENSION_NAME.get(dim_key, dim_key),
                "verdict": dim_verdict,
                "conclusion": conclusion,
                "evidences": evidences,
            }
        )

    coverage_label = (
        "证据完整" if coverage >= 0.8 else ("证据基本完整" if coverage >= 0.5 else "证据不足")
    )

    return {
        "gene": gene,
        "verdict": verdict,
        "verdict_label": _VERDICT_LABEL.get(verdict, verdict),
        "coverage": coverage,
        "coverage_label": coverage_label,
        "dimensions": dimensions,
        "direction": None if verdict == "insufficient_evidence" else _drug_direction(druggability_dim),
        "score": ranking.get("score"),
        "confidence": ranking.get("confidence"),
        "missing": [a["assessor"] for group in gene_map.values() for a in group.get("assessors", []) if a.get("verdict") == "unknown"],
        "caveats": caveats,
    }
