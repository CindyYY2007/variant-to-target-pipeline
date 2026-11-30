"""后台触发已实现模块 CLI（子进程），不 import 模块内部实现，保持模块独立。

日志重定向到 ``webapp.log``，交由 ``/api/logs/{stage}`` 读取。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .status import DEFAULT_OUTPUTS

VARIANT_DIR = "variant_fetcher"
STRUCTURE_DIR = "structure_modeling"

# 与 configs/default.yaml 的 structure 段保持一致
STRUCTURE_DEFAULTS = {
    "structure_source": "auto",
    "scoring_engine": "foldx",
    "plddt_threshold": "50",
    "neighbor_distance": "8",
    "foldx_binary": "foldx",
}


def _run(cmd: list[str], log_path: Path) -> int:
    """执行命令，stdout/stderr 合并写入 log，返回退出码。"""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as log:
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    return proc.returncode


def run_variant_fetcher(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 variant_fetcher CLI，返回退出码。"""
    out = outputs_root / VARIANT_DIR
    return _run(
        ["run-variant-fetcher", "--gene", gene, "--output-dir", str(out)],
        out / "webapp.log",
    )


def run_structure_modeling(outputs_root: Path = DEFAULT_OUTPUTS) -> int:
    """触发 structure_modeling CLI（消费上一步的 variant_input.json），返回退出码。"""
    out = outputs_root / STRUCTURE_DIR
    variant_input = outputs_root / VARIANT_DIR / "variant_input.json"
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
