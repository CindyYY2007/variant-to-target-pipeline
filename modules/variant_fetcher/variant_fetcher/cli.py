"""variant_fetcher 模块 CLI 入口。"""
from pathlib import Path
from typing import List, Optional

import typer

from . import fetcher

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    gene: str = typer.Option(..., "--gene", help="基因符号，如 KRT14"),
    output_dir: str = typer.Option(
        ..., "--output-dir", help="输出目录（写入 variant_input.json）"
    ),
    significance: Optional[List[str]] = typer.Option(
        None,
        "--significance",
        help="临床意义过滤，可重复；默认 Pathogenic / Likely pathogenic",
    ),
    include_unreviewed: bool = typer.Option(
        False,
        "--include-unreviewed",
        help="同时纳入 UniProt 未审编位点（无 ftId）；默认仅保留已审编位点",
    ),
    organism: int = typer.Option(
        9606, "--organism", help="物种 taxid，默认 9606 (human)"
    ),
    schema: Optional[str] = typer.Option(
        None,
        "--schema",
        help="variant_input.schema.json 路径，默认自动定位到仓库 schemas/",
    ),
) -> None:
    """从 UniProt/ClinVar 按基因拉取致病位点，产出种子输入 variant_input.json。"""
    sig = significance or fetcher.DEFAULT_SIGNIFICANCE
    reviewed = not include_unreviewed
    out_dir = Path(output_dir)
    try:
        out_path = fetcher.run(
            gene=gene,
            output_dir=out_dir,
            significance=sig,
            reviewed=reviewed,
            organism_id=organism,
            schema_path=Path(schema) if schema else None,
        )
    except Exception as exc:  # noqa: BLE001 - 统一捕获并写 error.json
        fetcher.write_error(out_dir, exc)
        typer.echo(f"[variant_fetcher] 失败：{exc}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"[variant_fetcher] 成功：{out_path}", err=True)


if __name__ == "__main__":
    app()
