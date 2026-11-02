"""结构建模模块 CLI 入口。

框架占位：仅定义命令行接口，不含任何实质性业务逻辑。
"""
import typer

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback(invoke_without_command=True)
def main(
    input_path: str = typer.Option(..., "--input", help="上游 Manifest 路径"),
    output_dir: str = typer.Option(..., "--output-dir", help="输出目录（写入 manifest.json 或 error.json）"),
) -> None:
    """运行结构建模模块。"""
    raise NotImplementedError("structure_modeling 尚未实现（框架占位）")


if __name__ == "__main__":
    app()
