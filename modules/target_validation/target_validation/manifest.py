"""组装 Manifest 与排序清单，并原子写盘（复用 ``contracts.runtime``）。"""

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
from .hotspot import Hotspot
from .screen import RankedVariant

MODULE_NAME = "target_validation"
SCHEMA_VERSION = "1.0.0"


def build_ranked(
    *,
    gene_symbol: str,
    uniprot_accession: str,
    ddg_threshold: str,
    impact_direction: str,
    ranked: Sequence[RankedVariant],
    hotspots: Sequence[Hotspot],
) -> Dict[str, Any]:
    """构建 ``prioritized_variants`` 数据产物（含排名清单与空间热点）。"""
    variants: List[Dict[str, Any]] = []
    for r in ranked:
        rec: Dict[str, Any] = {
            "position": r.position,
            "wildtype": r.wildtype,
            "mutant": r.mutant,
            "ddg": r.ddg,
            "ddg_unit": r.ddg_unit,
            "impact_class": r.impact_class,
            "rank": r.rank,
            "confidence": r.confidence,
        }
        if r.feature_id is not None:
            rec["feature_id"] = r.feature_id
        if r.hgvs_protein is not None:
            rec["hgvs_protein"] = r.hgvs_protein
        variants.append(rec)

    hotspots_list = [
        {
            "id": h.id,
            "positions": h.positions,
            "variant_count": h.variant_count,
            "mean_ddg": h.mean_ddg,
            "max_ddg": h.max_ddg,
            "in_disordered_region": h.in_disordered_region,
        }
        for h in hotspots
    ]
    return {
        "gene_symbol": gene_symbol,
        "uniprot_accession": uniprot_accession,
        "ddg_threshold": ddg_threshold,
        "impact_direction": impact_direction,
        "ranked_variants": variants,
        "hotspots": hotspots_list,
    }


def build_manifest(
    *,
    inputs_checksum: Dict[str, str],
    parameters: Dict[str, Any],
    metrics: Dict[str, Any],
    outputs: Dict[str, str],
) -> Dict[str, Any]:
    """构建 ``target_output`` Manifest。``outputs`` 值为相对 manifest 目录的相对路径。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "module_name": MODULE_NAME,
        "module_version": __version__,
        "run_id": str(uuid.uuid4()),
        "created_at_utc": utcnow_iso(),
        "input_hash": compute_input_hash(inputs_checksum, parameters, __version__),
        "inputs_checksum": inputs_checksum,
        "input_manifests": {},  # 输入是数据产物（variant_input / scores），非 Manifest
        "outputs": outputs,
        "parameters": parameters,
        "metrics": metrics,
    }


def write_outputs(
    output_dir: Path, ranked: Dict[str, Any], manifest: Dict[str, Any]
) -> tuple[Path, Path]:
    """原子写 ``prioritized_variants.json`` 与 ``manifest.json``。"""
    ranked_path = output_dir / "prioritized_variants.json"
    manifest_path = output_dir / "manifest.json"
    write_json_atomic(ranked_path, ranked)
    write_json_atomic(manifest_path, manifest)
    return ranked_path, manifest_path
