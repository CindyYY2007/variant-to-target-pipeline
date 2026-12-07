"""靶点初筛编排：读输入（variant_input + scores）→ 初筛 → 写清单与 Manifest。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from contracts.runtime import sha256_file

from .hotspot import detect_hotspots
from .manifest import build_manifest, build_ranked, write_outputs
from .screen import compute_metrics, screen

MODULE_NAME = "target_validation"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run(
    input_path: str | Path,
    scores_path: str | Path,
    output_dir: str | Path,
    ddg_threshold: str = "1.5",
    impact_direction: str = "both",
    distance_threshold: int = 12,
) -> Path:
    """执行初筛 + 空间热点检测，返回 manifest.json 路径。"""
    input_path = Path(input_path)
    scores_path = Path(scores_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    threshold = float(ddg_threshold)  # 字符串 → 浮点，仅用于计算，不进 input_hash
    if impact_direction not in ("destabilizing", "both"):
        raise ValueError(f"impact_direction 必须是 'destabilizing' 或 'both'，得到 {impact_direction!r}")

    variant_input = _load_json(input_path)
    scores = _load_json(scores_path)
    variants: List[Dict[str, Any]] = variant_input.get("variants", [])

    ranked = screen(variants, scores, threshold, impact_direction)
    metrics = compute_metrics(ranked, impact_direction)
    hotspots = detect_hotspots(ranked, distance_threshold)

    parameters = {
        "ddg_threshold": ddg_threshold,
        "impact_direction": impact_direction,
        "distance_threshold": distance_threshold,
    }
    outputs = {"ranked": "prioritized_variants.json"}
    inputs_checksum = {
        "variant_input": sha256_file(input_path),
        "scores": sha256_file(scores_path),
    }

    ranked_data = build_ranked(
        gene_symbol=variant_input.get("gene_symbol", ""),
        uniprot_accession=variant_input.get("uniprot_accession", ""),
        ddg_threshold=ddg_threshold,
        impact_direction=impact_direction,
        ranked=ranked,
        hotspots=hotspots,
    )
    manifest = build_manifest(
        inputs_checksum=inputs_checksum,
        parameters=parameters,
        metrics=metrics,
        outputs=outputs,
    )
    _, manifest_path = write_outputs(output_dir, ranked_data, manifest)
    return manifest_path
