"""结构建模编排：读输入 → 取结构 → 映射 → 打分 → 写分数产物与 Manifest。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .manifest import build_manifest, build_scores, write_outputs
from .mapper import MappedVariant, map_variants
from .scorer import ScoredVariant, build_scorer
from .structure_source import Structure, resolve_structure

MODULE_NAME = "structure_modeling"


def _load_variant_input(input_path: Path) -> Dict[str, Any]:
    data = json.loads(Path(input_path).read_text(encoding="utf-8"))
    if not data.get("sequence"):
        raise ValueError(f"输入缺少 sequence 字段：{input_path}")
    return data


def run(
    input_path: str | Path,
    output_dir: str | Path,
    structure_source: str = "auto",
    scoring_engine: str = "foldx",
    plddt_threshold: int = 50,
    neighbor_distance: int = 8,
    foldx_binary: str = "foldx",
) -> Path:
    """执行结构建模，返回 manifest.json 路径。"""
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    variant_input = _load_variant_input(input_path)
    accession = variant_input["uniprot_accession"]
    uni_sequence = variant_input["sequence"]
    variants: List[Dict[str, Any]] = variant_input.get("variants", [])

    structure: Structure = resolve_structure(accession, output_dir, structure_source)
    mapped: List[MappedVariant] = map_variants(
        uni_sequence, structure.path, variants, plddt_threshold
    )

    scorer = build_scorer(scoring_engine, binary=foldx_binary, neighbor_distance=neighbor_distance)
    scored: List[ScoredVariant] = scorer.score(structure.path, mapped, output_dir / "foldx")

    parameters = {
        "structure_source": structure.source,
        "structure_id": structure.structure_id,
        "scoring_engine": scoring_engine,
        "engine_version": scorer.engine_version,
        "plddt_threshold": plddt_threshold,
        "neighbor_distance_angstrom": neighbor_distance,
    }
    metrics = {
        "n_variants_total": len(variants),
        "n_variants_scored": sum(1 for s in scored if s.ddg is not None),
        "n_unmapped": sum(1 for m in mapped if not m.covered),
        "n_low_confidence": sum(1 for m in mapped if m.in_disordered_region),
        "n_wildtype_mismatch": sum(1 for m in mapped if m.covered and m.wildtype_match is False),
    }
    outputs = {
        "structure": structure.path.name,
        "scores": "scores.json",
    }

    scores_data = build_scores(structure, scoring_engine, scorer.engine_version, scored)
    manifest = build_manifest(
        input_path=input_path,
        parameters=parameters,
        metrics=metrics,
        outputs=outputs,
    )
    _, manifest_path = write_outputs(output_dir, scores_data, manifest)
    return manifest_path
