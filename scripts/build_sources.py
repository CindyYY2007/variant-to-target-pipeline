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


# ---------------- Pfam（target_class）----------------
def build_target_class() -> Path:
    """从 Pfam-A.regions.tsv.gz 流式提取「UniProt accession -> Pfam 结构域」映射。

    该文件含全部序列（UniProt + NCBI + PDB + 宏基因组），这里只保留 6 字符
    Swiss-Prot accession（pipeline 只查询 reviewed 的 Swiss-Prot 条目）。
    """
    import gzip
    import re

    path = SRC / "Pfam" / "Pfam-A.regions.tsv.gz"
    if not path.exists():
        raise FileNotFoundError(f"Pfam 文件不存在：{path}")

    swissprot = re.compile(r"^[OPQ][0-9][A-Z0-9]{3}[0-9]$")  # 6 字符 Swiss-Prot accession（[OPQ] 前缀）

    acc_to_domains: dict = {}
    n_lines = 0
    n_hits = 0
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        f.readline()  # 跳过表头
        for line in f:
            n_lines += 1
            if n_lines % 20_000_000 == 0:
                print(f"  [pfam] 已扫描 {n_lines//1_000_000}M 行，命中 {n_hits} 条", file=sys.stderr)
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 5:
                continue
            acc = cols[0]  # pfamseq_acc
            if len(acc) != 6:  # 先按长度快速过滤，再 regex
                continue
            if not swissprot.match(acc):
                continue
            domain = cols[4]  # pfamA_acc（如 PF00038）
            if domain:
                acc_to_domains.setdefault(acc, set()).add(domain)
                n_hits += 1

    out = {acc: {"pfam_domains": sorted(doms)} for acc, doms in acc_to_domains.items()}
    print(f"  [pfam] 共 {n_hits} 条记录，{len(out)} 个 Swiss-Prot accession", file=sys.stderr)
    return _write(out, "target_class.json")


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
    """用 BioMart 按染色体分块批量查询蛋白编码基因的旁系同源。

    全量一次查询会因非编码 RNA 的重复「旁系」而超时；故加 biotype=protein_coding
    过滤，并按染色体（1-22, X, Y）分成 24 个小查询。
    """
    import requests

    def _query(chrom: str) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<!DOCTYPE Query>'
            '<Query virtualSchemaName="default" formatter="TSV" header="0" uniqueRows="1" '
            'count="" datasetConfigVersion="0.6">'
            '<Dataset name="hsapiens_gene_ensembl" interface="default">'
            f'<Filter name="biotype" value="protein_coding"/>'
            f'<Filter name="chromosome_name" value="{chrom}"/>'
            '<Attribute name="external_gene_name"/>'
            '<Attribute name="hsapiens_paralog_ensembl_gene"/>'
            '<Attribute name="hsapiens_paralog_perc_id"/>'
            '</Dataset>'
            '</Query>'
        )

    agg: dict = {}
    for chrom in [str(i) for i in range(1, 23)] + ["X", "Y"]:
        r = requests.get(
            "https://www.ensembl.org/biomart/martservice",
            params={"query": _query(chrom)},
            timeout=180,
        )
        r.raise_for_status()
        for line in r.text.splitlines():
            cols = line.split("\t")
            if len(cols) < 1 or not cols[0]:
                continue
            gene = cols[0]
            paralog = cols[1] if len(cols) > 1 else ""
            if paralog:
                try:
                    p = float(cols[2]) if len(cols) > 2 else 0.0
                except ValueError:
                    p = 0.0
                n, top = agg.get(gene, (0, 0.0))
                agg[gene] = (n + 1, max(top, p))
            else:
                # 无旁系的蛋白编码基因：确保出现（n_paralogs=0）
                agg.setdefault(gene, (0, 0.0))
        print(f"  [ensembl] chr{chrom} 完成，累计 {len(agg)} 基因", file=sys.stderr)

    out = {
        gene: {"n_paralogs": n, "top_identity": round(top / 100, 4)}
        for gene, (n, top) in agg.items()
    }
    return _write(out, "ensembl_paralogs.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["all", "ttd", "hpa", "depmap", "ensembl", "target_class"])
    args = ap.parse_args()
    steps = args.steps
    if "all" in steps:
        steps = ["ttd", "hpa", "depmap", "target_class", "ensembl"]

    for s in steps:
        print(f"[build] {s} ...", file=sys.stderr)
        if s == "ttd":
            print("  ->", build_ttd())
        elif s == "hpa":
            print("  ->", build_hpa())
        elif s == "depmap":
            print("  ->", build_depmap())
        elif s == "target_class":
            print("  ->", build_target_class())
        elif s == "ensembl":
            print("  ->", fetch_ensembl())


if __name__ == "__main__":
    main()
