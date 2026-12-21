"""后台触发已实现模块 CLI（子进程），不 import 模块内部实现，保持模块独立。

日志重定向到 ``webapp.log``，交由 ``/api/logs/{stage}`` 读取。
输出按基因组织：``outputs/<基因>/<阶段>/``。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .status import DEFAULT_OUTPUTS, PROJECT_ROOT, gene_dir

VARIANT_DIR = "variant_fetcher"
STRUCTURE_DIR = "structure_modeling"
TARGET_DIR = "target_validation"
ASSESSMENT_DIR = "target_assessment"

# 与 configs/default.yaml 的 structure 段保持一致
STRUCTURE_DEFAULTS = {
    "structure_source": "auto",
    "scoring_engine": "foldx",
    "plddt_threshold": "50",
    "neighbor_distance": "8",
    "foldx_binary": "foldx",
}

# 与 configs/default.yaml 的 target 段保持一致
TARGET_DEFAULTS = {
    "ddg_threshold": "1.5",
    "impact_direction": "both",
    "distance_threshold": "12",
}

# 与 configs/target_assessment.yaml 保持一致
ASSESSMENT_DEFAULTS = {
    "plan": str(PROJECT_ROOT / "configs" / "target_assessment.yaml"),
    "sources_dir": str(PROJECT_ROOT / "data" / "sources"),
}


def _run(cmd: list[str], log_path: Path) -> int:
    """执行命令，stdout/stderr 合并写入 log，返回退出码。"""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    return proc.returncode


def run_variant_fetcher(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 variant_fetcher CLI，返回退出码。"""
    out = gene_dir(gene, outputs_root) / VARIANT_DIR
    return _run(
        ["run-variant-fetcher", "--gene", gene, "--output-dir", str(out)],
        out / "webapp.log",
    )


def run_structure_modeling(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 structure_modeling CLI（消费上一步的 variant_input.json），返回退出码。"""
    gd = gene_dir(gene, outputs_root)
    out = gd / STRUCTURE_DIR
    variant_input = gd / VARIANT_DIR / "variant_input.json"
    return _run(
        [
            "run-structure-modeling",
            "--input", str(variant_input),
            "--output-dir", str(out),
            "--structure-source", STRUCTURE_DEFAULTS["structure_source"],
            "--scoring-engine", STRUCTURE_DEFAULTS["scoring_engine"],
            "--plddt-threshold", STRUCTURE_DEFAULTS["plddt_threshold"],
            "--neighbor-distance", STRUCTURE_DEFAULTS["neighbor_distance"],
            "--foldx-binary", STRUCTURE_DEFAULTS["foldx_binary"],
        ],
        out / "webapp.log",
    )


def run_target_validation(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 target_validation CLI（消费 variant_input.json + scores.json），返回退出码。"""
    gd = gene_dir(gene, outputs_root)
    out = gd / TARGET_DIR
    variant_input = gd / VARIANT_DIR / "variant_input.json"
    scores = gd / STRUCTURE_DIR / "scores.json"
    return _run(
        [
            "run-target-validation",
            "--input", str(variant_input),
            "--scores", str(scores),
            "--output-dir", str(out),
            "--ddg-threshold", TARGET_DEFAULTS["ddg_threshold"],
            "--impact-direction", TARGET_DEFAULTS["impact_direction"],
            "--distance-threshold", TARGET_DEFAULTS["distance_threshold"],
        ],
        out / "webapp.log",
    )


def run_target_assessment(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 target_assessment CLI（消费 prioritized_variants + structure manifest），返回退出码。"""
    gd = gene_dir(gene, outputs_root)
    out = gd / ASSESSMENT_DIR
    prioritized = gd / TARGET_DIR / "prioritized_variants.json"
    structure_manifest = gd / STRUCTURE_DIR / "manifest.json"
    return _run(
        [
            "run-target-assessment",
            "--input", str(prioritized),
            "--structure-manifest", str(structure_manifest),
            "--output-dir", str(out),
            "--plan", ASSESSMENT_DEFAULTS["plan"],
            "--sources-dir", ASSESSMENT_DEFAULTS["sources_dir"],
        ],
        out / "webapp.log",
    )
