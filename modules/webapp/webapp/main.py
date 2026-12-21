"""FastAPI 控制面：触发流水线 + 汇报状态与结果。

本地运行：
    python -m webapp            # 等价于 uvicorn webapp.main:app
    # 或
    uvicorn webapp.main:app --reload

多基因：``outputs/<基因>/`` 下每个基因一套产物；``/api/status`` 与 ``/api/results``
通过 ``?gene=`` 指定查看哪个基因。
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import runner, status

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="drug-discovery-pipeline", version="0.1.0")


@app.middleware("http")
async def no_cache(request, call_next):
    """禁止浏览器缓存（本地开发工具，保证前端改动与结果即时生效）。"""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


# 单任务 job 状态（内存态，进程生命周期内有效）
JOB: Dict[str, Any] = {"gene": None, "running": False, "stage_running": None, "job_id": None}
# 当前查看的基因（默认 = 上次运行的基因）
CURRENT_GENE: Optional[str] = None
_counter = 0


class RunRequest(BaseModel):
    gene: str


def clear_outputs(gene: Optional[str] = None, outputs_root: Path = status.DEFAULT_OUTPUTS) -> int:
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


def _stage_status(stage: status.Stage, gene: Optional[str]) -> str:
    if not stage.implemented:
        return "not_implemented"
    if gene is None:
        return "pending"
    if JOB["running"] and JOB["stage_running"] == stage.id and JOB["gene"] == gene:
        return "running"
    return status.file_status(stage, gene)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/run")
async def run(req: RunRequest) -> JSONResponse:
    global CURRENT_GENE, _counter
    if JOB["running"]:
        raise HTTPException(status_code=409, detail="已有任务在运行")
    _counter += 1
    JOB["gene"] = req.gene
    JOB["running"] = True
    JOB["stage_running"] = None
    JOB["job_id"] = str(_counter)
    CURRENT_GENE = req.gene
    asyncio.create_task(_run_job(req.gene))
    return JSONResponse({"job_id": JOB["job_id"], "gene": req.gene})


async def _run_job(gene: str) -> None:
    try:
        JOB["stage_running"] = "variant_fetcher"
        await asyncio.to_thread(runner.run_variant_fetcher, gene)
        JOB["stage_running"] = "structure_modeling"
        await asyncio.to_thread(runner.run_structure_modeling, gene)
        JOB["stage_running"] = "target_validation"
        await asyncio.to_thread(runner.run_target_validation, gene)
        JOB["stage_running"] = "target_assessment"
        await asyncio.to_thread(runner.run_target_assessment, gene)
    finally:
        JOB["running"] = False
        JOB["stage_running"] = None


@app.get("/api/status")
def get_status(gene: Optional[str] = None) -> Dict[str, Any]:
    genes = status.list_genes()
    g = gene or CURRENT_GENE or (genes[0] if genes else None)
    stages = [{"id": s.id, "name": s.name, "status": _stage_status(s, g)} for s in status.STAGES]
    summary = status.read_summary(g) if g else {"gene": None, "done_stages": []}
    if g:
        # 顶部摘要的 done_stages 必须与阶段卡片一致（运行感知），避免重跑时旧文件被误报为「已完成」
        summary["done_stages"] = [s["id"] for s in stages if s["status"] == "done"]
    return {"job": JOB, "genes": genes, "current_gene": g, "stages": stages, "summary": summary}


@app.post("/api/clear")
def clear(gene: Optional[str] = None) -> JSONResponse:
    if JOB["running"]:
        raise HTTPException(status_code=409, detail="任务运行中，无法清空")
    removed = clear_outputs(gene)
    if gene:
        global CURRENT_GENE
        if CURRENT_GENE == gene:
            CURRENT_GENE = None
    else:
        CURRENT_GENE = None
    JOB["gene"] = None
    JOB["stage_running"] = None
    JOB["job_id"] = None
    return JSONResponse({"removed": removed})


@app.get("/api/results")
def get_results(gene: Optional[str] = None) -> Dict[str, Any]:
    genes = status.list_genes()
    g = gene or CURRENT_GENE or (genes[0] if genes else None)
    if not g:
        return {}
    return status.read_results(g)


@app.get("/api/logs/{stage}")
def get_logs(stage: str, gene: Optional[str] = None, lines: int = 200) -> Dict[str, Any]:
    g = gene or CURRENT_GENE
    if not g:
        return {"stage": stage, "lines": []}
    log_path = status.gene_dir(g) / stage / "webapp.log"
    if not log_path.exists():
        return {"stage": stage, "lines": []}
    content = log_path.read_text(encoding="utf-8", errors="replace")
    return {"stage": stage, "lines": content.splitlines()[-lines:]}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
