"""流水线状态与结果读取（只读，不触发计算）。

依据 ``outputs/<基因>/`` 下的产物文件推断各阶段状态，并读取结果 JSON 供前端渲染。
多基因：``outputs/`` 下每个子目录是一个已跑过的基因。
"""

from __future__ import annotations

from contracts.execution import read
from contracts.config import GENE
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .report import interpret

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUTS = PROJECT_ROOT / "outputs"


@dataclass(frozen=True)
class Stage:
    id: str
    name: str
    output_dir: str
    output_file: str
    implemented: bool


# 顺序与逻辑依赖一致：variant_fetcher → structure_modeling → target_validation → target_assessment → ...
STAGES: List[Stage] = [
    Stage("variant_fetcher", "变异拉取", "variant_fetcher", "variant_input.json", True),
    Stage(
        "structure_modeling", "结构建模", "structure_modeling", "manifest.json", True
    ),
    Stage(
        "target_validation",
        "靶点验证（初筛）",
        "target_validation",
        "manifest.json",
        True,
    ),
    Stage("target_assessment", "靶点复筛", "target_assessment", "manifest.json", True),
    Stage("virtual_screening", "虚拟筛选", "virtual_screening", "manifest.json", False),
    Stage("reporting", "报告", "reporting", "manifest.json", False),
]


def gene_dir(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> Path:
    """某基因的输出根目录（outputs/<基因>/）。"""
    return outputs_root / gene


def list_genes(outputs_root: Path = DEFAULT_OUTPUTS) -> List[str]:
    """扫描 outputs/ 下所有已跑过的基因（目录名即基因名），按「最近修改优先」返回。"""
    if not outputs_root.exists():
        return []
    dirs = [
        p
        for p in outputs_root.iterdir()
        if p.is_dir() and not p.is_symlink() and GENE.fullmatch(p.name)
    ]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [p.name for p in dirs]


def file_status(stage: Stage, gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> str:
    """依据文件推断某基因某阶段状态：done / failed / pending。"""
    d = gene_dir(gene, outputs_root) / stage.output_dir
    if (d / "error.json").exists():
        return "failed"
    if (d / stage.output_file).exists():
        return "done" if read_json(d / stage.output_file) is not None else "failed"
    return "pending"


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    """读取 JSON 文件，不存在返回 None。"""
    try:
        return read(path)
    except (OSError, ValueError):
        return None


def history(parent):
    runs = []
    if not (parent / "runs").is_symlink():
        for path in sorted((parent / "runs").glob("*"), reverse=True):
            if not path.is_dir() or path.is_symlink():
                continue
            state = read_json(path / "run.json")
            if (
                not state
                or state.get("execution_id") != path.name
                or not isinstance(state.get("stages"), dict)
            ):
                state = dict(
                    execution_id=path.name,
                    status="failed",
                    stages={},
                    error="无法读取 run.json",
                )
            runs.append(state)
    if any((parent / s.id).is_dir() for s in STAGES):
        runs.append(dict(execution_id="legacy", status="legacy", stages={}))
    return runs


def read_results(gene, outputs_root=DEFAULT_OUTPUTS, *, base=None, state=None):
    gd = base or gene_dir(gene, outputs_root)
    result = {}
    fields = [
        ("variant", {"variant_input": "variant_input.json"}),
        ("structure", {"scores": "scores.json", "structure_manifest": "manifest.json"}),
        (
            "target",
            {"ranked": "prioritized_variants.json", "target_manifest": "manifest.json"},
        ),
        (
            "assessment",
            {
                "assessment_scores": "assessment_scores.json",
                "assessment_manifest": "manifest.json",
            },
        ),
    ]
    for stage, (prefix, files) in zip(STAGES, fields):
        folder = gd / stage.id
        record = (state or {}).get("stages", {}).get(stage.id, {})
        error = read_json(folder / "error.json")
        if record.get("error"):
            error = error or {"error_message": record["error"]}
        if error is None and (folder / "error.json").exists():
            error = {"error_message": "无法读取 error.json"}
        show = not error and (
            not state or state["status"] == "legacy" or record.get("status") == "done"
        )
        for key, filename in files.items():
            path = folder / filename
            result[key] = read_json(path) if show else None
            if show and result[key] is None and (path.exists() or record):
                error = {"error_message": f"无法读取 {filename}"}
        result[prefix + "_error"] = error
    try:
        result["report"] = interpret(result["assessment_scores"])
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        result["assessment_error"] = {"error_message": "评估结果格式异常"}
        result["report"] = result["assessment_scores"] = None
    return result


def read_summary(gene, outputs_root=DEFAULT_OUTPUTS):
    return {
        "gene": gene,
        "done_stages": [
            s.id
            for s in STAGES
            if s.implemented and file_status(s, gene, outputs_root) == "done"
        ],
    }
