"""结构来源层：获取 WT（野生型）3D 结构。

优先级（"auto" 模式）：AlphaFold DB → 实验 PDB → 本地折叠（兜底，尚未实现）。

设计：每个来源返回统一的 :class:`Structure`，调用方只依赖该返回值，不关心下载细节。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

MODULE_NAME = "structure_modeling"
USER_AGENT = f"{MODULE_NAME}/0.1"

ALPHAFOLD_DB_TEMPLATE = "https://alphafold.ebi.ac.uk/files/AF-{accession}-F1-model_v4.pdb"
ALPHAFOLD_VERSION = "v4"

RCSB_SEARCH_URL = "https://search.rcsb.org/rcsbsearch/v2/query"
RCSB_DOWNLOAD_TEMPLATE = "https://files.rcsb.org/download/{pdb_id}.pdb"


class StructureSourceError(RuntimeError):
    """结构获取相关错误（404、网络失败、引擎缺失等）。"""


@dataclass(frozen=True)
class Structure:
    """统一的结构产物描述。"""

    path: Path
    source: str  # "alphafold_db" | "pdb" | "local_fold"
    structure_id: str
    version: str


def _download(url: str, dest: Path, timeout: int = 120) -> None:
    """下载文件到临时文件后原子替换；404/非 200 抛 :class:`StructureSourceError`。"""
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    if resp.status_code == 404:
        raise StructureSourceError(f"资源不存在 (404)：{url}")
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_bytes(resp.content)
    os.replace(tmp, dest)


def fetch_alphafold(accession: str, output_dir: Path) -> Structure:
    """从 AlphaFold DB 下载 ``model_v4`` 结构（按 UniProt accession）。"""
    url = ALPHAFOLD_DB_TEMPLATE.format(accession=accession)
    fname = f"AF-{accession}-F1-model_v4.pdb"
    dest = output_dir / fname
    if not dest.exists():
        _download(url, dest)
    return Structure(path=dest, source="alphafold_db", structure_id=accession, version=ALPHAFOLD_VERSION)


def _query_pdb_ids(accession: str) -> list[str]:
    """按 UniProt accession 在 RCSB 检索实验结构条目 id。"""
    payload = {
        "query": {
            "type": "terminal",
            "service": "text",
            "parameters": {
                "attribute": "rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers.database_accession",
                "operator": "exact_match",
                "value": accession,
            },
        },
        "return_type": "entry",
    }
    resp = requests.post(RCSB_SEARCH_URL, json=payload, timeout=60, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return [r.get("identifier") for r in resp.json().get("result_set", []) if r.get("identifier")]


def fetch_pdb(accession: str, output_dir: Path) -> Structure:
    """从 RCSB 拉取实验结构（best-effort 兜底，取检索到的首个条目）。"""
    ids = _query_pdb_ids(accession)
    if not ids:
        raise StructureSourceError(f"RCSB 无 {accession} 对应实验结构")
    pdb_id = ids[0].lower()
    dest = output_dir / f"{pdb_id}.pdb"
    if not dest.exists():
        _download(RCSB_DOWNLOAD_TEMPLATE.format(pdb_id=pdb_id), dest)
    return Structure(path=dest, source="pdb", structure_id=pdb_id, version="rcsb")


def fetch_local_fold(accession: str, output_dir: Path) -> Structure:
    """本地折叠（AF2/ESMFold）—— 尚未实现，保留接口。"""
    raise StructureSourceError("local_fold 尚未实现（未来扩展：AlphaFold2 / ESMFold 本地折叠）")


def resolve_structure(accession: str, output_dir: Path, source: str = "auto") -> Structure:
    """按指定来源取结构；"auto" 时依次尝试 alphafold_db → pdb → local_fold。"""
    if source in ("auto", "alphafold_db"):
        try:
            return fetch_alphafold(accession, output_dir)
        except StructureSourceError:
            if source != "auto":
                raise
    if source in ("auto", "pdb"):
        try:
            return fetch_pdb(accession, output_dir)
        except StructureSourceError:
            if source != "auto":
                raise
    if source == "local_fold":
        return fetch_local_fold(accession, output_dir)
    raise StructureSourceError(f"未知结构来源：{source!r}")
