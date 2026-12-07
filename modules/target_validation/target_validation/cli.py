"""target_validation 模块 CLI 入口（初筛）。

职责：参数解析 + 错误处理；业务编排在 :mod:`.pipeline`。
"""

from __future__ import annotations

from pathlib import Path

import typer
from contracts.runtime import write_error

from . import pipeline

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    input_path: str = typer.Option(..., "--input", help="variant_input.json 路径"),
    scores_path: str = typer.Option(..., "--scores", help="structure_modeling 的 scores.json 路径"),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
    ddg_threshold: str = typer.Option("1.5", "--ddg-threshold", help="ΔΔG 阈值 (kcal/mol)，字符串"),
    impact_direction: str = typer.Option("both", "--impact-direction", help="destabilizing / both"),
    distance_threshold: int = typer.Option(12, "--distance-threshold", help="空间热点聚类距离阈值 (Å)，整数"),
) -> None:
    """按局部 ΔΔG 分数初筛、排序并做空间热点检测。"""
    out_dir = Path(output_dir)
    try:
        out_path = pipeline.run(
            input_path=input_path,
            scores_path=scores_path,
            output_dir=out_dir,
            ddg_threshold=ddg_threshold,
            impact_direction=impact_direction,
            distance_threshold=distance_threshold,
        )
    except Exception as exc:  # noqa: BLE001 - 统一捕获并写 error.json
        write_error(out_dir, pipeline.MODULE_NAME, exc)
        typer.echo(f"[target_validation] 失败：{exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"[target_validation] 成功：{out_path}", err=True)


if __name__ == "__main__":
    app()
