"""虚拟筛选模块 CLI 入口。

框架占位：仅定义命令行接口（多输入：上游 Manifest + 原始数据文件），不含实质性逻辑。
"""
from typing import List, Optional

import typer

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    input_manifest: Optional[List[str]] = typer.Option(
        None, "--input-manifest", help="上游 Manifest，格式 role=path（可重复）"
    ),
    input_file: Optional[List[str]] = typer.Option(
        None, "--input-file", help="原始数据文件，格式 role=path（可重复）"
    ),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
) -> None:
    """运行虚拟筛选模块。"""
    raise NotImplementedError("virtual_screening 尚未实现（框架占位）")


if __name__ == "__main__":
    app()
