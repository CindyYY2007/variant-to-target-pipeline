"""FastAPI 控制面：触发流水线 + 汇报状态与结果。

本地运行：
    python -m webapp            # 等价于 uvicorn webapp.main:app
    # 或
    uvicorn webapp.main:app --reload

多基因：``outputs/<基因>/`` 下每个基因一套产物；``/api/status`` 与 ``/api/results``
通过 ``?gene=`` 指定查看哪个基因。
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from collections import deque
from fastapi import BackgroundTasks
from contracts import execution
from contracts.config import GENE
from contracts.cli import environment
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import runner, status

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app):
    root = status.DEFAULT_OUTPUTS
    if root.exists():
        try:
            fd = execution.lock(root)
        except BlockingIOError:
            pass
        else:
            try:
                execution.recover(root)
            finally:
                os.close(fd)
    yield


app = FastAPI(lifespan=lifespan, title="variant-to-target-pipeline", version="0.1.0")


@app.middleware("http")
async def no_cache(request, call_next):
    """禁止浏览器缓存（本地开发工具，保证前端改动与结果即时生效）。"""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


# 单任务 job 状态（内存态，进程生命周期内有效）
JOB: Dict[str, Any] = {
    "gene": None,
    "running": False,
    "stage_running": None,
    "job_id": None,
}
# 当前查看的基因（默认 = 上次运行的基因）
CURRENT_GENE: Optional[str] = None


class RunRequest(BaseModel):
    gene: str


def clear_outputs(
    gene: Optional[str] = None, outputs_root: Path = status.DEFAULT_OUTPUTS
) -> int:
    """删除某基因（或全部基因）的产物，返回删除的条目数。"""
    outputs_root = Path(outputs_root)
    outputs_root.mkdir(parents=True, exist_ok=True)
    if gene:
        d = outputs_root / gene
        if d.exists():
            shutil.rmtree(d)
            return 1
        return 0
    removed = 0
    for child in outputs_root.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
        removed += 1
    (outputs_root / ".gitkeep").touch(exist_ok=True)
    return removed


def parent(gene):
    path = status.DEFAULT_OUTPUTS / gene
    if not GENE.fullmatch(gene) or path.is_symlink() or (path / "runs").is_symlink():
        raise HTTPException(422, "无效基因名或目录")
    return path


def select(gene, execution_id):
    genes = status.list_genes(status.DEFAULT_OUTPUTS)
    g = gene or CURRENT_GENE or next(iter(genes), None)
    if not g:
        if execution_id:
            raise HTTPException(404, "未找到实验")
        return None, None, None
    path = parent(g)
    runs = status.history(path)
    state = next(
        (r for r in runs if not execution_id or r["execution_id"] == execution_id), None
    )
    if execution_id and not state:
        raise HTTPException(404, "未找到实验")
    if state and state["execution_id"] != "legacy":
        path = path / "runs" / state["execution_id"]
    return g, path, state


def acquire():
    if JOB["running"]:
        raise HTTPException(409, "已有任务在运行")
    try:
        return execution.lock(status.DEFAULT_OUTPUTS)
    except BlockingIOError:
        raise HTTPException(409, "已有任务在运行")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/environment")
def check():
    return environment()


@app.post("/api/run")
def run(req: RunRequest, tasks: BackgroundTasks):
    global CURRENT_GENE
    parent(req.gene)
    fd = acquire()
    try:
        execution.recover(status.DEFAULT_OUTPUTS)
        base = execution.create(status.DEFAULT_OUTPUTS, req.gene)
        tasks.add_task(runner.run_job, base, fd, JOB)
    except Exception as exc:
        os.close(fd)
        raise HTTPException(422, str(exc))
    CURRENT_GENE = req.gene
    JOB.update(gene=req.gene, running=True, stage_running=None, job_id=base.name)
    return dict(job_id=base.name, execution_id=base.name, gene=req.gene)


@app.get("/api/runs")
def runs(gene: str):
    return status.history(parent(gene))


@app.get("/api/status")
def get_status(gene: Optional[str] = None, execution_id: Optional[str] = None):
    g, base, state = select(gene, execution_id)
    stages = []
    for stage in status.STAGES:
        value = "pending"
        if not stage.implemented:
            value = "not_implemented"
        elif state and state["status"] != "legacy":
            value = state["stages"].get(stage.id, {}).get("status", "pending")
        elif JOB["running"] and JOB["gene"] == g and JOB["stage_running"] == stage.id:
            value = "running"
        elif g:
            value = status.file_status(stage, g, status.DEFAULT_OUTPUTS)
        stages.append(dict(id=stage.id, name=stage.name, status=value))
    summary = dict(
        gene=g, done_stages=[s["id"] for s in stages if s["status"] == "done"]
    )
    job = JOB.copy()
    if state and state["status"] == "running":
        job.update(
            running=True,
            job_id=state["execution_id"],
            gene=g,
            stage_running=next(
                (s["id"] for s in stages if s["status"] == "running"), None
            ),
        )
    return dict(
        job=job,
        genes=status.list_genes(status.DEFAULT_OUTPUTS),
        current_gene=g,
        stages=stages,
        summary=summary,
        execution=state,
    )


@app.get("/api/config")
def config(gene: str, execution_id: str):
    _, base, _ = select(gene, execution_id)
    return status.read_json(base / "config.snapshot.json") or {"detail": "无配置快照"}


@app.get("/api/results")
def get_results(gene: Optional[str] = None, execution_id: Optional[str] = None):
    g, base, state = select(gene, execution_id)
    return status.read_results(g, base=base, state=state) if g else {}


@app.get("/api/logs/{stage}")
def logs(
    stage: str,
    gene: Optional[str] = None,
    execution_id: Optional[str] = None,
    lines: int = 200,
):
    _, base, _ = select(gene, execution_id)
    if stage not in execution.STAGES:
        raise HTTPException(404, "未知阶段")
    content = []
    if base:
        try:
            with (base / stage / "webapp.log").open(
                encoding="utf-8", errors="replace"
            ) as fh:
                content = list(
                    deque(
                        (line.rstrip() for line in fh), maxlen=max(1, min(lines, 2000))
                    )
                )
        except FileNotFoundError:
            pass
    return dict(stage=stage, lines=content)


@app.post("/api/clear")
def clear(
    gene: Optional[str] = None,
    execution_id: Optional[str] = None,
    scope: Optional[str] = None,
):
    global CURRENT_GENE
    fd = acquire()
    try:
        root = status.DEFAULT_OUTPUTS
        if gene:
            path = parent(gene)
        if scope == "run" and gene and execution_id and execution_id != "legacy":
            _, base, _ = select(gene, execution_id)
            shutil.rmtree(base)
            remaining = [
                r for r in status.history(path) if r["execution_id"] != "legacy"
            ]
            if remaining:
                execution.write_json_atomic(
                    path / "latest.json",
                    dict(execution_id=remaining[0]["execution_id"]),
                )
            else:
                (path / "latest.json").unlink(missing_ok=True)
            removed = 1
        elif scope == "gene" and gene and not execution_id:
            removed = clear_outputs(gene, root)
        elif scope == "all" and gene is None and execution_id is None:
            removed = sum(clear_outputs(g, root) for g in status.list_genes(root))
        else:
            raise HTTPException(422, "请明确清理范围 run / gene / all")
        if not gene or CURRENT_GENE == gene:
            CURRENT_GENE = None
        JOB.update(gene=None, stage_running=None, job_id=None)
        return dict(removed=removed)
    finally:
        os.close(fd)


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
