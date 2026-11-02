"""报告生成模块 CLI 入口。

框架占位：仅定义命令行接口（读取所有上游 Manifest），不含实质性逻辑。
"""
from typing import List, Optional

import typer

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    input_manifest: Optional[List[str]] = typer.Option(
        None, "--input-manifest", help="上游 Manifest，格式 role=path（可重复）"
    ),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
) -> None:
    """运行报告生成模块。"""
    raise NotImplementedError("reporting 尚未实现（框架占位）")


if __name__ == "__main__":
    app()
