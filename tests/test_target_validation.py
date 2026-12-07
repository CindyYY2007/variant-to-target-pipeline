"""target_validation 初筛模块测试：分类、排序、指标、端到端与契约校验。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from target_validation import pipeline
from target_validation.hotspot import detect_hotspots
from target_validation.screen import (
    build_score_map,
    classify,
    compute_metrics,
    screen,
)

_SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def _score(position, wildtype, mutant, ddg):
    return {
        "position": position,
        "wildtype": wildtype,
        "mutant": mutant,
        "ddg": ddg,
        "ddg_unit": "kcal/mol",
        "confidence": {
            "plddt": 80.0,
            "covered": True,
            "wildtype_match": True,
            "in_disordered_region": False,
        },
    }


def _loc(x, y, z):
    return {"chain": "A", "resnum": 0, "x": x, "y": y, "z": z}


def test_classify():
    assert classify(3.0, 1.5) == "destabilizing"
    assert classify(-3.0, 1.5) == "stabilizing"
    assert classify(0.5, 1.5) == "neutral"
    assert classify(None, 1.5) == "unscored"
    assert classify(1.5, 1.5) == "destabilizing"  # 边界：>= 阈值
    assert classify(-1.5, 1.5) == "stabilizing"  # 边界：<= -阈值


def test_build_score_map_joins_by_triple():
    scores = {"variant_scores": [_score(3, "D", "Y", 2.5)]}
    m = build_score_map(scores)
    assert (3, "D", "Y") in m
    assert m[(3, "D", "Y")]["ddg"] == 2.5


def test_screen_rank_and_class():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G", "feature_id": "VAR_1"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
        {"position": 3, "wildtype": "D", "mutant": "Y"},
        {"position": 4, "wildtype": "E", "mutant": "Q"},  # 无分数 -> unscored
    ]
    scores = {
        "variant_scores": [
            _score(1, "A", "G", 3.0),
            _score(2, "C", "T", -2.5),
            _score(3, "D", "Y", 0.3),
        ]
    }
    ranked = screen(variants, scores, 1.5, "both")
    # 排序：去稳定(3.0) → 过稳定(-2.5) → 中性(0.3) → 无分数
    assert [r.position for r in ranked] == [1, 2, 3, 4]
    assert [r.impact_class for r in ranked] == ["destabilizing", "stabilizing", "neutral", "unscored"]
    assert [r.rank for r in ranked] == [1, 2, 3, 4]
    assert ranked[0].ddg == 3.0
    assert ranked[3].ddg is None


def test_compute_metrics_both():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
        {"position": 3, "wildtype": "D", "mutant": "Y"},
        {"position": 4, "wildtype": "E", "mutant": "Q"},
    ]
    scores = {"variant_scores": [_score(1, "A", "G", 3.0), _score(2, "C", "T", -2.5), _score(3, "D", "Y", 0.3)]}
    ranked = screen(variants, scores, 1.5, "both")
    m = compute_metrics(ranked, "both")
    assert m["n_variants_total"] == 4
    assert m["n_scored"] == 3
    assert m["n_selected"] == 2  # destabilizing + stabilizing
    assert m["n_destabilizing"] == 1
    assert m["n_stabilizing"] == 1
    assert m["n_neutral"] == 1
    assert m["n_unscored"] == 1


def test_compute_metrics_destabilizing_only():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
    ]
    scores = {"variant_scores": [_score(1, "A", "G", 3.0), _score(2, "C", "T", -2.5)]}
    ranked = screen(variants, scores, 1.5, "destabilizing")
    m = compute_metrics(ranked, "destabilizing")
    assert m["n_selected"] == 1  # 只选去稳定，过稳定不计入
    assert m["n_stabilizing"] == 1


# --- 热点检测 ---


def test_detect_hotspots_clusters_nearby_variants():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
        {"position": 3, "wildtype": "D", "mutant": "Y"},
        {"position": 100, "wildtype": "E", "mutant": "Q"},
    ]
    scores = {
        "variant_scores": [
            {**_score(1, "A", "G", 3.0), "location": _loc(0, 0, 0)},
            {**_score(2, "C", "T", 2.5), "location": _loc(1, 0, 0)},
            {**_score(3, "D", "Y", 2.0), "location": _loc(2, 0, 0)},
            {**_score(100, "E", "Q", 2.8), "location": _loc(50, 50, 50)},
        ]
    }
    ranked = screen(variants, scores, 1.5, "both")
    hotspots = detect_hotspots(ranked, 12)
    assert len(hotspots) == 1
    h = hotspots[0]
    assert h.positions == [1, 2, 3]
    assert h.variant_count == 3
    assert h.max_ddg == 3.0
    assert abs(h.mean_ddg - 2.5) < 1e-9


def test_detect_hotspots_no_cluster_when_far_apart():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
    ]
    scores = {
        "variant_scores": [
            {**_score(1, "A", "G", 3.0), "location": _loc(0, 0, 0)},
            {**_score(2, "C", "T", 2.5), "location": _loc(50, 50, 50)},
        ]
    }
    ranked = screen(variants, scores, 1.5, "both")
    assert detect_hotspots(ranked, 12) == []


def test_detect_hotspots_skips_missing_location():
    variants = [
        {"position": 1, "wildtype": "A", "mutant": "G"},
        {"position": 2, "wildtype": "C", "mutant": "T"},
    ]
    scores = {
        "variant_scores": [
            {**_score(1, "A", "G", 3.0), "location": _loc(0, 0, 0)},
            _score(2, "C", "T", 2.5),  # 无 location
        ]
    }
    ranked = screen(variants, scores, 1.5, "both")
    assert detect_hotspots(ranked, 12) == []  # 只有一个有坐标，成不了簇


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


def test_pipeline_end_to_end(tmp_path):
    variant_input = tmp_path / "variant_input.json"
    variant_input.write_text(
        json.dumps(
            {
                "gene_symbol": "KRT14",
                "uniprot_accession": "P02533",
                "variants": [
                    {"position": 3, "wildtype": "D", "mutant": "Y", "feature_id": "VAR_1", "hgvs_protein": "p.Asp3Tyr"},
                    {"position": 5, "wildtype": "F", "mutant": "S"},
                ],
            }
        ),
        encoding="utf-8",
    )
    scores = tmp_path / "scores.json"
    scores.write_text(
        json.dumps(
            {
                "structure_id": "P02533",
                "structure_source": "alphafold_db",
                "engine": "foldx",
                "engine_version": "5.0",
                "variant_scores": [
                    _score(3, "D", "Y", 3.2),
                    _score(5, "F", "S", 0.1),
                ],
            }
        ),
        encoding="utf-8",
    )

    manifest_path = pipeline.run(
        input_path=variant_input,
        scores_path=scores,
        output_dir=tmp_path / "out",
        ddg_threshold="1.5",
        impact_direction="both",
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ranked = json.loads((tmp_path / "out" / "prioritized_variants.json").read_text(encoding="utf-8"))

    assert manifest["module_name"] == "target_validation"
    assert manifest["metrics"]["n_variants_total"] == 2
    assert manifest["metrics"]["n_selected"] == 1
    assert ranked["ranked_variants"][0]["position"] == 3
    assert ranked["ranked_variants"][0]["impact_class"] == "destabilizing"

    _validate_against_schema(manifest, "target_output.schema.json")
    _validate_against_schema(ranked, "prioritized_variants.schema.json")


def test_pipeline_missing_scores_raises(tmp_path):
    variant_input = tmp_path / "variant_input.json"
    variant_input.write_text('{"gene_symbol": "G", "variants": []}', encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        pipeline.run(
            input_path=variant_input,
            scores_path=tmp_path / "nonexistent_scores.json",
            output_dir=tmp_path / "out",
        )
