"""target_assessment 复筛模块测试：注册表、三值聚合、计划绑定、assessor 规则与端到端。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

import target_assessment  # noqa: F401 - 触发 assessor 自动注册
from target_assessment import pipeline
from target_assessment.assessor import ASSESSORS, AssessContext
from target_assessment.assessors.target_class_pfam import TargetClassPfam
from target_assessment.plan import build_assessor_plan
from target_assessment.scoring import aggregate

_SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def _res(verdict, score=None, confidence=0.8, assessor="a"):
    from target_assessment.assessor import AssessorResult

    return AssessorResult(assessor=assessor, level="gene", verdict=verdict, score=score, confidence=confidence)


def _validate_against_schema(instance, schema_name):
    import referencing
    from jsonschema import Draft7Validator
    from referencing.jsonschema import DRAFT7

    registry = referencing.Registry()
    for p in _SCHEMA_DIR.glob("*.json"):
        data = json.loads(p.read_text(encoding="utf-8"))
        registry = registry.with_resource(p.name, DRAFT7.create_resource(data))
    schema = json.loads((_SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    Draft7Validator(schema, registry=registry).validate(instance)


# --- 注册表 ---


def test_registry_has_seven_assessors():
    assert set(ASSESSORS) == {
        "druggability_ttd",
        "target_class_pfam",
        "essentiality_depmap",
        "expression_gtex",
        "paralogs_ensembl",
        "sasa",
        "pocket",
    }
    assert sum(1 for a in ASSESSORS.values() if a.level == "gene") == 6
    assert sum(1 for a in ASSESSORS.values() if a.level == "site") == 1


# --- 三值聚合 ---


def test_aggregate_unknown_reduces_coverage():
    # 2 个 assessor，1 个 positive 1 个 unknown -> coverage 0.5，恰好不算 insufficient
    results = [("a", _res("positive", 0.9), 1.0), ("b", _res("unknown", None, 0.0), 1.0)]
    agg = aggregate(results, coverage_threshold=0.5)
    assert agg["coverage"] == 0.5
    assert agg["verdict"] == "positive"


def test_aggregate_low_coverage_is_insufficient():
    # 只有 1/5 有数据 -> coverage 0.2 -> insufficient_evidence
    results = [
        ("a", _res("negative", 0.1), 1.0),
        ("b", _res("unknown", None, 0.0), 1.0),
        ("c", _res("unknown", None, 0.0), 1.0),
        ("d", _res("unknown", None, 0.0), 1.0),
        ("e", _res("unknown", None, 0.0), 1.0),
    ]
    agg = aggregate(results, coverage_threshold=0.5)
    assert agg["verdict"] == "insufficient_evidence"
    assert agg["coverage"] == 0.2


def test_aggregate_all_positive():
    results = [("a", _res("positive", 0.8), 1.0), ("b", _res("positive", 0.9), 1.0)]
    agg = aggregate(results, coverage_threshold=0.5)
    assert agg["verdict"] == "positive"
    assert agg["coverage"] == 1.0


def test_aggregate_weight_zero_is_disabled():
    results = [("a", _res("negative", 0.1), 1.0), ("b", _res("positive", 0.9), 0.0)]
    agg = aggregate(results, coverage_threshold=0.5)
    assert agg["verdict"] == "negative"  # b 权重 0，忽略
    assert agg["coverage"] == 1.0


# --- 计划绑定 ---


def test_build_assessor_plan_binds_names():
    plan = {
        "dimensions": {"druggability": [{"assessor": "druggability_ttd", "weight": 1.0}]}
    }
    dims = build_assessor_plan(plan)
    assert dims == {"druggability": [("druggability_ttd", 1.0)]}


def test_build_assessor_plan_typo_raises():
    plan = {"dimensions": {"x": [{"assessor": "not_exist", "weight": 1.0}]}}
    with pytest.raises(KeyError, match="not_exist"):
        build_assessor_plan(plan)


# --- assessor 规则 ---


def test_target_class_negative_for_structural_domain():
    src = type("S", (), {"fetch": lambda self, k: {"pfam_domains": ["PF00038"]}, "version": "v1"})()
    ctx = AssessContext(gene_symbol="KRT14", uniprot_accession="P02533", sources={"target_class": src})
    r = TargetClassPfam().assess(ctx)
    assert r.verdict == "negative"
    assert r.score == 0.15


def test_target_class_unknown_without_snapshot():
    src = type("S", (), {"fetch": lambda self, k: None, "version": ""})()
    ctx = AssessContext(gene_symbol="KRT14", uniprot_accession="P02533", sources={"target_class": src})
    r = TargetClassPfam().assess(ctx)
    assert r.verdict == "unknown"
    assert r.score is None


# --- 端到端 ---


def _write_fixtures(tmp_path: Path, plan: dict):
    """写 prioritized_variants + structure manifest + scores + 快照，返回各路径。"""
    (tmp_path / "sources").mkdir(exist_ok=True)
    (tmp_path / "structure").mkdir(exist_ok=True)

    prioritized = {
        "gene_symbol": "KRT14",
        "uniprot_accession": "P02533",
        "ddg_threshold": "1.5",
        "impact_direction": "both",
        "ranked_variants": [
            {"position": 116, "wildtype": "K", "mutant": "N", "impact_class": "destabilizing", "rank": 1}
        ],
        "hotspots": [],
    }
    pv = tmp_path / "prioritized_variants.json"
    pv.write_text(json.dumps(prioritized), encoding="utf-8")

    manifest = tmp_path / "structure" / "manifest.json"
    manifest.write_text(
        json.dumps({"module_name": "structure_modeling", "outputs": {"structure": "WT.pdb", "scores": "scores.json"}}),
        encoding="utf-8",
    )
    scores = tmp_path / "structure" / "scores.json"
    scores.write_text(
        json.dumps(
            {
                "structure_id": "P02533",
                "structure_source": "alphafold_db",
                "engine": "foldx",
                "engine_version": "5",
                "variant_scores": [
                    {
                        "position": 116, "wildtype": "K", "mutant": "N", "ddg": 2.5, "ddg_unit": "kcal/mol",
                        "confidence": {"covered": True, "wildtype_match": True, "in_disordered_region": False},
                        "location": {"chain": "A", "resnum": 116, "x": 0.0, "y": 0.0, "z": 0.0},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    snapshot = tmp_path / "sources" / "target_class.json"
    snapshot.write_text(json.dumps({"P02533": {"pfam_domains": ["PF00038"]}}), encoding="utf-8")

    plan_path = tmp_path / "plan.yaml"
    plan_path.write_text(yaml.safe_dump(plan), encoding="utf-8")

    return pv, manifest, plan_path, tmp_path / "sources"


def test_pipeline_end_to_end(tmp_path):
    plan = {
        "coverage_threshold": 0.5,
        "dimensions": {
            "druggability": [{"assessor": "target_class_pfam", "weight": 1.0}],
            "specificity": [{"assessor": "sasa", "weight": 1.0}],
        },
        "sources": {
            "target_class": {"mode": "offline", "path": "target_class.json", "version": "v1"},
        },
    }
    pv, manifest, plan_path, sources_dir = _write_fixtures(tmp_path, plan)

    out = pipeline.run(
        input_path=pv,
        structure_manifest_path=manifest,
        output_dir=tmp_path / "out",
        plan_path=plan_path,
        sources_dir=sources_dir,
    )

    scores = json.loads((tmp_path / "out" / "assessment_scores.json").read_text(encoding="utf-8"))
    man = json.loads(out.read_text(encoding="utf-8"))

    # target_class_pfam 是唯一 gene 级 assessor -> negative，coverage 1.0 -> negative
    assert man["module_name"] == "target_assessment"
    assert man["metrics"]["n_gene_assessors"] == 1
    assert man["metrics"]["verdict"] == "negative"
    assert scores["gene"]["druggability"]["aggregate"]["verdict"] == "negative"
    assert scores["ranking"][0]["target"] == "P02533"
    # site 级 sasa 无 PDB -> unknown，coverage 0 -> insufficient
    assert scores["sites"][0]["aggregate"]["verdict"] == "insufficient_evidence"

    _validate_against_schema(scores, "target_assessment_scores.schema.json")
    _validate_against_schema(man, "target_assessment_output.schema.json")
