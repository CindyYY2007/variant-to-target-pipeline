"""webapp 报告解读（report.interpret）测试。"""

from webapp.report import interpret


def _assessor(name, verdict, score, evidence=None):
    return {
        "assessor": name,
        "level": "gene",
        "verdict": verdict,
        "score": score,
        "confidence": 0.8,
        "evidence": evidence or {},
        "sources": [],
    }


def _scores(gene, verdict, coverage, dims):
    return {
        "gene_symbol": gene,
        "uniprot_accession": "P00000",
        "assessed_at": "2026-01-01T00:00:00+00:00",
        "sources": [],
        "gene": dims,
        "sites": [],
        "ranking": [
            {"target": "P00000", "score": 0.5, "confidence": 0.8, "coverage": coverage, "verdict": verdict}
        ],
    }


def test_interpret_druggable_gene():
    dims = {
        "druggability": {
            "assessors": [
                _assessor("druggability_ttd", "positive", 0.9, {"highest_status": "approved"}),
                _assessor("target_class_pfam", "positive", 0.85, {"pfam_domains": ["PF07714"]}),
                _assessor("pocket", "positive", 0.54, {"max_drug_score": 0.5375}),
            ],
            "aggregate": {"verdict": "positive", "score": 0.8, "confidence": 0.8, "coverage": 1.0},
        },
        "safety": {
            "assessors": [
                _assessor("essentiality_depmap", "positive", 0.85, {}),
                _assessor("expression_gtex", "negative", 0.35, {"n_tissues_expressed": 29, "n_tissues_total": 60}),
                _assessor("paralogs_ensembl", "negative", 0.2, {"n_paralogs": 53, "top_identity": 0.52}),
            ],
            "aggregate": {"verdict": "positive", "score": 0.55, "confidence": 0.8, "coverage": 1.0},
        },
    }
    r = interpret(_scores("EGFR", "positive", 0.83, dims))
    assert r["gene"] == "EGFR"
    assert r["verdict"] == "positive"
    assert r["coverage_label"] == "证据完整"
    assert len(r["dimensions"]) == 2
    assert r["dimensions"][0]["name"] == "可成药性"
    assert len(r["dimensions"][0]["evidences"]) == 3
    # 两个 negative（expression + paralogs）→ 2 条 caveats
    assert len(r["caveats"]) == 2
    # TTD positive → 方向为「药物优化 / 重定位」
    assert r["direction"]["label"] == "药物优化 / 重定位"


def test_interpret_structural_protein():
    dims = {
        "druggability": {
            "assessors": [
                _assessor("druggability_ttd", "unknown", None),
                _assessor("target_class_pfam", "negative", 0.15, {"pfam_domains": ["PF00038"]}),
                _assessor("pocket", "unknown", None, {"reason": "无结构文件"}),
            ],
            "aggregate": {"verdict": "insufficient_evidence", "score": 0.15, "confidence": 0.8, "coverage": 0.44},
        },
    }
    r = interpret(_scores("KRT14", "insufficient_evidence", 0.3, dims))
    assert r["verdict"] == "insufficient_evidence"
    assert r["coverage_label"] == "证据不足"
    assert len(r["caveats"]) == 1


def test_interpret_none():
    assert interpret(None) is None
