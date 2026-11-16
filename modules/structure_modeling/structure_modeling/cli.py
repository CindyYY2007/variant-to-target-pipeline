"""structure_modeling 模块 CLI 入口。

职责：参数解析 + 错误处理；业务编排在 :mod:`.pipeline`。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from contracts.runtime import write_error

from . import __version__
from . import pipeline

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    input_path: str = typer.Option(..., "--input", help="variant_input.json 路径"),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
    structure_source: str = typer.Option(
        "auto", "--structure-source", help="结构来源：auto / alphafold_db / pdb / local_fold"
    ),
    scoring_engine: str = typer.Option("foldx", "--scoring-engine", help="打分引擎（当前仅 foldx）"),
    plddt_threshold: int = typer.Option(50, "--plddt-threshold", help="AlphaFold 置信度阈值（低于视为无序区）"),
    neighbor_distance: int = typer.Option(8, "--neighbor-distance", help="局部扰动半径（Å，整数）"),
    foldx_binary: str = typer.Option("foldx", "--foldx-binary", help="foldx 可执行文件路径"),
) -> None:
    """获取 WT 结构并对每个致病突变做局部结构影响预测（ΔΔG）。"""
    out_dir = Path(output_dir)
    try:
        out_path = pipeline.run(
            input_path=input_path,
            output_dir=out_dir,
            structure_source=structure_source,
            scoring_engine=scoring_engine,
            plddt_threshold=plddt_threshold,
            neighbor_distance=neighbor_distance,
            foldx_binary=foldx_binary,
        )
    except Exception as exc:  # noqa: BLE001 - 统一捕获并写 error.json
        write_error(out_dir, pipeline.MODULE_NAME, exc)
        typer.echo(f"[structure_modeling] 失败：{exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"[structure_modeling] 成功：{out_path} (version {__version__})", err=True)


if __name__ == "__main__":
    app()
