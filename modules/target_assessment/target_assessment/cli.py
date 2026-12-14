"""target_assessment 模块 CLI 入口（复筛）。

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
    input_path: str = typer.Option(..., "--input", help="prioritized_variants.json 路径"),
    structure_manifest: str = typer.Option(
        ..., "--structure-manifest", help="structure_modeling 的 manifest.json 路径"
    ),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
    plan: str = typer.Option(..., "--plan", help="评估计划 YAML 路径"),
    sources_dir: str = typer.Option("data/sources", "--sources-dir", help="离线快照目录"),
) -> None:
    """对初筛后的靶点做可成药性/安全性/特异性三值评估（复筛）。"""
    out_dir = Path(output_dir)
    try:
        out_path = pipeline.run(
            input_path=input_path,
            structure_manifest_path=structure_manifest,
            output_dir=out_dir,
            plan_path=plan,
            sources_dir=sources_dir,
        )
    except Exception as exc:  # noqa: BLE001 - 统一捕获并写 error.json
        write_error(out_dir, pipeline.MODULE_NAME, exc)
        typer.echo(f"[target_assessment] 失败：{exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"[target_assessment] 成功：{out_path}", err=True)


if __name__ == "__main__":
    app()
