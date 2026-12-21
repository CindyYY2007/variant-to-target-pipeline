"""流水线状态与结果读取（只读，不触发计算）。

依据 ``outputs/<基因>/`` 下的产物文件推断各阶段状态，并读取结果 JSON 供前端渲染。
多基因：``outputs/`` 下每个子目录是一个已跑过的基因。
"""

from __future__ import annotations

import json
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
    Stage("structure_modeling", "结构建模", "structure_modeling", "manifest.json", True),
    Stage("target_validation", "靶点验证（初筛）", "target_validation", "manifest.json", True),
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
    dirs = [p for p in outputs_root.iterdir() if p.is_dir()]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [p.name for p in dirs]


def file_status(stage: Stage, gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> str:
    """依据文件推断某基因某阶段状态：done / failed / pending。"""
    d = gene_dir(gene, outputs_root) / stage.output_dir
    if (d / stage.output_file).exists():
        return "done"
    if (d / "error.json").exists():
        return "failed"
    return "pending"


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    """读取 JSON 文件，不存在返回 None。"""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def read_results(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> Dict[str, Any]:
    """读取某基因的结果（variant_input / scores / 排名清单 / 评估 / manifest / error / 报告），缺失为 null。"""
    gd = gene_dir(gene, outputs_root)
    assessment_scores = read_json(gd / "target_assessment" / "assessment_scores.json")
    return {
        "variant_input": read_json(gd / "variant_fetcher" / "variant_input.json"),
        "scores": read_json(gd / "structure_modeling" / "scores.json"),
        "structure_manifest": read_json(gd / "structure_modeling" / "manifest.json"),
        "ranked": read_json(gd / "target_validation" / "prioritized_variants.json"),
        "target_manifest": read_json(gd / "target_validation" / "manifest.json"),
        "assessment_scores": assessment_scores,
        "assessment_manifest": read_json(gd / "target_assessment" / "manifest.json"),
        "report": interpret(assessment_scores),
        "variant_error": read_json(gd / "variant_fetcher" / "error.json"),
        "structure_error": read_json(gd / "structure_modeling" / "error.json"),
        "target_error": read_json(gd / "target_validation" / "error.json"),
        "assessment_error": read_json(gd / "target_assessment" / "error.json"),
    }


def read_summary(gene: str, outputs_root: Path = DEFAULT_OUTPUTS) -> Dict[str, Any]:
    """汇总某基因已完成阶段。"""
    done_stages = [
        s.id for s in STAGES if s.implemented and file_status(s, gene, outputs_root) == "done"
    ]
    return {"gene": gene, "done_stages": done_stages}
