"""Single-host execution records. The coordinator holds the output directory lock."""

import fcntl
import json
import os
import signal
import subprocess
import time
import uuid
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from .config import DATA, GENE, ROOT, SOURCES, STAGES, command, load_config, validate
from .runtime import (
    compute_input_hash,
    sha256_file,
    utcnow_iso,
    write_error,
    write_json_atomic,
)

OUTPUTS = ROOT / "outputs"
DATA_SCHEMA = (
    "variant_input",
    "structure_effect_scores",
    "prioritized_variants",
    "target_assessment_scores",
)
MANIFEST_SCHEMA = (
    None,
    "structure_modeling_output",
    "target_output",
    "target_assessment_output",
)


def read(path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"{path.name} 必须是 JSON 对象")
    json.dumps(obj, allow_nan=False)
    return obj


def lock(root):
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except Exception:
        os.close(fd)
        raise


def finish(base, state, result, error=None):
    now = utcnow_iso()
    for record in state["stages"].values():
        if record["status"] == "running":
            record.update(status=result, ended_at=now, error=error)
        elif record["status"] == "pending":
            record["status"] = "skipped"
    elapsed = datetime.fromisoformat(now) - datetime.fromisoformat(state["started_at"])
    state.update(
        status=result,
        ended_at=now,
        elapsed_seconds=elapsed.total_seconds(),
        error=error,
    )
    write_json_atomic(base / "run.json", state)


def recover(root):
    # Only the lock owner may declare a prior coordinator interrupted.
    for path in root.glob("*/runs/*/run.json"):
        try:
            if any(parent.is_symlink() for parent in (path, *path.parents[:3])):
                continue
            state = read(path)
            if state.get("status") == "running":
                finish(path.parent, state, "interrupted", "上次执行意外中断")
        except (ValueError, OSError, KeyError, TypeError):
            continue


def create(root, gene, engine="web"):
    cfg = load_config(gene)
    gene = cfg["variant_fetcher"]["gene"]
    if not GENE.fullmatch(gene):
        raise ValueError("无效基因名")
    parent = root / gene
    if parent.is_symlink() or (parent / "runs").is_symlink():
        raise ValueError("实验目录不能是符号链接")
    eid = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ_") + uuid.uuid4().hex[:8]
    )
    base = parent / "runs" / eid
    base.mkdir(parents=True)
    now = utcnow_iso()
    stages = {}
    for name in STAGES:
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            version = None
        stages[name] = dict(
            status="pending",
            module_version=version,
            log=f"{name}/webapp.log",
            manifest=None if name == STAGES[0] else f"{name}/manifest.json",
        )
    state = dict(
        execution_id=eid,
        gene=gene,
        engine=engine,
        status="running",
        stages=stages,
        created_at=now,
        started_at=now,
        config="config.snapshot.json",
    )
    write_json_atomic(base / state["config"], cfg)
    write_json_atomic(base / "plan.json", cfg["assessment"])
    write_json_atomic(base / "run.json", state)
    write_json_atomic(parent / "latest.json", {"execution_id": eid})
    return base


def verify(base, stage, cfg):
    i = STAGES.index(stage)
    folder = base / stage
    data = read(folder / DATA[i])
    validate(DATA_SCHEMA[i], data)
    if (
        data.get("gene_symbol", cfg["variant_fetcher"]["gene"])
        != cfg["variant_fetcher"]["gene"]
    ):
        raise ValueError("产物与当前实验基因不一致")
    if not i:
        return
    manifest = read(folder / "manifest.json")
    validate(MANIFEST_SCHEMA[i], manifest)
    outputs = manifest["outputs"]
    if outputs.get("ranked" if i == 2 else "scores") != DATA[i]:
        raise ValueError("Manifest 数据路径不匹配")
    for filename in outputs.values():
        path = (folder / filename).resolve()
        if (
            not path.is_relative_to(folder.resolve())
            or not path.is_file()
            or not path.stat().st_size
        ):
            raise ValueError(f"缺失或无效产物 {filename}")
    vf, sm, tv, _ = STAGES
    paths = {"variant_input": base / vf / DATA[0]}
    if i == 2:
        paths["scores"] = base / sm / DATA[1]
    if i == 3:
        paths = {
            "prioritized_variants": base / tv / DATA[2],
            "plan": base / "plan.json",
        }
        for key, filename in read(base / sm / "manifest.json")["outputs"].items():
            paths[f"structure:{key}"] = base / sm / filename
        for name, source in cfg["assessment"].get("sources", {}).items():
            path = SOURCES / source.get("path", "")
            if source.get("mode", "offline") == "offline" and path.is_file():
                paths[f"source:{name}"] = path
    sums = {key: sha256_file(path) for key, path in paths.items()}
    if sums != manifest["inputs_checksum"] or manifest[
        "input_hash"
    ] != compute_input_hash(sums, manifest["parameters"], manifest["module_version"]):
        raise ValueError("输入文件校验失败")
    return manifest["parameters"].get("engine_version")


def invoke(args, stream, timeout):
    with subprocess.Popen(
        args, stdout=stream, stderr=subprocess.STDOUT, cwd=ROOT, start_new_session=True
    ) as proc:
        try:
            return proc.wait(timeout=timeout)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise


def stage_run(base, name):
    state = read(base / "run.json")
    record = state["stages"][name]
    if (
        state["status"] != "running"
        or record["status"] != "pending"
        or any(
            state["stages"][key]["status"] != "done"
            for key in STAGES[: STAGES.index(name)]
        )
    ):
        raise ValueError("阶段顺序错误或实验已结束")
    start = time.monotonic()
    record.update(status="running", started_at=utcnow_iso(), exit_code=None)
    write_json_atomic(base / "run.json", state)
    folder = base / name
    try:
        folder.mkdir(exist_ok=True)
        cfg = read(base / state["config"])
        with (base / record["log"]).open("a", encoding="utf-8") as log:
            rc = invoke(command(name, base, cfg), log, cfg["runtime"]["timeouts"][name])
        record["exit_code"] = rc
        if (folder / "error.json").exists():
            raise RuntimeError(
                read(folder / "error.json").get("error_message") or "阶段报错"
            )
        if rc:
            raise RuntimeError(f"{name} 退出码 {rc}，请查看日志")
        record["engine_version"] = verify(base, name, cfg)
    except Exception as exc:
        record["elapsed_seconds"] = time.monotonic() - start
        result = "timeout" if isinstance(exc, subprocess.TimeoutExpired) else "failed"
        finish(base, state, result, str(exc))
        if not (folder / "error.json").exists():
            write_error(folder, name, exc, record["exit_code"] or 1)
        with (base / record["log"]).open("a", encoding="utf-8") as log:
            print(exc, file=log)
        return False
    record.update(
        status="done", ended_at=utcnow_iso(), elapsed_seconds=time.monotonic() - start
    )
    write_json_atomic(base / "run.json", state)
    return True


def coordinate(base, snake=False):
    try:
        if snake:
            args = [
                "snakemake",
                "--snakefile",
                "workflows/Snakefile",
                "--cores",
                "1",
                "--config",
                f"base={base}",
            ]
            subprocess.run(args, cwd=ROOT, check=True)
        else:
            for name in STAGES:
                if not stage_run(base, name):
                    return False
        state = read(base / "run.json")
        if not all(s["status"] == "done" for s in state["stages"].values()):
            raise RuntimeError("阶段未全部完成")
        finish(base, state, "done")
        return True
    except Exception as exc:
        state = read(base / "run.json")
        if state["status"] == "running":
            finish(base, state, "failed", str(exc))
        return False
