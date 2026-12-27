"""Local environment check and Snakemake coordinator."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .config import ROOT, SOURCES, STAGES, load_config
from .execution import OUTPUTS, coordinate, create, lock, recover


def environment():
    errors, warnings = [], []
    if sys.version_info < (3, 10):
        errors.append("需要 Python 3.10+")
    for stage in STAGES:
        cli = "run-" + stage.replace("_", "-")
        if not shutil.which(cli):
            errors.append("缺少 " + cli)
    if not os.access(OUTPUTS if OUTPUTS.exists() else ROOT, os.W_OK):
        errors.append("输出目录不可写")
    try:
        cfg = load_config()
        for tool, binary, impact in [
            ("foldx", cfg["structure"]["foldx_binary"], "结构建模不可用"),
            ("fpocket", "fpocket", "口袋评估可能缺失"),
        ]:
            if not any(
                shutil.which(x)
                for x in (
                    binary,
                    os.getenv(tool.upper() + "_BINARY", ""),
                    str(ROOT / "bin" / tool / tool),
                )
            ):
                warnings.append(f"缺少 {tool}，{impact}")
        for key, src in cfg["assessment"].get("sources", {}).items():
            if (
                src.get("mode", "offline") == "offline"
                and not (SOURCES / src.get("path", "")).is_file()
            ):
                warnings.append(f"缺少离线数据 {key}")
    except Exception as exc:
        errors.append(str(exc))
    return {"errors": errors, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["check", "pipeline", "dry-run"])
    parser.add_argument("--gene")
    args = parser.parse_args()
    if args.action == "check":
        result = environment()
        print(result)
        return int(bool(result["errors"]))
    gene = load_config(args.gene or None)["variant_fetcher"]["gene"]
    if args.action == "dry-run":
        return subprocess.call(
            [
                "snakemake",
                "-s",
                "workflows/Snakefile",
                "--cores",
                "1",
                "-n",
                "--config",
                f"gene={gene}",
            ],
            cwd=ROOT,
        )
    fd = lock(OUTPUTS)
    try:
        recover(OUTPUTS)
        base = create(OUTPUTS, gene, "snakemake")
        print(base, flush=True)
        return int(not coordinate(base, snake=True))
    finally:
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
