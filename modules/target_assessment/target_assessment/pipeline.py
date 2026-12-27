"""靶点复筛编排：读输入 → 建计划/数据源 → gene 一遍 + site 逐位点 → 聚合 → 写产物与 Manifest。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from contracts.runtime import sha256_file, utcnow_iso

from .assessor import ASSESSORS, AssessContext, AssessorResult, SiteInfo
from .datasource import DataSource
from .manifest import build_manifest, build_scores, write_outputs
from .plan import build_assessor_plan, build_sources, load_plan, validate_plan
from .scoring import aggregate

MODULE_NAME = "target_assessment"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _resolve_structure(manifest_path: Path) -> Dict[str, Optional[Path]]:
    """读 structure_modeling manifest，返回 {structure: PDB, scores: scores.json}（相对 manifest 目录）。"""
    m = _load_json(manifest_path)
    base = manifest_path.parent
    outputs = m.get("outputs", {})
    return {
        "structure": base / outputs["structure"] if outputs.get("structure") else None,
        "scores": base / outputs["scores"] if outputs.get("scores") else None,
    }


def _location_lookup(scores_path: Optional[Path]) -> Dict[int, Dict[str, Any]]:
    """从 structure_effect_scores 建 position -> location 映射（供 site 级 SASA 用）。"""
    if not scores_path or not scores_path.exists():
        return {}
    scores = _load_json(scores_path)
    out: Dict[int, Dict[str, Any]] = {}
    for vs in scores.get("variant_scores", []):
        loc = vs.get("location")
        if loc and vs.get("position") is not None:
            out[int(vs["position"])] = loc
    return out


def run(
    input_path: str | Path,
    structure_manifest_path: str | Path,
    output_dir: str | Path,
    plan_path: str | Path,
    sources_dir: str | Path,
) -> Path:
    """执行复筛，返回 manifest.json 路径。"""
    input_path = Path(input_path)
    structure_manifest_path = Path(structure_manifest_path)
    output_dir = Path(output_dir)
    plan_path = Path(plan_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    plan = load_plan(plan_path)
    validate_plan(plan)
    sources = build_sources(plan, sources_dir)
    dims = build_assessor_plan(plan)
    score_threshold = float(plan.get("score_threshold", 0.5))
    coverage_threshold = float(plan.get("coverage_threshold", 0.5))

    prioritized = _load_json(input_path)
    gene_symbol = prioritized.get("gene_symbol", "")
    accession = prioritized.get("uniprot_accession", "")

    struct = _resolve_structure(structure_manifest_path)
    loc_lookup = _location_lookup(struct["scores"])

    # gene 级：按维度分组，同时收集 flat 结果用于综合排序
    gene_ctx = AssessContext(
        gene_symbol=gene_symbol,
        uniprot_accession=accession,
        sources=sources,
        structure_path=str(struct["structure"]) if struct.get("structure") else None,
    )
    gene_by_dim: Dict[str, Dict[str, Any]] = {}
    flat_gene: List[Tuple[str, AssessorResult, float]] = []
    for dim, items in dims.items():
        tuples: List[Tuple[str, AssessorResult, float]] = []
        for name, weight in items:
            a = ASSESSORS[name]
            if a.level != "gene":
                continue
            r = a.assess(gene_ctx)
            tuples.append((name, r, weight))
            flat_gene.append((name, r, weight))
        if tuples:  # 只保留有 gene 级 assessor 的维度（site 专属维度不出现在 gene 输出）
            gene_by_dim[dim] = {
                "assessors": [r.to_dict() for (_, r, _) in tuples],
                "aggregate": aggregate(tuples, coverage_threshold, score_threshold),
            }

    # site 级：收集所有 site assessor（跨维度），对每个入选位点评估
    site_assessors = [
        (name, weight)
        for dim, items in dims.items()
        for name, weight in items
        if ASSESSORS[name].level == "site"
    ]
    ranked = prioritized.get("ranked_variants", [])
    sites: List[Dict[str, Any]] = []
    for v in ranked:
        site = SiteInfo(
            position=v.get("position"),
            wildtype=v.get("wildtype", ""),
            mutant=v.get("mutant", ""),
            structure_path=str(struct["structure"]) if struct.get("structure") else None,
            location=loc_lookup.get(v.get("position")),
        )
        site_ctx = AssessContext(
            gene_symbol=gene_symbol, uniprot_accession=accession, sources=sources, site=site
        )
        tuples = [(name, ASSESSORS[name].assess(site_ctx), weight) for name, weight in site_assessors]
        sites.append(
            {
                "position": site.position,
                "wildtype": site.wildtype,
                "mutant": site.mutant,
                "assessors": [r.to_dict() for (_, r, _) in tuples],
                "aggregate": aggregate(tuples, coverage_threshold, score_threshold),
            }
        )

    composite = aggregate(flat_gene, coverage_threshold, score_threshold)
    ranking = [
        {
            "target": accession,
            "score": composite["score"],
            "confidence": composite["confidence"],
            "coverage": composite["coverage"],
            "verdict": composite["verdict"],
        }
    ]

    sources_list = [
        dict(name=s.name, mode=s.mode, version=s.version, **({"path": s.path} if getattr(s, "path", None) else {}))
        for s in sources.values()
    ]

    inputs_checksum = {
        "prioritized_variants": sha256_file(input_path),
        **{f"structure:{key}": sha256_file(path) for key, path in struct.items() if path and path.is_file()},
        "plan": sha256_file(plan_path),
    }
    for name, s in sources.items():
        p = getattr(s, "path", None)
        if s.mode == "offline" and p and Path(p).exists():
            inputs_checksum[f"source:{name}"] = sha256_file(p)

    parameters = {
        "plan_path": Path(plan_path).name,
        "score_threshold": str(score_threshold),
        "coverage_threshold": str(coverage_threshold),
    }
    metrics = {
        "n_gene_assessors": len(flat_gene),
        "n_site_assessors": len(site_assessors),
        "n_sites": len(ranked),
        "gene_coverage": composite["coverage"],
        "verdict": composite["verdict"],
    }

    scores_data = build_scores(
        gene_symbol=gene_symbol,
        uniprot_accession=accession,
        assessed_at=utcnow_iso(),
        sources=sources_list,
        gene=gene_by_dim,
        sites=sites,
        ranking=ranking,
    )
    manifest = build_manifest(
        inputs_checksum=inputs_checksum,
        parameters=parameters,
        metrics=metrics,
        outputs={"scores": "assessment_scores.json"},
        structure_manifest_path=str(structure_manifest_path),
    )
    _, manifest_path = write_outputs(output_dir, scores_data, manifest)
    return manifest_path
