"""组装评估分数数据产物与 Manifest，并原子写盘（复用 ``contracts.runtime``）。"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List

from contracts.runtime import compute_input_hash, utcnow_iso, write_json_atomic

from . import __version__

MODULE_NAME = "target_assessment"
SCHEMA_VERSION = "1.0.0"


def build_scores(
    *,
    gene_symbol: str,
    uniprot_accession: str,
    assessed_at: str,
    sources: List[Dict[str, Any]],
    gene: Dict[str, Any],
    sites: List[Dict[str, Any]],
    ranking: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """构建 ``target_assessment_scores`` 数据产物。"""
    return {
        "gene_symbol": gene_symbol,
        "uniprot_accession": uniprot_accession,
        "assessed_at": assessed_at,
        "sources": sources,
        "gene": gene,
        "sites": sites,
        "ranking": ranking,
    }


def build_manifest(
    *,
    inputs_checksum: Dict[str, str],
    parameters: Dict[str, Any],
    metrics: Dict[str, Any],
    outputs: Dict[str, str],
    structure_manifest_path: str,
) -> Dict[str, Any]:
    """构建 ``target_assessment_output`` Manifest。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "module_name": MODULE_NAME,
        "module_version": __version__,
        "run_id": str(uuid.uuid4()),
        "created_at_utc": utcnow_iso(),
        "input_hash": compute_input_hash(inputs_checksum, parameters, __version__),
        "inputs_checksum": inputs_checksum,
        "input_manifests": {"structure": structure_manifest_path},
        "outputs": outputs,
        "parameters": parameters,
        "metrics": metrics,
    }


def write_outputs(
    output_dir: Path, scores: Dict[str, Any], manifest: Dict[str, Any]
) -> tuple[Path, Path]:
    """原子写 ``assessment_scores.json`` 与 ``manifest.json``。"""
    scores_path = output_dir / "assessment_scores.json"
    manifest_path = output_dir / "manifest.json"
    write_json_atomic(scores_path, scores)
    write_json_atomic(manifest_path, manifest)
    return scores_path, manifest_path
