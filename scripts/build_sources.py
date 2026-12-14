#!/usr/bin/env python3
"""构建 target_assessment 的离线数据快照（data/sources/*.json）。

从原始下载文件生成快照；Ensembl 旁系同源通过 REST 逐基因拉取。

用法：
  python scripts/build_sources.py all          # 全部
  python scripts/build_sources.py ttd          # 只做 TTD
  python scripts/build_sources.py hpa depmap   # 只做 HPA + DepMap
  python scripts/build_sources.py ensembl      # 只拉 Ensembl（慢，约 20 分钟）

原始文件位置（约定）：
  data/sources/ttd/P1-01-TTD_target_download.txt
  data/sources/HPA/normal_ihc_data.tsv.zip
  data/sources/DepMap/CRISPRGeneEffect.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "sources"

# TTD TARGTYPE -> 归一化状态（score 方向由 assessor 决定）
_TTD_STATUS = {
    "Successful": "approved",
    "Clinical trial": "clinical",
    "Discontinued": "clinical",
    "Preclinical": "preclinical",
    "Patented-recorded": "preclinical",
    "Literature-reported": "target_only",
}
_STATUS_RANK = {"approved": 4, "clinical": 3, "preclinical": 2, "target_only": 1}


def _write(obj: dict, name: str) -> Path:
    out = SRC / name
    out.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


# ---------------- TTD ----------------
def build_ttd() -> Path:
    path = SRC / "ttd" / "P1-01-TTD_target_download.txt"
    targets: dict = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        parts = line.rstrip("\n\r").split("\t")
        if len(parts) < 3:
            continue
        tid, field = parts[0], parts[1]
        if field == "GENENAME":
            targets.setdefault(tid, {})["gene"] = parts[2]
        elif field == "TARGTYPE":
            targets.setdefault(tid, {})["status"] = _TTD_STATUS.get(parts[2], "target_only")
        elif field == "DRUGINFO":
            t = targets.setdefault(tid, {})
            t["n_drugs"] = t.get("n_drugs", 0) + 1

    # 按基因名聚合（一个基因可能有多个 TTDID，取最高状态 + 药物总数）
    gene_map: dict = {}
    for tid, info in targets.items():
        gene = info.get("gene")
        if not gene:
            continue
        status = info.get("status", "target_only")
        g = gene_map.setdefault(
            gene, {"target_id": tid, "highest_status": "target_only", "n_drugs": 0, "rank": 0}
        )
        g["n_drugs"] += info.get("n_drugs", 0)
        if _STATUS_RANK[status] > g["rank"]:
            g["rank"] = _STATUS_RANK[status]
            g["highest_status"] = status
            g["target_id"] = tid

    out = {
        gene: {"target_id": v["target_id"], "highest_status": v["highest_status"], "n_drugs": v["n_drugs"]}
        for gene, v in gene_map.items()
    }
    return _write(out, "ttd.json")


# ---------------- HPA ----------------
def build_hpa() -> Path:
    path = SRC / "HPA" / "normal_ihc_data.tsv.zip"
    gene_expr: dict = {}
    gene_total: dict = {}
    all_tissues: set = set()
    with zipfile.ZipFile(path) as z:
        with z.open("normal_ihc_data.tsv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8"), delimiter="\t")
            for row in reader:
                gene = row.get("Gene name") or row.get("Gene")
                tissue = row.get("Tissue")
                if not gene or not tissue:
                    continue
                all_tissues.add(tissue)
                gene_total.setdefault(gene, set()).add(tissue)
                if row.get("Level") != "Not detected":
                    gene_expr.setdefault(gene, set()).add(tissue)
    n_total = len(all_tissues)
    out = {
        gene: {"n_tissues_expressed": len(gene_expr.get(gene, set())), "n_tissues_total": n_total}
        for gene in gene_total
    }
    return _write(out, "gtex_expression.json")


# ---------------- DepMap ----------------
def build_depmap() -> Path:
    import numpy as np

    path = SRC / "DepMap" / "CRISPRGeneEffect.csv"
    header = open(path, encoding="utf-8").readline().rstrip("\n").split(",")
    # "A1BG (1)" -> "A1BG"
    genes = [g.split(" (")[0].strip() for g in header[1:]]
    try:
        arr = np.loadtxt(path, delimiter=",", skiprows=1, usecols=range(1, len(header)), dtype=float)
    except ValueError:
        arr = np.genfromtxt(path, delimiter=",", skip_header=1, usecols=range(1, len(header)), dtype=float)
    medians = np.nanmedian(arr, axis=0)
    out = {
        gene: {"essentiality": "essential" if med < -0.5 else "nonessential"}
        for gene, med in zip(genes, medians)
    }
    return _write(out, "depmap_essentiality.json")


# ---------------- Ensembl ----------------
def _ensembl_gene_list() -> list[str]:
    """从 DepMap 表头 + HPA 收集基因名（去重、保持顺序）。"""
    genes: list[str] = []
    seen: set = set()
    header = open(SRC / "DepMap" / "CRISPRGeneEffect.csv", encoding="utf-8").readline().rstrip("\n").split(",")
    for g in header[1:]:
        s = g.split(" (")[0].strip()
        if s and s not in seen:
            seen.add(s)
            genes.append(s)
    return genes


def fetch_ensembl() -> Path:
    import requests

    genes = _ensembl_gene_list()
    session = requests.Session()
    session.headers["User-Agent"] = "drug-discovery-pipeline/0.1"

    def fetch_one(gene: str):
        url = f"https://rest.ensembl.org/homology/symbol/homo_sapiens/{gene}"
        for _ in range(3):
            try:
                r = session.get(url, headers={"Content-Type": "application/json"}, timeout=30)
                if r.status_code in (400, 404):
                    return gene, None
                r.raise_for_status()
                data = r.json().get("data", [])
                homologies = data[0]["homologies"] if data else []
                # 旁系 = within_species_paralog（最近源）+ other_paralog（其余旁系）
                paras = [
                    h for h in homologies
                    if h.get("type") in ("within_species_paralog", "other_paralog")
                ]
                if not paras:
                    return gene, None
                n = len(paras)
                top = max(h.get("target", {}).get("perc_id", 0) or 0 for h in paras)
                return gene, {"n_paralogs": n, "top_identity": round(top / 100, 4)}
            except Exception:
                time.sleep(1.5)
        return gene, None

    results: dict = {}
    done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_one, g): g for g in genes}
        for fut in as_completed(futs):
            gene, data = fut.result()
            done += 1
            if data:
                results[gene] = data
            if done % 500 == 0:
                print(f"  [ensembl] {done}/{len(genes)} 命中 {len(results)}", file=sys.stderr)

    return _write(results, "ensembl_paralogs.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["all", "ttd", "hpa", "depmap", "ensembl"])
    args = ap.parse_args()
    steps = args.steps
    if "all" in steps:
        steps = ["ttd", "hpa", "depmap", "ensembl"]

    for s in steps:
        print(f"[build] {s} ...", file=sys.stderr)
        if s == "ttd":
            print("  ->", build_ttd())
        elif s == "hpa":
            print("  ->", build_hpa())
        elif s == "depmap":
            print("  ->", build_depmap())
        elif s == "ensembl":
            print("  ->", fetch_ensembl())


if __name__ == "__main__":
    main()
