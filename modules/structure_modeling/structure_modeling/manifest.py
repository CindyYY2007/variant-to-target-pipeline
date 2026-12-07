"""组装 Manifest 与分数产物，并原子写盘（复用 ``contracts.runtime``）。"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Sequence

from contracts.runtime import (
    compute_input_hash,
    sha256_file,
    utcnow_iso,
    write_json_atomic,
)

from . import __version__
from .scorer import ScoredVariant
from .structure_source import Structure

MODULE_NAME = "structure_modeling"
SCHEMA_VERSION = "1.0.0"


def build_scores(structure: Structure, engine: str, engine_version: str, scored: Sequence[ScoredVariant]) -> Dict[str, Any]:
    """构建 ``structure_effect_scores`` 数据产物（非 Manifest）。"""
    variant_scores: List[Dict[str, Any]] = []
    for s in scored:
        rec: Dict[str, Any] = {
            "position": s.position,
            "wildtype": s.wildtype,
            "mutant": s.mutant,
            "ddg": s.ddg,
            "ddg_unit": s.ddg_unit,
            "confidence": s.confidence,
        }
        if s.feature_id is not None:
            rec["feature_id"] = s.feature_id
        if s.hgvs_protein is not None:
            rec["hgvs_protein"] = s.hgvs_protein
        if s.location is not None:
            rec["location"] = s.location
        variant_scores.append(rec)
    return {
        "structure_id": structure.structure_id,
        "structure_source": structure.source,
        "engine": engine,
        "engine_version": engine_version,
        "variant_scores": variant_scores,
    }


def build_manifest(
    *,
    input_path: Path,
    parameters: Dict[str, Any],
    metrics: Dict[str, Any],
    outputs: Dict[str, str],
) -> Dict[str, Any]:
    """构建 ``structure_modeling_output`` Manifest。``outputs`` 值为相对 manifest 目录的相对路径。"""
    inputs_checksum = {"variant_input": sha256_file(input_path)}
    return {
        "schema_version": SCHEMA_VERSION,
        "module_name": MODULE_NAME,
        "module_version": __version__,
        "run_id": str(uuid.uuid4()),
        "created_at_utc": utcnow_iso(),
        "input_hash": compute_input_hash(inputs_checksum, parameters, __version__),
        "inputs_checksum": inputs_checksum,
        "input_manifests": {},  # 输入是种子输入（variant_input.json），非 Manifest
        "outputs": outputs,
        "parameters": parameters,
        "metrics": metrics,
    }


def write_outputs(
    output_dir: Path, scores: Dict[str, Any], manifest: Dict[str, Any]
) -> tuple[Path, Path]:
    """原子写 ``scores.json`` 与 ``manifest.json``，返回两个路径。"""
    scores_path = output_dir / "scores.json"
    manifest_path = output_dir / "manifest.json"
    write_json_atomic(scores_path, scores)
    write_json_atomic(manifest_path, manifest)
    return scores_path, manifest_path
